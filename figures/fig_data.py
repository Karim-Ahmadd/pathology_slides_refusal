"""Data-section figures (methodology §2, §7, §8, §17) from the committed split and selection files.

Inputs (results/ only): the v2.3 leave-diagnosis-out splits (results/splits_v23/: per-split patient tables,
summary.csv, the diagnosis config copied there) and the M5 selection (results/m5/selection/selected.csv).

Outputs figures/out/<name>.{pdf,png,json}:
- data_cohort              PathoROB-TCGA patients per diagnosis and per tissue source (hospital vs broker)
- data_hospital_diagnosis  patients per tissue source x diagnosis (how site and diagnosis are entangled)
- data_levels              how often each diagnosis is the held-out (no-match) diagnosis, per difficulty level
- data_splits              patients per role and level (mean over the splits, min-max), match vs no-match
- data_m5_cohort           M5 cohort vs PathoROB-TCGA: patients per diagnosis and per tissue source

    python figures/fig_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ROOT, save_figure, use_style  # noqa: E402

SPLITS = ROOT / "results" / "splits_v23"
DIAG_CFG = SPLITS / "config_diagnoses.yaml"
SUMMARY = SPLITS / "summary.csv"
M5_SEL = ROOT / "results" / "m5" / "selection" / "selected.csv"
LEVELS = ["far", "near", "very_near"]
LEVEL_NAMES = {"far": "Far", "near": "Near", "very_near": "Very near"}
ROLES = [("archive", "Archive"), ("calibration", "Calib-\nration"), ("test_seen", "Test,\nseen"),
         ("test_unseen", "Test,\nunseen")]
BLUE, VERM, GREY = "#0072B2", "#D55E00", "#9A9A9A"


def diagnoses() -> tuple[list[str], dict[str, str]]:
    """Diagnosis names in config order (organs grouped) and their TCGA abbreviations."""
    cfg = yaml.safe_load(DIAG_CFG.read_text(encoding="utf-8"))["diagnoses"]
    return list(cfg), {k: v["abbr"] for k, v in cfg.items()}


def split_files() -> list[Path]:
    return sorted(p for p in SPLITS.glob("*_seed*.csv"))


def patients() -> pd.DataFrame:
    """One row per PathoROB-TCGA patient; every split file must hold the same patients with the same metadata."""
    files = split_files()
    cols = ["patient_id", "hospital", "broker", "label"]
    ref = pd.read_csv(files[0], usecols=cols).sort_values("patient_id").reset_index(drop=True)
    for f in files[1:]:
        other = pd.read_csv(f, usecols=cols).sort_values("patient_id").reset_index(drop=True)
        assert ref.equals(other), f"patient table differs in {f.name}"
    assert ref.patient_id.is_unique
    return ref


def fig_cohort(p: pd.DataFrame, order: list[str], abbr: dict[str, str]) -> None:
    import matplotlib.pyplot as plt
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 4.3), gridspec_kw={"width_ratios": [1, 1.25], "wspace": 0.55})
    by = p.groupby(["label", "broker"]).size().unstack(fill_value=0).reindex(order, fill_value=0)
    y = np.arange(len(order))[::-1]
    hosp = by.get(False, pd.Series(0, index=by.index)).to_numpy()
    brok = by.get(True, pd.Series(0, index=by.index)).to_numpy()
    a.barh(y, hosp, color=BLUE, label="Hospital")
    a.barh(y, brok, left=hosp, color=GREY, label="Tissue broker")
    for yi, t in zip(y, hosp + brok):
        a.text(t + 3, yi, str(t), va="center", fontsize=6.5)
    a.set_yticks(y, [abbr[d] for d in order])
    a.set_xlabel("Patients")
    a.set_title(f"(a) Patients per diagnosis (n = {len(p):,})", loc="left")
    a.grid(axis="y", visible=False)
    a.set_xlim(0, (hosp + brok).max() * 1.15)

    src = p.groupby(["hospital", "broker"]).size().reset_index(name="n").sort_values("n", ascending=True)
    yb = np.arange(len(src))
    b.barh(yb, src.n, color=[GREY if br else BLUE for br in src.broker])
    for yi, t in zip(yb, src.n):
        b.text(t + 3, yi, str(t), va="center", fontsize=6.5)
    b.set_yticks(yb, src.hospital, fontsize=6.5)
    b.set_xlabel("Patients")
    n_h, n_b = int((~src.broker).sum()), int(src.broker.sum())
    b.set_title(f"(b) Patients per tissue source ({n_h} hospitals, {n_b} brokers)", loc="left")
    b.grid(axis="y", visible=False)
    b.set_xlim(0, src.n.max() * 1.15)
    fig.legend(*a.get_legend_handles_labels(), loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.03))
    fig.subplots_adjust(bottom=0.16)
    save_figure(fig, "data_cohort", __file__, [*split_files(), DIAG_CFG])
    plt.close(fig)


def fig_hospital_diagnosis(p: pd.DataFrame, order: list[str], abbr: dict[str, str]) -> None:
    import matplotlib.pyplot as plt
    tab = p.pivot_table(index="hospital", columns="label", values="patient_id", aggfunc="count", fill_value=0)
    tab = tab.reindex(columns=order, fill_value=0)
    broker = p.groupby("hospital").broker.first()
    rows = (tab.assign(_b=broker, _n=tab.sum(axis=1)).sort_values(["_b", "_n"], ascending=[True, False]))
    is_b = rows["_b"].to_numpy()
    m = rows.drop(columns=["_b", "_n"]).to_numpy()
    fig, ax = plt.subplots(figsize=(7.0, 4.6))
    shown = np.where(m > 0, m, np.nan)
    ax.imshow(np.log1p(shown), cmap="Blues", aspect="auto", vmin=0, vmax=np.log1p(m.max()) * 1.1)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            if m[i, j] > 0:
                ax.text(j, i, str(m[i, j]), ha="center", va="center", fontsize=5.5,
                        color="white" if m[i, j] > 60 else "#14213D")
    ax.set_xticks(range(len(order)), [abbr[d] for d in order], rotation=90)
    ax.set_yticks(range(len(rows)), [h + (" (broker)" if b else "") for h, b in zip(rows.index, is_b)], fontsize=6.5)
    for lab, b in zip(ax.get_yticklabels(), is_b):
        if b:
            lab.set_color("#666666")
    nb = int((~is_b).sum())
    ax.axhline(nb - 0.5, color=VERM, lw=1.2)
    ax.grid(False)
    ax.set_xlabel("Diagnosis")
    ax.set_title("Patients per tissue source and diagnosis (PathoROB-TCGA; empty = none)", loc="left")
    save_figure(fig, "data_hospital_diagnosis", __file__, [*split_files(), DIAG_CFG])
    plt.close(fig)


def held_out_counts(order: list[str], abbr: dict[str, str]) -> tuple[pd.DataFrame, pd.Series]:
    """(diagnosis x level count of splits in which the diagnosis is held out, number of splits per level)."""
    s = pd.read_csv(SUMMARY)
    inv = {v: k for k, v in abbr.items()}
    cnt = pd.DataFrame(0, index=order, columns=LEVELS)
    for lvl, ho in zip(s.level, s.held_out):
        for a in str(ho).split(";"):
            cnt.loc[inv[a.strip()], lvl] += 1
    return cnt, s.groupby("level").size().reindex(LEVELS)


def fig_levels(order: list[str], abbr: dict[str, str]) -> None:
    import matplotlib.pyplot as plt
    cnt, n_seeds = held_out_counts(order, abbr)
    fig, ax = plt.subplots(figsize=(3.4, 4.6))
    m = cnt.to_numpy()
    ax.imshow(np.where(m > 0, m, np.nan), cmap="Oranges", aspect="auto", vmin=0, vmax=n_seeds.max() * 1.15)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            if m[i, j] > 0:
                ax.text(j, i, str(m[i, j]), ha="center", va="center", fontsize=7,
                        color="white" if m[i, j] > 0.6 * n_seeds.max() else "#14213D")
    ax.set_xticks(range(len(LEVELS)), [f"{LEVEL_NAMES[l]}\n({n_seeds[l]} splits)" for l in LEVELS])
    ax.set_yticks(range(len(order)), [abbr[d] for d in order])
    ax.xaxis.tick_top()
    ax.grid(False)
    ax.set_title("Splits in which the diagnosis is held out\n(it becomes a no-match query; empty = never)",
                 loc="left", fontsize=8)
    save_figure(fig, "data_levels", __file__, [SUMMARY, DIAG_CFG])
    plt.close(fig)


def fig_splits() -> None:
    import matplotlib.pyplot as plt
    s = pd.read_csv(SUMMARY)
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 3.3), sharey=True)
    x = np.arange(len(ROLES))
    for ax, lvl in zip(axes, LEVELS):
        g = s[s.level == lvl]
        tot = np.array([g[f"{r}_patients"].to_numpy() for r, _ in ROLES])
        nom = np.array([g[f"{r}_nomatch_patients"].to_numpy() for r, _ in ROLES])
        match_m, nom_m = (tot - nom).mean(axis=1), nom.mean(axis=1)
        ax.bar(x, match_m, color=BLUE, label="Match query (diagnosis in archive)")
        ax.bar(x, nom_m, bottom=match_m, color=VERM, label="No-match query (diagnosis held out)")
        ax.errorbar(x, tot.mean(axis=1), yerr=[tot.mean(axis=1) - tot.min(axis=1), tot.max(axis=1) - tot.mean(axis=1)],
                    fmt="none", ecolor="#14213D", elinewidth=0.9, capsize=2.5)
        ax.set_xticks(x, [r for _, r in ROLES], fontsize=6.5)
        ax.set_title(f"{LEVEL_NAMES[lvl]} ({len(g)} splits)", loc="left")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Patients (mean; whisker = min–max)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.04))
    fig.subplots_adjust(bottom=0.27)
    save_figure(fig, "data_splits", __file__, [SUMMARY])
    plt.close(fig)


def fig_m5(p: pd.DataFrame, order: list[str], abbr: dict[str, str]) -> None:
    import matplotlib.pyplot as plt
    m5 = pd.read_csv(M5_SEL, usecols=["patient_id", "label", "hospital", "broker"])
    assert not set(m5.patient_id) & set(p.patient_id), "M5 shares a patient with PathoROB-TCGA"
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.9), gridspec_kw={"width_ratios": [1, 1.3], "wspace": 0.3})
    y = np.arange(len(order))[::-1]
    pa = p.label.value_counts().reindex(order, fill_value=0)
    mb = m5.label.value_counts().reindex(order, fill_value=0)
    a.scatter(pa, y, color=BLUE, s=16, label=f"PathoROB-TCGA ({len(p):,} patients)", zorder=3)
    a.scatter(mb, y, color=VERM, marker="s", s=16, label=f"M5 ({len(m5):,} new patients)", zorder=3)
    a.set_yticks(y, [abbr[d] for d in order])
    a.set_xlabel("Patients")
    a.set_title("(a) Patients per diagnosis", loc="left")
    fig.legend(*a.get_legend_handles_labels(), loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.03))
    fig.subplots_adjust(bottom=0.17)
    for df, col, mk, name in ((p, BLUE, "o", "PathoROB-TCGA"), (m5, VERM, "s", "M5")):
        src = df.groupby(["hospital", "broker"]).size().reset_index(name="n").sort_values("n", ascending=False)
        r = np.arange(1, len(src) + 1)
        nb = int(src.broker.sum())
        b.plot(r, src.n, color=col, lw=1.0, label=f"{name}: {len(src) - nb} hospitals + {nb} brokers")
        b.scatter(r[src.broker.to_numpy()], src.n[src.broker.to_numpy()], color=col, marker=mk,
                  facecolors="white", s=18, zorder=3)
    shared = len(set(p.hospital) & set(m5.hospital))
    b.set_yscale("log")
    b.set_xlabel("Tissue sources, ranked by size (open marker = broker)")
    b.set_ylabel("Patients (log scale)")
    b.set_title(f"(b) Patients per tissue source ({shared} sources in both)", loc="left")
    b.legend(loc="upper right", fontsize=6.5)
    save_figure(fig, "data_m5_cohort", __file__, [*split_files(), DIAG_CFG, M5_SEL])
    plt.close(fig)


def main() -> int:
    use_style()
    order, abbr = diagnoses()
    p = patients()
    fig_cohort(p, order, abbr)
    fig_hospital_diagnosis(p, order, abbr)
    fig_levels(order, abbr)
    fig_splits()
    if M5_SEL.is_file():
        fig_m5(p, order, abbr)
    print("data figures written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
