# cloud/ — rented GPU for M5 (vast.ai), methodology §17 "Compute"

Everything runs in one small container (`cloud/Dockerfile.vast`: the official `vastai` CLI 1.10.0, ssh, rsync, pinned);
nothing is installed on the host. Keys are read from `.secrets/` (git-ignored; `cloud/common.sh` refuses to run if it
is not), mounted **read-only**, copied inside the throw-away container with mode 600, and never printed.

## Key files (you create them; never commit them)
| File | What |
|---|---|
| `.secrets/vast_api_key` | your vast.ai API key (one line) |
| `.secrets/vast_ssh` | a private SSH key for the rented machines; its public half registered in your vast.ai account (Account → SSH keys) |
| `.secrets/hf_token_m5` | a **read-only, fine-grained** Hugging Face token with access to the gated repos only (MahmoodLab/conchv1_5, MahmoodLab/UNI2-h, paige-ai/Virchow2, MahmoodLab/TITAN, sofieneb/conch_v15_features); revoke it after M5 |

## Commands (host, Git Bash / Linux)
```bash
cloud/vast.sh search [--limit 25] [--json results/m5/cost/offers_<date>.json]   # read-only, no key needed
cloud/vast.sh create OFFER_ID --job smoke|full   # only if cloud/rule.yaml has approved: true and the offer fits it
cloud/vast.sh show | credit | destroy --yes
cloud/ssh.sh push | token | run JOB | pull | status | ssh CMD      # direct IP:port of the machine, not the vast relay
cloud/guard.sh --loop                         # or one tick every 5 min from Windows Task Scheduler
python cloud/estimate.py --offers ... --out results/m5/cost/estimate_<phase>.csv  # cost table (study image)
```

## Guard (`cloud/guard.sh` → `vastctl.py guard-tick`)
- copies `/workspace/m5/out/` home to `results/m5/remote/` every hour;
- destroys the machine when the job writes `DONE` or `FAILED` **and** the copied file count and bytes match the remote;
- destroys it at the job's time limit, cost cap or the credit floor (`cloud/rule.yaml` `limits`), after a last copy;
- logs to `cloud/state/guard.log` (git-ignored, no keys).

## Rules on the machine
Only public TCGA slides (GDC, by file id), pinned gated weights (read-only token in `/root/.m5/hf_token`, mode 600,
deleted at the end) and the repo code go to the machine. Only small result files come back; slides, weights, tokens and
large features are never copied home or committed. A replicator uses their own vast.ai account, key files and token.
