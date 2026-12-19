# Implementation Task Contract: {{TASK_ID}}

## 1. Objective
<!-- State clearly in 1-3 sentences what feature or refactoring is being built and why. -->

## 2. Scope & File Boundaries
- **Files to Create / Modify**:
  - `path/to/target_file` — purpose of changes
- **Read-Only Reference Files** (inspect for types/conventions, do NOT modify):
  - `path/to/reference_file`
- **Strict Constraints (Forbidden Actions)**:
  - Do NOT modify files outside the allowed scope above unless strictly required for compilation (if so, document why in your summary).
  - Do NOT run `git commit`, `git push`, `git reset --hard`, or `git checkout --`. Leave all edits unstaged in the working tree for architectural review.

## 3. Artifacts & Directory Boundaries
- **Retained Non-Build Artifacts (`CODEX_ARTIFACTS_DIR`)**: Save ALL non-build files (scripts, analysis notes, `results.json`, full test/device logs, raw dumps, `.diff`/`.patch` files, screenshots, and `build-manifest.json`) inside `${CODEX_ARTIFACTS_DIR}` (i.e. `.scratch/{{FEATURE}}/codex/{{TASK_ID}}/artifacts/`).
- **Disposable Build Cache (`CODEX_BUILD_DIR`)**: Put ONLY CMake/Ninja/Gradle/compiler build directories and compiled binaries (`*.o`, `*.so`, executables, `.apk` intermediates) inside `${CODEX_BUILD_DIR}` (i.e. `/tmp/<repo-name>-build/{{FEATURE}}/{{TASK_ID}}/`). If downstream tasks will reuse built binaries, write `build-manifest.json` with paths and SHA-256 digests in `${CODEX_ARTIFACTS_DIR}`.
- **Forbidden Paths**: Do NOT cite `/tmp/` paths as evidence links in your final summary; do NOT write to or modify `.codex-tasks/`; do NOT create `.scratch/` or `.codex-tasks/` inside any Git submodule.

## 4. Architectural Design & Implementation Plan
<!-- Provide concrete, unambiguous engineering instructions: data models, function/method signatures, algorithms, error handling, and edge cases. -->
1. **Step 1**: ...
2. **Step 2**: ...
3. **Edge Cases & Error Handling**: ...

## 5. Self-Verification Requirements
Run the following command(s) inside the workspace before finishing and fix any errors introduced by your changes:
```text
{{VERIFY_COMMANDS}}
```

## 6. Required Final Summary Format
In your final response message, provide a structured report with:
1. **Changed Files**: List of every created/modified file and a 1-line summary of each change.
2. **Verification Output**: Exact command(s) run and pass/fail status.
3. **Artifacts Saved**: Relative paths inside `artifacts/` for all logs, scripts, data, and manifests produced.
4. **Deviations / Risks**: Any assumptions made or edge cases requiring the architect's attention.
