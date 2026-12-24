# Bugfix Task Contract: {{TASK_ID}}

## 1. Symptom & Reproduction
- **Observed Bug**: <!-- Describe failing behavior, error message, or stack trace -->
- **Expected Behavior**: <!-- Describe exact expected behavior -->
- **Reproduction Command / Scenario**:
  ```text
  {{REPRO_COMMAND}}
  ```

## 2. Root-Cause Hypothesis & Scope
- **Suspected Location(s)**:
  - `path/to/file` (around function/lines ...)
- **Allowed Changes** (checked by the launcher; include the regression test, add `may-shrink` or `may-delete` after a path only when the fix removes content):
  ```change-scope
  path/to/file
  tests/**
  ```
- **Strict Constraints**:
  - Keep the fix minimal, targeted, and surgical — do NOT bundle unrelated refactoring or formatting sweeps.
  - Add or update a regression test covering this exact bug.
  - Do NOT run `git commit`, `git push`, `git reset --hard`, or `git checkout --`. Leave changes unstaged in the working tree for review.

## 3. Artifacts & Directory Boundaries
- **Retained Non-Build Artifacts (`CODEX_ARTIFACTS_DIR`)**: Save ALL non-build files (repro scripts, diagnostic logs, `results.json`, raw dumps, `.diff`/`.patch`, screenshots, `build-manifest.json`) inside `${CODEX_ARTIFACTS_DIR}` (i.e. `.scratch/{{FEATURE}}/codex/{{TASK_ID}}/artifacts/`).
- **Disposable Build Cache (`CODEX_BUILD_DIR`)**: Put ONLY build directories and compiled binaries inside `${CODEX_BUILD_DIR}` (i.e. `/tmp/<repo-name>-build/{{FEATURE}}/{{TASK_ID}}/`).
- **Forbidden Paths**: Do NOT cite `/tmp/` paths as evidence links in your final summary; do NOT write to or modify `.codex-tasks/`; do NOT create `.scratch/` or `.codex-tasks/` inside any Git submodule.

## 4. Fix Plan
1. Confirm the root cause in code (if the actual root cause differs from the hypothesis above, fix the real root cause and explain clearly in your summary; if that needs a file outside the allowed changes, stop and report it).
2. Apply the minimal fix: ...
3. Add/update regression test in: ...

## 5. Verification
Run and ensure all pass:
```text
{{VERIFY_COMMANDS}}
```

## 6. Required Final Summary Format
1. **Confirmed Root Cause**: File, line, and mechanism of the defect.
2. **Fix & Regression Test**: Summary of code changes and test added.
3. **Verification Results**: Output summary of test runs.
4. **Artifacts Saved**: Relative paths inside `artifacts/` for all reproduction logs and outputs.
