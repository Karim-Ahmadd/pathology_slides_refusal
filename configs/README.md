# configs/

Every run is driven by a YAML file here (CLAUDE.md rule 6). Each run copies its config,
the seed and the git commit hash into `results/<run_id>/`. Hugging Face models are pinned
to a commit hash in these files.
