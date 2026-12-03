"""vast.ai control for M5 (methodology §17 "Compute"). Runs INSIDE the pathorefusal-vast container (cloud/vast.sh,
cloud/ssh.sh, cloud/guard.sh start it). Keys come from /secrets (read-only mount of the git-ignored .secrets/) and are
copied by cloud/in_container.sh into the container's own home with mode 600; nothing here prints a key, a token or a
host key.

Rental rule: cloud/rule.yaml. ``create`` refuses unless the rule is approved (approved: true, set only after the PI's
OK in the chat) and the offer satisfies it. ``search`` is read-only (no rental).

    python cloud/vastctl.py search [--limit 15] [--json out.json]
    python cloud/vastctl.py create OFFER_ID --job NAME
    python cloud/vastctl.py show | instances | credit | sshinfo | destroy --yes
    python cloud/vastctl.py ssh CMD... | push | pull | token | run JOB | status
    python cloud/vastctl.py guard-tick
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path("/repo")
STATE = REPO / "cloud" / "state"                      # git-ignored: instance.json, known_hosts, guard.json, guard.log
RULE = REPO / "cloud" / "rule.yaml"
KEY = Path.home() / ".ssh" / "id_vast"
REMOTE = "/workspace/m5"                              # code + jobs; results in REMOTE/out, status in REMOTE/status
LOCAL_OUT = REPO / "results" / "m5" / "remote"        # results copied home (small files only)
PUSH = ["src", "scripts", "configs", "cloud/jobs", "results/m5/selection", "requirements.txt", "requirements-nodeps.txt"]


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def log(msg: str) -> None:
    line = f"{now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "guard.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def vast(*args: str, raw: bool = True):
    out = subprocess.run(["vastai", *args, *(["--raw"] if raw else [])], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"vastai {args[0]} {args[1] if len(args) > 1 else ''} failed (exit {out.returncode})")
    return json.loads(out.stdout) if raw else out.stdout


def rule() -> dict:
    return yaml.safe_load(RULE.read_text(encoding="utf-8"))


def rental_type(r: dict) -> str:
    """v2.17: on-demand (non-interruptible) machines only."""
    t = r["machine"].get("rental_type")
    if t != "on-demand":
        raise SystemExit(f"rule.yaml machine.rental_type must be 'on-demand' (methodology v2.17), got {t!r}")
    return t


def query(r: dict) -> str:
    m = r["machine"]
    return (f"gpu_ram>={m['min_gpu_ram_gb']} disk_space>={m['min_disk_gb']} dph_total<={m['max_dph']} "
            f"reliability>={m['min_reliability']} direct_port_count>=1 inet_down>={m['min_inet_down_mbps']} "
            f"cuda_vers>={m['min_cuda']} inet_down_cost<={m['max_inet_down_cost_per_gb']} "
            f"cpu_cores_effective>={m['min_cpu_cores']} cpu_ram>={m['min_cpu_ram_gb']} "
            f"num_gpus=1 rentable=true verified=true")


FIELDS = ["id", "machine_id", "gpu_name", "gpu_ram", "cpu_cores_effective", "cpu_ram", "disk_space", "dph_total", "storage_cost",
          "inet_down", "inet_up", "inet_down_cost", "inet_up_cost", "reliability", "cuda_max_good", "geolocation"]


def cmd_search(a) -> None:
    offers = vast("search", "offers", query(rule()), "--type", rental_type(rule()), "-o", "dph_total",
                  "--limit", "1000")
    rows = [{k: o.get(k) for k in FIELDS} for o in offers[: a.limit]]
    for o in rows:                                     # GB from MB where the API reports MB
        o["gpu_ram"] = round((o["gpu_ram"] or 0) / 1024, 1)
        o["cpu_ram"] = round((o["cpu_ram"] or 0) / 1024, 1)
    print(f"{len(offers)} offers match the rule query: {query(rule())}")
    for o in rows:
        print(" | ".join(f"{k}={o[k]:.3f}" if isinstance(o[k], float) else f"{k}={o[k]}" for k in FIELDS))
    if a.json:
        Path(a.json).write_text(json.dumps({"retrieved_utc": now().isoformat(), "query": query(rule()),
                                            "n_offers": len(offers), "offers": rows}, indent=1), encoding="utf-8")


def state() -> dict:
    p = STATE / "instance.json"
    if not p.is_file():
        raise SystemExit("no instance in cloud/state/instance.json")
    return json.loads(p.read_text(encoding="utf-8"))


def cmd_create(a) -> None:
    r = rule()
    # every check BEFORE renting, as explicit raises (asserts vanish under python -O)
    if r.get("approved") is not True:
        raise SystemExit("the rental rule in cloud/rule.yaml is not approved by the PI")
    jobs = [k for k in r["limits"] if k != "credit_floor_usd"]
    if a.job not in jobs:
        raise SystemExit(f"unknown job {a.job!r}; limits exist for {jobs}")
    lim = r["limits"][a.job]
    if (STATE / "instance.json").is_file():
        raise SystemExit("an instance is already recorded; destroy it first")
    # the CLI's id= filter matches nothing; take the full rule query (on-demand) and require the offer among them
    # the CLI's id= filter matches nothing and offer ids rotate on multi-GPU hosts: take the full rule query
    # (on-demand) and accept an offer id or a machine id (stable), renting the cheapest matching offer of this search
    x = int(a.offer_id)
    offers = sorted([o for o in vast("search", "offers", query(r), "--type", rental_type(r), "--limit", "1000")
                     if int(o["id"]) == x or int(o["machine_id"]) == x], key=lambda o: o["dph_total"])[:1]
    if len(offers) != 1:
        raise SystemExit("the offer / machine does not satisfy the approved rule (or is gone)")
    a.offer_id = int(offers[0]["id"])
    m = r["machine"]
    res = vast("create", "instance", str(a.offer_id), "--image", m["image"], "--disk", str(m["min_disk_gb"]),
               "--ssh", "--direct", "--cancel-unavail", "--label", f"pathorefusal-{a.job}")   # no --bid_price: on-demand
    iid = res.get("new_contract")
    if not iid:
        raise SystemExit("no instance id returned: check `cloud/vast.sh show` and the vast.ai console NOW")
    if info(int(iid)).get("is_bid"):                   # v2.17: never keep an interruptible machine
        vast("destroy", "instance", str(iid), "-y", raw=False)
        log(f"instance {iid} reported is_bid=true; destroyed at once")
        raise SystemExit("the new instance is interruptible; destroyed (rule: on-demand only)")
    STATE.mkdir(parents=True, exist_ok=True)
    st = {"instance_id": int(iid), "offer_id": int(a.offer_id), "job": a.job, "created_utc": now().isoformat(),
          "dph_at_create": offers[0]["dph_total"], "time_limit_h": lim["time_limit_h"],
          "cost_cap_usd": lim["cost_cap_usd"], "credit_floor_usd": r["limits"]["credit_floor_usd"]}
    (STATE / "instance.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
    log(f"created instance {iid} (offer {a.offer_id}, ${offers[0]['dph_total']:.3f}/h, job {a.job})")


def info(iid: int) -> dict:
    return vast("show", "instance", str(iid))


def cmd_show(a) -> None:
    i = info(state()["instance_id"])
    keep = ["id", "actual_status", "gpu_name", "gpu_ram", "cpu_cores_effective", "cpu_ram", "disk_space",
            "dph_total", "cuda_max_good", "driver_version", "public_ipaddr", "geolocation", "image_uuid"]
    print(json.dumps({k: i.get(k) for k in keep}, indent=1))


def cmd_instances(a) -> None:
    """Every instance on the account (running, stopped or exited: a stopped instance still bills its disk)."""
    rows = vast("show", "instances")
    keep = ["id", "label", "actual_status", "intended_status", "gpu_name", "dph_total", "disk_space"]
    print(f"{len(rows)} instance(s) on the account")
    for i in rows:
        print(json.dumps({k: i.get(k) for k in keep}))


def credit() -> float:
    return float(vast("show", "user").get("credit", 0.0))


def cmd_credit(a) -> None:
    print(f"credit ${credit():.2f}")


def sshinfo(iid: int) -> tuple[str, int]:
    """Direct IP and port (not the vast relay): ports['22/tcp'][0]['HostPort'] on public_ipaddr."""
    i = info(iid)
    port = int(i["ports"]["22/tcp"][0]["HostPort"])
    return i["public_ipaddr"].strip(), port


def ssh_base(iid: int) -> list[str]:
    ip, port = sshinfo(iid)
    return ["ssh", "-i", str(KEY), "-p", str(port), "-o", "BatchMode=yes", "-o", "LogLevel=ERROR",
            "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={STATE / 'known_hosts'}",
            "-o", "ConnectTimeout=20", f"root@{ip}"]


def ssh(iid: int, cmd: str, check: bool = True, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(ssh_base(iid) + [cmd], text=True, check=check, **kw)


def rsync(iid: int, src: str, dst: str, extra: list[str] | None = None) -> None:
    b = ssh_base(iid)
    e = " ".join(shlex.quote(x) for x in b[:-1])
    # timeouts: a copy that hangs must never block the guard's next limit check (full run 2026-12-02: one tick's copy
    # hung for 45 min on the Windows bind mount and no tick ran meanwhile)
    subprocess.run(["rsync", "-az", "--partial", "--timeout=120", "-e", e, *(extra or []),
                    src.replace("REMOTE:", b[-1] + ":"), dst.replace("REMOTE:", b[-1] + ":")], check=True,
                   timeout=1800)


def cmd_push(a) -> None:
    iid = state()["instance_id"]
    parents = sorted({f"{REMOTE}/{Path(p).parent.as_posix()}" for p in PUSH if "/" in p})
    ssh(iid, f"mkdir -p {REMOTE}/out {' '.join(parents)}")
    for p in PUSH:
        rsync(iid, str(REPO / p) + ("/" if (REPO / p).is_dir() else ""), f"REMOTE:{REMOTE}/{p}" if
              (REPO / p).is_dir() else f"REMOTE:{REMOTE}/", ["--delete"] if (REPO / p).is_dir() else [])
    log(f"pushed code to instance {iid}")


def cmd_token(a) -> None:
    """Stream the read-only, fine-grained HF token to the machine (mode 600, tmpfs-like path); never echoed."""
    iid = state()["instance_id"]
    tok = Path("/secrets/hf_token_m5")
    assert tok.is_file(), "missing .secrets/hf_token_m5"
    with open(tok, "rb") as f:
        subprocess.run(ssh_base(iid) + ["umask 077; mkdir -p /root/.m5 && cat > /root/.m5/hf_token"], stdin=f,
                       check=True)
    log(f"token placed on instance {iid}")


def cmd_run(a) -> None:
    iid = state()["instance_id"]
    ssh(iid, f"mkdir -p {REMOTE}/logs && echo RUNNING > {REMOTE}/status && cd {REMOTE} && "
             f"setsid nohup bash cloud/jobs/run_job.sh {shlex.quote(a.job)} > {REMOTE}/logs/{a.job}.log 2>&1 < /dev/null "
             f"& disown; exit 0")              # setsid: the ssh session returns at once (smoke run: it hung)
    log(f"started job {a.job} on instance {iid}")


def remote_counts(iid: int) -> tuple[int, int]:
    """(files, bytes) under the remote out/ (created if missing, e.g. a job that FAILED before writing)."""
    r = ssh(iid, f"mkdir -p {REMOTE}/out && cd {REMOTE}/out && find . -type f | wc -l && find . -type f -printf "
                 "'%s\\n' | awk '{s+=$1} END {printf \"%.0f\\n\", s}'", capture_output=True, check=False)
    # %.0f, not print: mawk prints sums >= 2^31 as 3.9667e+09 (full run: 3.97 GB of results -> guard could not destroy)
    out = r.stdout.split() if r.stdout else []
    if r.returncode != 0 or len(out) != 2:
        raise RuntimeError("remote counts unavailable")
    return int(out[0]), int(out[1])


def local_dir(iid: int) -> Path:
    return LOCAL_OUT / str(iid)                       # one folder per instance: counts never mix runs


def local_counts(iid: int) -> tuple[int, int]:
    d = local_dir(iid)
    # rsync's interrupted temp files (".name.XXXXXX") are not results; a Windows rename failure left two behind (full run)
    files = [p for p in d.rglob("*") if p.is_file() and not p.name.startswith(".")] if d.is_dir() else []
    return len(files), sum(p.stat().st_size for p in files)


def pull(iid: int) -> None:
    local_dir(iid).mkdir(parents=True, exist_ok=True)
    rsync(iid, f"REMOTE:{REMOTE}/out/", str(local_dir(iid)) + "/")


def cmd_pull(a) -> None:
    iid = state()["instance_id"]
    pull(iid)
    log(f"pulled results: remote {remote_counts(iid)}, local {local_counts(iid)} (files, bytes)")


def remote_status(iid: int) -> str:
    """RUNNING / DONE / FAILED / NONE, or UNREACHABLE on any error (API error, machine still loading, ssh down)."""
    try:
        r = ssh(iid, f"cat {REMOTE}/status 2>/dev/null || echo NONE", capture_output=True, check=False)
    except (Exception, SystemExit):                   # noqa: BLE001 - the guard must keep going
        return "UNREACHABLE"
    if r.returncode != 0 or not r.stdout.strip():
        return "UNREACHABLE"
    return r.stdout.strip().split()[0]


def cmd_status(a) -> None:
    iid = state()["instance_id"]
    print(remote_status(iid), remote_counts(iid))


def cmd_ssh(a) -> None:
    ssh(state()["instance_id"], " ".join(a.cmd))


def instance_gone(iid: int) -> bool:
    """True when the account no longer lists the instance (or lists it as stopping / exited)."""
    listed = {int(i["id"]): i for i in vast("show", "instances")}
    i = listed.get(int(iid))
    return i is None or i.get("intended_status") in ("stopped", "exited", "destroyed")         or i.get("actual_status") in ("exited", "destroyed")


def destroy(iid: int, why: str) -> None:
    """Destroy and VERIFY. vastai 1.10.0 asks for confirmation and, without -y, silently does nothing with exit 0
    (smoke run, 2026-12-02: the guard logged a destroy that had not happened)."""
    import time
    for attempt in range(5):
        vast("destroy", "instance", str(iid), "-y", raw=False)
        time.sleep(10 * (attempt + 1))
        if instance_gone(iid):
            log(f"DESTROYED instance {iid} (verified): {why}")
            (STATE / "instance.json").rename(STATE / f"instance_{iid}_destroyed.json")
            return
        log(f"destroy of instance {iid} not confirmed yet (attempt {attempt + 1})")
    raise SystemExit(f"instance {iid} still listed after 5 destroy attempts: destroy it in the vast.ai console NOW")


def cmd_destroy(a) -> None:
    if not a.yes:
        raise SystemExit("pass --yes")
    destroy(state()["instance_id"], "manual")


def cmd_guard_tick(a) -> None:
    """One guard tick (every 5 min on the PI's PC). The limits (time, cost cap, credit floor) are checked FIRST, from
    local state only, and destroy the machine whatever its state (after a best-effort last copy). Otherwise: copy home
    hourly; destroy when the job is DONE/FAILED and the copied counts match the remote. An error in the status or copy
    path is logged and never skips the limit check."""
    if not (STATE / "instance.json").is_file():
        return
    st = state()
    iid = st["instance_id"]
    g_path = STATE / "guard.json"
    g = json.loads(g_path.read_text(encoding="utf-8")) if g_path.is_file() else {}
    hours = (now() - dt.datetime.fromisoformat(st["created_utc"])).total_seconds() / 3600
    dph = float(st["dph_at_create"])
    try:                                  # the live price includes the disk (higher than the offer's); use the larger
        dph = max(dph, float(info(iid).get("dph_total") or 0))
    except (Exception, SystemExit):       # noqa: BLE001 - API down: keep the create-time price
        pass
    spent = hours * dph
    try:
        cr = credit()
    except (Exception, SystemExit):                   # noqa: BLE001
        cr = float("nan")
    limit = []
    if hours >= st["time_limit_h"]:
        limit.append(f"time limit {st['time_limit_h']} h")
    if spent >= st["cost_cap_usd"]:
        limit.append(f"cost cap ${st['cost_cap_usd']}")
    if cr == cr and cr <= st["credit_floor_usd"]:
        limit.append(f"credit floor ${st['credit_floor_usd']}")
    status = remote_status(iid)
    log(f"tick: instance {iid} status {status}, {hours:.2f} h, ~${spent:.2f} spent, credit ${cr:.2f}")

    def try_pull() -> None:
        try:
            pull(iid)
            g["last_pull_utc"] = now().isoformat()
            g_path.write_text(json.dumps(g), encoding="utf-8")
            log(f"copied home: local {local_counts(iid)} (files, bytes)")
        except (Exception, SystemExit) as e:           # noqa: BLE001
            log(f"copy failed: {type(e).__name__}")

    if limit:
        if status != "UNREACHABLE":
            try_pull()
        destroy(iid, "limit reached: " + ", ".join(limit))
        return
    if status == "UNREACHABLE":
        return
    last = g.get("last_pull_utc")
    if last is None or (now() - dt.datetime.fromisoformat(last)).total_seconds() >= 3600 or status in ("DONE", "FAILED"):
        try_pull()
    if status in ("DONE", "FAILED"):
        try:
            rc, lc = remote_counts(iid), local_counts(iid)
        except (Exception, SystemExit):               # noqa: BLE001
            log("counts unavailable; retry next tick")
            return
        if rc == lc:
            destroy(iid, f"job {status}; copied counts match {lc}")
        else:
            log(f"job {status} but counts differ (remote {rc}, local {lc}); not destroyed, retry next tick")


def main() -> int:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("search"); s.add_argument("--limit", type=int, default=15); s.add_argument("--json")
    s.set_defaults(f=cmd_search)
    s = sp.add_parser("create"); s.add_argument("offer_id", type=int); s.add_argument("--job", required=True)
    s.set_defaults(f=cmd_create)
    for name, f in (("show", cmd_show), ("instances", cmd_instances), ("credit", cmd_credit), ("push", cmd_push), ("pull", cmd_pull),
                    ("token", cmd_token), ("status", cmd_status), ("guard-tick", cmd_guard_tick)):
        sp.add_parser(name).set_defaults(f=f)
    s = sp.add_parser("sshinfo"); s.set_defaults(f=lambda a: print(*sshinfo(state()["instance_id"])))
    s = sp.add_parser("run"); s.add_argument("job"); s.set_defaults(f=cmd_run)
    s = sp.add_parser("ssh"); s.add_argument("cmd", nargs="+"); s.set_defaults(f=cmd_ssh)
    s = sp.add_parser("destroy"); s.add_argument("--yes", action="store_true"); s.set_defaults(f=cmd_destroy)
    a = ap.parse_args()
    a.f(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
