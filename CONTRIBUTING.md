# Contributing

Contributions are welcome when they preserve reproducibility and safety.

Before opening a pull request:

1. Run `python3 scripts/public_tree_check.py`.
2. Run Python and shell syntax checks from
   [the publishing checklist](docs/PUBLISHING_CHECKLIST.md).
3. Keep all model/runtime/image revisions and hashes explicit.
4. Describe hardware, prompt, sampling, context and metric algorithm for any
   benchmark claim.
5. Separate Level A/B/C comparisons; do not publish upgrade percentages across
   different models, quantizations, runtimes or hardware.
6. Never commit credentials, private paths, internal addresses, model weights,
   container layers or raw private logs.

Changes to the SM89 patch must include a source hash, an auditable diff and
fixed/varlen GQA correctness evidence. Do not weaken strict hash gates merely to
accept a newer upstream file.
