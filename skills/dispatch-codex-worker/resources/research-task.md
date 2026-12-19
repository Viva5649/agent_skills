# Read-Only Research / Audit Task Contract: {{TASK_ID}}

## 1. Research Questions
<!-- List specific technical questions, audit angles, or architecture tracing goals -->
1. ...
2. ...

## 2. Target Directories / Files
- Focus investigation on: `path/to/module`
- **Mode**: Read-only (`--sandbox read-only`). Do NOT modify tracked source files or Git history.

## 3. Artifacts & Directory Boundaries
- **Retained Research Artifacts**: If the task generates analysis scripts, measurement JSONs, logs, or raw outputs (for example under `--sandbox read-only` or explicitly requested output capture), store retained non-build evidence inside `.scratch/{{FEATURE}}/codex/{{TASK_ID}}/artifacts/` (`CODEX_ARTIFACTS_DIR`), never under `.codex-tasks/`, submodules, or `/tmp/` as final evidence links.
- **Forbidden Paths**: Do NOT cite `/tmp/` paths as evidence links in your final summary; do NOT modify `.codex-tasks/` or create `.scratch/` inside any Git submodule.

## 4. Expected Deliverable Format
Provide a concise, evidence-backed report in your final response containing:
1. **Direct Answers**: Concrete answers to each research question above.
2. **Code Citations**: Exact relative file paths, symbol names, and line numbers supporting every finding.
3. **Artifacts Saved** (if any): Exact paths inside `artifacts/` for scripts or measurements.
4. **Risks / Recommendations**: Potential pitfalls, coupling issues, or edge cases discovered.
