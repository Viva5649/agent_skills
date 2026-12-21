# Public Release and External Audience Hygiene

Load this reference during step 3 when preparing or reviewing documents and HTML reports intended for external customers, partners, or public sharing, or when maintaining paired internal and public editions.

## 1. Remove internal testing and implementation artifacts

External Readers expect settled facts and reproducible product-level conditions, not traces of internal lab workflows. Clean these from both visible prose and embedded assets (inline scripts, chart titles, SVG annotations, tooltips):

- **Internal test mechanics**: Test cohort or split names (such as `warm-run-group`, `probe-cohort`, `dual-batch protocol`), warmup and inter-session gap labels, raw run indices (`run-1..run-6`), trial counts (`4 sessions / 2 processes`), internal thread-tuning notes, and pass/fail gate labels (`gate passed`).
- **Internal code and profiling symbols**: Specific kernel/operator function names, debug flags, raw system profiling file names, local machine paths, and internal estimation recipes not meant for external disclosure.
- **Legacy baseline baggage**: Remove references to how current numbers or quotas evolved from an older internal baseline the external Reader has never seen; explain current limits and allocations cleanly from zero.

## 2. Classify audience-gated items instead of guessing

Not every technical detail is an automatic leak—what stays depends on whether the Reader is a partner engineering team, an executive stakeholder, or a broad public audience. Before bulk redaction, split findings into two clear buckets and confirm the boundary with the author:

1. **Clear internal leaks (recommend removing)**: Internal kernel names, test-harness jargon, raw run IDs, local paths, unreleased internal formulas, and leftover process captions.
2. **Audience-dependent items (author decides)**: Unreleased device or hardware codenames, platform/chip names, low-level OS memory/profiling field names, and internal optimization acronyms.

## 3. Elevate metrics external Readers actively care about

Public editions are not merely stripped-down internal reports. If external Readers consistently ask for specific operational metrics (such as cache hit rates, peak vs. steady-state deltas, or key latency breakdowns), surface those metrics in the primary public summary tables rather than hiding them only inside internal or collapsed sections.

## 4. Fix at the source and run a zero-residue scan

- **Edit generators and hygiene checks**: When a public edition is produced by a build script, update the generator (and any paired hygiene/lint assertions if present in the repo) so internal strings never leak into DOM nodes, inline JS data payloads, or embedded SVG text on regeneration.
- **Zero-residue verification**: After cleanup, search the entire public output (rendered text, HTML source, scripts, and SVGs) for every removed internal term, plus any paired internal/public divergence in shared numbers, headings, or terminology.
