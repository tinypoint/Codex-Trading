# Scheduled decay scanning compatibility

Codex-Trading does not ship a background scheduler or artifact-lifecycle
runtime. Run decay analysis explicitly from the
`strategy-dev-manager` workflow and store its inputs, thresholds, results, and
status in repository files.

For unattended operation, configure an external scheduler to invoke Codex CLI
with a fixed prompt and workspace. Keep credentials outside the repository,
make each run idempotent, retain logs and artifacts, and require a human review
before disabling or replacing a strategy.
