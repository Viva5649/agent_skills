# Estimation and Formula Documents

Load this reference during step 3 when a document contains performance, latency, capacity, memory, or cost estimations, mathematical derivations, or parameterized models. Every rule below targets concrete Reader-transferred work: forcing Readers to reverse-engineer where numbers came from, chase nested temporary variables, or decode counter-intuitive formulas without intuition.

## 1. Make data provenance explicit

Readers cannot assess how trustworthy an estimate is if measured data, theoretical limits, and engineering assumptions look identical inside a formula.

- **Label variable provenance consistently** in a legend or parameter table, using a clean tag set matched to the document's language (for example, `[measured]` / `[theoretical]` / `[assumption]` / `[derived]`, or `[实测值]` / `[理论值]` / `[工程假设]` / `[推导输出]`).
- **State the derivation contract before each formula block**: one concise line naming which inputs feed into which output (for example, `Inputs: measured compute time + assumed reduction factor → Output: projected compute time`).

## 2. Put parameters in a table before the formula

Long prose paragraphs defining variables before or after an equation bloat quickly and force Readers to hunt backward for units and values.

- Place a compact parameter table directly ahead of the formula block (`Variable | Value & Unit | Provenance | Meaning`).
- Keep the formula block focused on the algebraic relationship and numerical substitution; move secondary justifications (such as how an empirical constant was measured) into a local `<details>` block directly below or an end-of-document appendix.

## 3. Eliminate single-use intermediate variables and step nesting

Splitting a trivial one-line ratio into its own named variable and sub-step increases cognitive load instead of reducing it.

- **Inline single-use trivial ratios**: If a variable is computed by one division and used only once on the very next line (for example, defining `miss_ratio = N_new / N_base` only to substitute `T_base × (N_new / N_base)` immediately after), fold it into the main equation and note the resulting multiplier in a brief inline annotation if helpful.
- **Keep an intermediate variable only when it genuinely reduces nesting**: Retain a named step when inlining would create multi-level subtractions inside divisions (such as linear interpolation fractions) or when the same intermediate value feeds multiple downstream formulas.
- **Avoid nested step numbering**: Do not place "Step 1 / Step 2" inside a subsection that is already titled "Step 2".

## 4. Lead with physical or logical intuition before non-obvious math

When a formula looks asymmetric across two modes or wraps an additive sum inside an outer guardrail (such as `max(sum, hardware_floor)`), Readers stall unless the reason is stated upfront.

- Explain the physical or operational intuition in plain language in 1–2 sentences before showing the equation (for example, why an outer `max(..., bandwidth_floor)` exists to prevent aggressive compute discounts from breaking physical memory bandwidth, or why another mode cannot violate that floor and therefore omits the guardrail).
- If two paired modes (such as Phase A vs. Phase B, or Batch vs. Single-Item) use different equation shapes, explicitly note why they differ once so Readers do not assume an inconsistency.

## 5. Use `+` chains for progressive optimization stages

For multi-stage cumulative projections, inventing a standalone label for every layer creates naming clutter and makes formulas read like double-counting (such as `Stage 4 + Feature X` when Stage 4 *is* Feature X).

- Give standalone names only to core reference baselines (for example, `① Baseline (Measured)`, `② Current Run (Measured)`).
- Express subsequent cumulative layers directly with `+` (for example, `③ = ② + Deep Optimization`, `③ + Feature X`, `③ + Feature Y`) so the dependency chain is self-evident without wrapper titles.

## 6. Formatting and numerical reconciliation

- **Align formula blocks cleanly**: In monospace text formula blocks, align `=` signs and continuation lines vertically (accounting for East Asian character width in Chinese formulas).
- **Reconcile every derived number**: Verify that overview tables, breakdown tables, formula substitutions, diagrams, and companion HTML/Markdown files agree on numbers, rounding rules, and units.

## Boundary: stop on model or data contradictions

This skill optimizes how existing evidence and models are presented—it does not authorize silently altering the underlying math model or triggering new experiments. If tracing a derivation exposes a genuine contradiction, counter-intuitive benchmark discrepancy, or unstated mismatch in test conditions, **stop and surface the exact contradiction to the author** so they can decide whether to clarify the prose, revise the model, or re-run measurements.
