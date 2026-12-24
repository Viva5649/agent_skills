# Code Task: {{TASK_ID}}

## 1. Objective
<!-- 1-3 sentences: what changes and why. -->

## 2. Files
- **Modify / create**:
  - `path/to/file`: what changes in it
- **Allowed changes** (checked by the launcher; same files as above, add `may-shrink` or `may-delete` after a path only when the task removes content):
  ```change-scope
  path/to/file
  ```
- **Read for reference only**:
  - `path/to/file`
- Do not touch any other file. If the change cannot work without one, stop and explain it in the summary.

## 3. Instructions
<!-- Exact signatures, data shapes, edge cases, and error handling. Leave no design decision open. -->
1. ...

## 4. Verification
Run these and fix failures caused by your change:
```text
{{VERIFY_COMMANDS}}
```

## 5. Final Summary
1. **Changed files**, one line each
2. **Verification**: commands run and their results
3. **Docs To Update**: `.md` / `.html` files that need edits because of this change, with the needed content
4. **Rejected or unfinished steps** and open questions
