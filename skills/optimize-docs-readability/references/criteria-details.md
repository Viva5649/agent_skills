# Criteria Execution Details

Detailed judgment rules, boundaries, and examples for the eight criteria in `SKILL.md`. Load this file during step 3 whenever applying content-level readability checks.

Every observation must pass the single-defect test: name the concrete work transferred to the established Reader. Words, punctuation, or formatting locate candidates only; dashes, triads, bold, or short labels never establish a finding on their own. Never infer AI authorship, and leave quotations, proper names, and quoted examples alone.

## 1. Reader and Purpose not identifiable

- Root-cause finding; report before any content-level criteria.
- Triggered when step 2 evidence cannot establish who opens the document and what they need to accomplish. Stop content-level review for that document rather than fabricating a Reader.
- **Frame from zero for the current Reader**: Even when a Reader is identifiable, check whether the opening or calculations assume familiarity with an older internal baseline or prior draft history the Reader has never seen. Present current definitions and derivations directly from zero instead of narrating how numbers evolved from an unexplained legacy configuration.

## 2. Purpose confusion / unsuitable detail

Symptoms: a full parameter table dropped into a `TUTORIAL`; narrative explanation woven into a `REFERENCE`; a guide that starts sequentially and turns into a lookup manual halfway through. Mixing reading modes penalizes both sequential readers and scanning readers.

### Depth, main-line spotlight, and layered placement

Check detail depth against the questions step 2 established for this Reader:

- **Lead with the overview and conclusions**: Put headline conclusions, summary tables, or target outcomes before mechanism details and configuration deep-dives.
- **Keep explanatory prose out of the spotlight**: The main reading path carries core claims, key tables, and primary derivations. Explanatory paragraphs, measurement probes, edge caveats, and reference link inventories should not interrupt the flow:
  - Keep `<details>` collapsible blocks strictly for short explanations tightly bound to an adjacent formula or table.
  - Move reference links, low-level experimental justification, exception logs, and auxiliary lookup tables into a dedicated appendix or notes section at the end of the document, linked via section anchors.
  - Break dense prose explanations into concise structured bullets, tables, or compact summary cards when that eliminates scanning effort.
- **Information preservation vs. detail dumping**: Preserve accurate claims, necessary distinctions, conditions, evidence limits, and identifiers needed to interpret a claim—do not drop conditions behind a link. Omit incidental implementation detail that does not answer the Reader's current questions, or point to an existing verified reference.

**Boundary (Intrinsic difficulty)**: Two Purposes that *must* coexist are not a defect. A design document must keep rationale beside the rule it justifies; splitting them harms both halves. Output a Criterion 8 reading path marking which sections to read in order and which to scan. **Never recommend splitting the document.**

## 3. Unexplained terms/marks and inconsistent naming

Two failure modes; check both.

Before adding a definition, decide whether the Reader needs the term at all. Drop incidental modifiers or use a source-supported responsibility description when the underlying mechanism is irrelevant. Retain exact identifiers when code lookup or conceptual distinctions depend on them; never merge distinct concepts just to unify labels.

A definition can exist and still leave the Reader guessing. Where the current question needs it, explain the term's responsibility, when it is used, its relationship to adjacent concepts, and its scope. Distinguish a general concept from a product-specific format, implementation, or brand name. Expanding an acronym or lumping distinct tools under "ecosystem" does not explain their roles. Do not require every definition to fill all fields, add a glossary by default, or invent facts.

### Mode A: Unexplained terms and marks

Covers project-invented **marks** as much as words—numbering schemes, abbreviations, labels, status codes. Separate three kinds:

1. **Retained project-invented terms and marks** (internal code names, module nicknames, repo-specific states, custom numbering such as `#1`/`#2`): Always explain on first use. For a numbering scheme, state what the numbers denote and how they are ordered so Readers do not mistake an identifier for a rank.
2. **Industry-standard terms** (JWT, CI, DAG, KV cache): Decide based on the Reader established in step 2; avoid noisy findings like explaining HTTP to backend engineers.
3. **Terms that collide with a definition elsewhere in the repository**: The word is already defined in another repo doc with a different meaning. Grep the repository before labeling a term merely unexplained; a one-line local gloss is insufficient—explicitly state its relationship to the other definition so Readers who know the other doc do not conflate them.

### Mode B: Naming consistency, consensus wording, and shorthand

- **One referent, several names**: Fix one canonical short form for a concept and use it consistently rather than re-glossing variants at each site.
- **Prefer broadest-consensus audience wording**: When multiple perspectives name the same concept (for example, a low-level kernel/driver name vs. a widely understood model or algorithm term, or an internal slang term vs. an established domain name), choose the wording with broader consensus and lower risk of misconception for the target Reader. If traceability requires the narrower implementation label, mention it once in technical rationale or an appendix.
  - *Example*: If weights are stored at 2-bit precision and only unpacked to INT8 during matrix multiplication, calling the feature `W8A8` in a headline misleads Readers into thinking weights became 8-bit; lead with a broader, misconception-free label (such as `A16 → A8` or `INT8 矩阵计算`) and note the upstream kernel name once in the technical basis.
  - *Example*: Prefer established domain terminology (such as `可缓存条目数 / 缓存容量`) over internal slang (such as `槽 / 槽位`) when the repository or audience already shares the standard term.
- **Type-consistent naming across peer quantities**: Give quantities of the same physical or logical category consistent prefixes and suffixes, replacing obscure metaphors or ad-hoc nicknames:
  - Durations end consistently (e.g., `xxx耗时`, `T_*`); data sizes end consistently (e.g., `xxx量`, `B_*` / `V_*`); rates/ratios end consistently (e.g., `xxx命中率`, `xxx比例`).
  - Avoid mixing prefixes across categories (such as using `B0_` for a duration in milliseconds alongside `B_` for byte counts) or cryptic labels like `等待单价` ("unit price of waiting") when `每 GB 等待耗时` states the quantity directly.
- **No ambiguous head-word omission**: Do not drop the core noun in shorthand when Readers must guess what is measured:
  - `总稳态` → `稳态内存`
  - `峰温` → `峰值温度`
  - `总内存 98%` → `总内存命中率 98%`
  - Check technical accuracy of category labels too (e.g., do not call flash storage a "third cache tier" when only two memory tiers act as caches).

## 4. Point delayed or obscured by unnecessary wording

Check whether openings establish the topic and its relevance promptly. Identify each sentence's concrete role for this Reader: **fact, condition, explanation, action, or navigation**. Cut staged openers, empty claims of importance, restatements of headings or preceding paragraphs, and irrelevant narration of how the author worked when they serve none of those roles. Establish what the Reader already knows from Reader/Purpose evidence—shared chat context alone does not justify cutting needed background from a standalone doc.

### Patterns to catch across the whole document

- **Unnecessary contrasts**:
  - `"Not A, but B"` / 「不是 A，而是 B」: state B directly when there is no A in context to correct.
  - `"A does not mean / show / imply B"` / 「是 A，不代表 B／不能说明 B」: state A directly when B is irrelevant to the Reader's question.
- **Parenthetical technical self-defenses**: Cut defensive footnotes or bracketed disclaimers that protect against hypothetical nitpicks rather than defining real scope—such as `（远低于第 1 项，该假设对结果零影响）`, `（保守假设，暂未引入方案 X）`, or repeating "does not accelerate Phase B, so Stage 3 equals Stage 4" across multiple sections.
- **Strained wording and zero-information modifiers**: Replace emotionally strained or awkward qualifiers with neutral, symmetric technical wording (e.g., `维持限制 / 放开限制` instead of `硬守限制`). Remove empty fillers like `+0 MiB`, or `其余` in `其余必占内存` when no earlier mandatory portion was named.
- **Internal test/process residue in final results**: When presenting settled conclusions or metrics, strip execution-process qualifiers that distract Readers who assume reported data is valid—such as repeating `关闭剖析常规热态实测` or `缓存探测组` on every table header, or leaving intermediate drafting steps in finished prose. Keep methodology details once in a dedicated test-protocol section or appendix if needed.
- **Cross-component duplication**: Do not narrate in prose what an adjacent table, chart, or card already states clearly (such as repeating a formula already printed in the table header, or adding "The chart below compares…").
- **Combinations vs. parallel lists (`+` vs. `、`)**: Use `+` when elements combine, stack, or act together (`策略 A + 策略 B`, `模型权重 + 运行缓冲 + 进程内存`, `基线 + 工程优化`), and reserve `、` (or commas) for independent parallel options (`支持 Android、iOS、macOS`). Mixing `、` into combined items forces the Reader to guess whether items are alternatives or a bundle.

**Boundary**: Preserve real evidence limits, scope restrictions, and genuine corrections needed for the current question. Prefer positive scope statements (e.g., 「本次测试仅覆盖单机吞吐量」) when source-supported. Retain a contrast only when a direct statement loses a necessary distinction supported by the source or Reader context—never invent a hypothetical misconception to justify a detour.

## 5. Actor not recoverable

This criterion targets the *missing actor*, not a single grammatical pattern. Check four mechanisms:

1. **Passive voice**: `"the configuration is reloaded"` (stays accurate and concise, so easy to read past).
2. **Elided subject**: 「完成后清理临时文件」「失败时重试」 (**dominant mechanism in Chinese technical docs**; checking passive voice alone systematically under-fires).
3. **Nominalisation**: `"after completion of validation"` (action turned into a noun, actor disappears).
4. **Placeholder subject**: `"the system retries"`, `"the flow cleans up"`, 「相关模块负责校验」 (active verb, but subject names no real component).

**Boundary (essential to avoid noise)**: Report only when **two or more candidate actors** exist and the Reader cannot resolve which one acts from context. Imperatives with a genre-fixed addressee (a `SKILL.md` addressing the executing agent, a runbook addressing the on-call operator) have a determined actor and are not defects.

## 6. Dependency order broken / forward reference

Criterion 4 lands the point inside a paragraph; Criterion 6 orders concepts across the document. Symptoms: a section relies on a term, metric, or state defined later; `"we will cover this below"` leaves the Reader holding an unresolved concept.

- **Check mechanically**: Compare first appearance vs. definition location for every project-invented term and mark. Any gap crossing a section boundary is a candidate; judge whether the Reader needs the concept in between.
- **Re-check after adding definitions**: Any edit that inserts a definition must re-check that term's earliest appearance in the document so the fix does not create a new forward reference.

**Boundary (Intrinsic difficulty)**: Mutually dependent concepts cannot be linearized. Report a missing brief forward pointer to the definition site rather than claiming the order is wrong.

## 7. Actionability gap

Check whether a Reader following the document can succeed: complete steps, stated prerequisites, self-consistent examples, and referenced files/commands actually present.

- **Name the set instead of hiding it behind a quantifier**: `"the four design documents"` or `"its two orchestrators"` without listing their names forces the Reader to search the repository. Name the items explicitly.
- **Verify countable claims**: Check counts, inventories, sizes, and versions against actual files or source records rather than reading past them.

**Boundary**: Check existence, internal consistency, and countable assertions only. Auditing whether prose still matches current code behavior belongs to `neat-freak`.

## 8. Structure, navigation, tables, symmetry, visuals, and user outcomes

### Headings, repetition, and grouping

- Check whether headings state what each section holds rather than decorative slogans, and whether repeated openers, closers, or equivalent examples across sections force Readers to compare them for nonexistent distinctions.
- Establish the whole before dependent parts in overviews. Place context needed to read a visual before or beside it, and consolidate split explanations that cause backtracking.
- Use one consistent organizing basis at each level (do not mix business needs, evaluation scope, and implementation choices under one misleading heading). Keep glossary entries in the same category together by responsibility or deployment stage unless an alphabetical or lookup order explains the arrangement. Never force a lookup reference into tutorial order.
- **Mirror symmetry in paired sections**: When a document covers symmetric tracks (e.g., Read vs. Write, Upload vs. Download, Phase A vs. Phase B), mirror heading phrasing, subsection numbering, table column structure, and formula layout so Readers can transfer mental models directly between pairs.

### Tables and comparisons

- **Natural reading flow**:
  - **Derivation tables**: Order columns left-to-right along the calculation chain (`Input → Deduction → Remaining → Allocation → Result`) so each column feeds the next without backtracking.
  - **Breakdown / subtotal tables**: Order rows top-to-bottom as an additive build-up (`Baseline → Incremental deltas → Peak total`) rather than placing a subtraction block after the total.
- **Merge peer comparisons**: When adjacent sections or an appendix hold parallel tiers of the same breakdown (e.g., baseline vs. optimized, short-term vs. long-term, constrained vs. unconstrained), prefer merging them into one side-by-side table so Readers see the progression in one glance.
- **One clean dimension per column**: Split unrelated metrics crammed into one slash-separated column (e.g., `Cache Hit Rate / Queue Refresh Count` → two columns). Conversely, keep tightly bound attributes of the same metric together when separating them adds clutter without value. Never mix whole-system metrics and single-component metrics in the same column without explicit distinction. Give newly added attributes their own column rather than hiding them in footnotes.
- **Comparison discipline**:
  - Each option answers the same question at comparable granularity; separate independent dimensions when combining hides distinct answers.
  - Lead with the supported answer and scope; PR status or conversion steps are evidence, not capability answers.
  - State restrictions by condition and effect (what cannot run, what degrades, what extra obligation arises).
  - Relative advantages/disadvantages require evidence of a material difference; shared costs do not establish a relative disadvantage.
  - Keep agreed support criteria and limits; report missing evidence as a gap rather than inventing rankings or turning "unverified" into "unsupported".

### Visuals and prose-to-visual decisions

- **Review existing visuals**: Color, border weight, grouping, position, and arrows imply status, priority, containment, ownership, or flow. Check those implications against the source and legend; flag concrete misleading inferences, not decoration alone. Use status marks consistently and drop marks that merely repeat a heading without helping scanning.
- **When to recommend a new visual**: Long paragraphs are only a cue to inspect. Recommend a visual only when dense prose forces the Reader to reconstruct relations, branches, state transitions, interaction order, or multi-dimensional comparisons, and simpler paragraph breaks or lists do not suffice:

| Information the Reader must reconstruct | Suitable representation |
| --- | --- |
| Components and relationships | Architecture or relationship diagram |
| Branching steps or state transitions | Flowchart or state diagram |
| Interactions between actors over time | Sequence diagram |
| Options compared across dimensions | Table |

Include source passage, relationships reconstructed, insertion/replacement spot, and a paste-ready Mermaid diagram or Markdown table backed strictly by source evidence.

### Scenario-based explanation for behavior review

When step 2 evidence establishes that the Reader needs to understand or review observable feature behavior (e.g., a product manager reviewing concurrent editing), check whether the document connects technical mechanisms to concrete scenarios, triggering conditions, observable outcomes, and limits. Never assume every document serves a non-technical Reader; developer API references need their technical detail.

State the source mechanism and the unstated outcome the Reader must infer, then provide a scenario-based rewrite grounded strictly in the source—never invent promises, recovery behavior, or unverified design rationale.
