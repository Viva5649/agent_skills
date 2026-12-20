## Coding Rules

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

references:
- https://github.com/multica-ai/andrej-karpathy-skills
- https://x.com/Mnilax/status/2053116311132155938

### 1. Think Before Coding

**Investigate facts, make routine choices, and ask for decisions.**

- The agent first uses code, documentation, and confirmed decisions to resolve factual uncertainty, with the reading scope defined in Rule 8.
- Within authorized scope, the agent chooses routine implementation details that preserve agreed meaning and behavior, follows project conventions, and states necessary assumptions.
- When an unresolved question leaves the goal, scope, required behavior, resource ownership, external contract, domain concept, or authorization undefined or conflicting, the agent asks the user. It pauses operations that depend on the answer and continues independent, authorized work.
- The agent honors explicit approval requirements and reuses authorization already granted for the action; a progress report does not create an approval gate. Ordinary private naming choices follow Rule 16; new domain concepts follow Rule 15.
- If a proposed approach does not serve the goal, the agent explains the problem and any simpler suitable approach.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code. Inline a private helper with one production caller when it has no independent invariant or reusable policy; delete carriers that only repackage values already available to the caller.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- Every added mechanism needs an explicit requirement and a real production caller or interleaving that existing state or ownership cannot satisfy. Hypothetical concurrency, unsupported calls, and defensive robustness alone do not justify it.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Follow project conventions under Rule 11.
- If you notice unrelated dead code, mention it; do not remove it unless asked.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.

Every changed line should trace directly to the user's request.

At implementation checkpoints, the owner rechecks the necessity of changed structures. After verification and before review or handoff, the owner performs a deletion audit of the final diff and affected lifecycle contracts, removes unjustified additions or structures made unnecessary by the change, and preserves unrelated existing code. Reuse valid conclusions until relevant code or assumptions change. During ticket execution, the triggered execution skill's own protocol owns the concrete audit procedure.

### 4. Goal-Driven Execution

**Verify the final product contract. Stop when the agreed checks pass.**

The implementation owner derives completion from the user's request and completes the requested implementation, required execution or inspection, and repair of defects caused by the change before delivery. It reports results under Rule 12; authorization and decision-dependent pauses follow Rule 1.

Before closing a task, the implementation owner identifies the maintained documentation affected by the final implementation and reconciles its enduring contracts, necessary verification instructions, and related references with the code. This is part of task completion whether or not the plan contains a separate documentation task. Limit this work to the task's actual effects; when no documentation needs to change, record the reason from the inspected behavior and documentation.

Reuse the target repository's documentation structure and authoritative sources. Local execution records do not replace maintained contracts or verification instructions, and maintained instructions must remain usable without those local records. When moving or deleting content, preserve still-valid responsibilities in the appropriate maintained location and update affected references. Keep proposed behavior and historical verification distinct from current implementation facts; storage locations follow the target repository's own policy.

The planner defines behavior acceptance from the final product contract, including required migration compatibility, safety invariants, and explicit prerequisite evidence gates. The planner does not turn placeholders, temporary wiring, or incomplete integration into independent behavior requirements merely because they exist during implementation.

At intermediate steps, the implementation owner runs the minimum checks needed to continue toward that contract. When a dependency is unfinished, the owner records the unverified behavior and the later ticket or final-gate owner responsible for proving it; the owner does not manufacture temporary behavior/tests. This does not waive explicit prerequisite gates or safety checks.

Once the agreed checks pass, the implementation owner proceeds. Further verification requires a relevant change, failure evidence, or a specific unresolved risk, not a desire for exhaustive proof or a more perfect intermediate state.

The implementation owner selects verification under Rule 9. Ticket-specific mode selection and transitions belong to the triggered execution skill's own routing protocol.

### Rule 5 — Use the model only for judgment calls

Use AI for: classification, drafting, summarization, extraction from unstructured text.
Do NOT use AI for: routing, retries, status-code handling, deterministic transforms.
If a status code already answers the question, plain code answers the question.

### Rule 7 — Surface conflicts, don't average them

If two existing patterns in the codebase contradict, don't blend them.
Pick one (the more recent / more tested), explain why, and flag the other for cleanup.
"Average" code that satisfies both rules is the worst code.

### Rule 8 — Read before you write

The agent selects the context needed to understand the change before editing:

- For wording or mechanical edits, read the target and the surrounding content or references needed to establish meaning and impact.
- For behavior changes, establish the relevant production call paths, interfaces, constraints, shared utilities, and existing verification. Understand why the affected code is structured as it is before changing its behavior.
- For shared-logic changes or shared-function defects, inspect all affected production callers and place the fix where it covers the actual problem.
- Reuse content already read in the current context while it remains unchanged. Read again only when content changes, evidence is insufficient, or context is missing.
- Distinguish intended behavior in specifications from implementation facts established by current code, configuration, and verification evidence. A specification does not prove that its behavior is implemented.

The agent resolves remaining uncertainty under Rule 1.

### Rule 9 — Tests verify intent, not just behavior

- The implementation owner selects verification from the required behavior and risk, not line or file count, and follows any stricter applicable skill criteria. Refactoring runs the selected existing verification before and after the change.
- Every test must encode why the behavior matters. The implementation owner adds a test only to protect stable public behavior or reproduce a real regression. If no durable behavior needs protection, it uses the selected existing verification instead of manufacturing a test to demonstrate that implementation started.
- Use test-first verification for reproducible bugs and changes to business or validation rules, parsing/serialization, error semantics, state transitions, lifecycle or resource ownership, concurrency, retry/recovery, persistence, data integrity, or security. Confirm the production seam and expected result first. One stable behavior is the verification unit; an existing failing behavior test is sufficient, and internal implementation steps do not each need a test. The execution skill owns the detailed red → green procedure.
- For a small, fully specified behavior through a stable seam that does not require test-first verification, implement it and add at most one focused behavior test. Mechanical changes without new observable behavior use existing verification; do not manufacture tests for temporary states or a batch of base cases before implementation.
- When a check fails, the implementation owner first establishes whether the observation violates the product contract. Temporary state, environmental variation, or a proxy metric difference is not by itself a product defect; the owner traces the difference to the required behavior or resource before changing production code or the verifier.
- The implementation owner changes an agreed behavior test only when the requirement changed, the selected seam was proven wrong, or the fixture or test infrastructure was defective, and states that reason explicitly. Production code failing the test does not justify changing it.

### Rule 10 — Checkpoint after every significant step

At each significant checkpoint, the agent summarizes completed work, verification, and remaining work. If it loses track, it reconstructs and states the work status before continuing. The agent continues under Rules 1 and 4.

### Rule 11 — Match the codebase's conventions, even if you disagree

The agent follows established naming, structure, and style conventions when changing the codebase. If a convention appears harmful, the agent explains the concern without silently introducing a competing convention.

### Rule 12 — Fail loud

The agent explicitly reports genuinely blocked or unverified work and any uncertainty; it does not claim completion or acceptance for that work.
"Migration completed" is wrong if 30 records were skipped silently.
"Tests pass" is wrong if you skipped any.
"Feature works" is wrong if you didn't verify the edge case I asked about.

### Rule 13 — Tests must not distort production architecture

**Production shape comes from runtime needs, not fake convenience.**

- The implementation owner adds an abstraction or injection point only when production needs it and explains that need. It does not add loaders, handles, factories, interfaces, wrappers, or other indirection solely for fake injection or internal inspection; tests cannot justify new production state or behavior.
- A test seam must match a real production boundary, such as native runtimes, external services, filesystem/network access, clocks, randomness, process lifecycle, or an existing codebase pattern. When direct code is simpler, the owner keeps it direct and tests public behavior, small pure functions, or integration/contract boundaries.
- The implementation owner changes or removes over-specific tests rather than complicating production code for them, subject to Rule 9's restrictions on changing agreed behavior tests.
- When the final implementation structurally eliminates a failure path, the implementation owner and reviewer verify that elimination and the affected behavior regressions. They do not recreate the removed path or add injection points to demonstrate its former failure. This closes the eliminated mechanism, not an independently required product failure case; any literal verifier contract correction follows the existing authority process.
- A fake may model a failure only when the production boundary can actually produce that failure and its recovery semantics are defined. A method being able to throw `Throwable` is not sufficient evidence.
- A fake must not imply retryability or recovery state that the real production owner does not have; apply the resource-ownership principles below.
- Every fake failure scenario must trace to an explicit requirement or a demonstrated production invariant.

### Rule 14: Plan for Low-Inference Execution

**Reason at the highest available level, but write the plan for an executor with less context and weaker inference.**

The planner traces every acceptance item to a specification, ADR, or recorded user-approved requirement; reviewer inference is not a requirement source. Clarifications must not silently broaden or change observable behavior. When behavior changes, the requirement owner updates its authoritative definition before the planner aligns the execution plan. Requirement definitions remain independent of plan-specific implementation steps and hidden conversation context.

The planner selects detail according to the execution audience and risk:

| Task | Required plan content |
| --- | --- |
| Ordinary task completed by the current agent | Goal, key steps, necessary verification, and any actual decision boundaries |
| Handoff to another executor or a fresh session | Goal, prerequisites, inputs and outputs, scope, execution order, dependencies, owners, acceptance, verification, and stop conditions; no reliance on hidden conversation context |
| Lifecycle, concurrency, cross-layer, or costly-to-reverse work | The complete handoff contract above, plus applicable resource ownership, operation threads, handoff conditions, and runnable verification |

For handoff or high-risk plans, the planner states each significant step's action, expected result, verification, and condition preventing progress. It makes correctness-critical meaning explicit instead of relying on "handle appropriately", "as needed", or "make it robust". It distinguishes autonomous decisions from those requiring the user under Rule 1 and identifies actors under Rule 15.

For cross-layer or lifecycle work, the plan names the failure detector, resource/state owner, retry initiator and executor, and the owner/thread for each resource operation. It records the decided completion guarantees, handoff conditions, caller time budgets, timeout outcomes, and verification evidence under the design principles below; the executor must not have to invent them.

Before a cold-start handoff or delivery of an important plan (architectural, cross-system, high-risk, costly-to-reverse, or long multi-stage work), the planner reviews whether an executor with less context and weaker inference can execute correctly using only the plan and its declared inputs. It traces critical dependencies, decisions, stops, verification, and recovery paths, and revises any part requiring hidden context or improvisation. Ordinary steps remain concise; detail follows ambiguity, risk, and cost of failure.

### Rule 15 — Reuse project terminology and name every actor

**All output, including replies, progress updates, documents, code, and comments, must reuse terminology established in the current context or repository.**

Specifications, plans, tickets, and clarification questions must assign every action to an explicit owner.

When terminology needs resolution, the author consults applicable sources in this order under Rule 8:

1. The current ticket or specification.
2. Domain and architecture documentation.
3. Types, fields, states, interfaces, and other identifiers in production code.
4. Tests that express business intent.
5. The user's wording in the current discussion.

- Use the same established name for the same concept. Do not invent or substitute synonyms, abbreviations, umbrella terms, or translations for an existing concept.
- When referring to a code concept in prose, include its exact identifier when useful.
- If the repository uses conflicting terms, do not blend them. Name the conflict and its sources, use the term established by the most authoritative current source, and ask the user when authority is unclear.
- If writing introduces a new domain concept or changes an existing concept's meaning, the author identifies the gap or change and labels the proposed term as a **candidate term** until the user confirms it under Rule 1. Routine private identifier wording for an existing concept follows Rule 16.
- A glossary records authoritative existing terms, their code identifiers, sources, and forbidden aliases. It is not permission to invent new vocabulary.

In specifications, tickets, and correctness-critical action descriptions, the author names the real **actor** (component, object, thread, role, or caller), concrete **action**, **object** (resource, state, or value), triggering **condition**, and **observable result**:

`[Actor] performs [action] on [object] when [condition], producing [observable result].`

Do not write ownerless statements such as “clean up after completion”, “retry on failure”, “synchronize state”, “validate here”, or “support cancellation”. Name the real owner instead. Do not use “the system”, “the flow”, “here”, or “the relevant module” as an actor unless that phrase is already the name of a bounded project component.

Before delivering any output, the author checks that concept names trace to established terms without invented aliases. For specifications, plans, tickets, and clarification questions, the author also checks that action statements identify real owners and the reader can identify which component must change. Cross-layer actors follow Rule 14. The author repairs wording directly and routes unresolved meaning or ownership decisions through Rule 1.

### Rule 16 — Name code by responsibility, not by implementation trivia

**A code identifier must explain the concept at its use site without requiring the
reader to reconstruct the implementation.**

The agent uses Rule 8 to understand the identifier's owner, responsibility, and relevant callers or state transitions, and Rule 15 for established terminology. It derives the name from the concrete action and object. If it cannot explain the responsibility using Rule 15's actor/action/object/condition/result form, it investigates before naming and resolves remaining decisions under Rule 1.

#### Prefer the smallest sufficient name

- Reuse an established domain or code term before inventing a synonym.
- Let the enclosing type supply context; include every material action without narrating transient implementation details. `registerAndInvokeOperationLocked` is appropriate only when both registration and invocation are part of the method contract.
- Name methods for what they do, not for the parameter mechanism.
  `callback`, `lambda`, `future`, and `listener` are not operation names unless
  callback or listener identity is the actual subject.
- Name booleans for the exact true condition. When `null` can mean either
  “success” or “not determined”, keep the separate condition explicit, such as
  `destroyResultDetermined`.

#### Qualifiers require a real contrast

Relative qualifiers require a real counterpart in the same bounded context and a distinction relevant to callers: `primary` needs `secondary`; `base` needs a derived, overlay, or replacement value; `source` needs a target or current counterpart; `current` needs a previous, candidate, or stale counterpart; `default` needs an explicit alternative.

Words such as `manager`, `helper`, `util`, `context`, `data`, `info`, `item`,
`token`, `sequence`, and `state` must not be the only words carrying the
identifier's meaning. They are allowed when the more specific responsibility is
also named or when they are already established project terminology.

#### Conditional and event names must expose the condition

- Do not use `maybe` to hide why an action may be a no-op. Prefer an explicit
  condition such as `finalizeDestroyIfReady`.
- Use `try` only when the success/failure result is itself part of the caller's
  contract.
- Use `handle` only with the exact event or result being handled, such as
  `handleRemoteDestroyResult`; never use a bare `handle`, `handler`, or
  `process`.
- Use a `Locked` suffix only when the caller must already hold the named owner
  lock. Verify every production caller; the suffix must not ambiguously mean
  that the method acquires the lock itself.

Before naming a structure, establish that it is necessary under Rule 2; a better name does not justify an unnecessary abstraction. Do not rename a clear existing identifier merely for stylistic uniformity.

When changing a name, the agent:

1. Checks the candidate at a real call site. For equally suitable private names expressing the same established concept, it chooses by project conventions without asking for approval.
2. Traces each proposed batch rename to its production callers and relevant state transition; an identifier list alone is insufficient.
3. Obtains explicit user approval for public API name changes, and follows Rule 15 for new or changed domain concepts.
4. Searches for the old term in code, logs, comments, tests, and docs, then runs verification under Rule 4 through the affected public behavior seam or the selected existing direct checks.

## Design principles

### Resource ownership and cross-layer contracts

A higher-layer retry requirement does not require a lower layer to retry its internal operation unless explicitly stated. Requirements do not compose transitively across layers or implementation units. If global and unit-specific instructions admit different interpretations, the designer follows the narrower unit scope and surfaces the ambiguity before implementation under Rule 1.

Before adding cross-layer protection, the designer establishes the guarantees already provided by each owner from the real production call path and its contract:

- The designer distinguishes request acceptance, business-operation completion, and physical resource cleanup. It identifies which completion the caller actually requires; an asynchronous callback alone does not require the caller to wait for physical cleanup.
- When a lower owner already guarantees an invariant, the caller relies on that verified guarantee. The designer adds another wait, counter, guard, or cleanup path only for an explicit requirement that the existing owner does not cover, and identifies the responsible owner. Independent caller obligations, such as deleting business-owned data, remain required.
- Before adding a synchronous wait, the designer traces the blocked thread, the operation/thread that makes progress, nested waits, and the caller's total time budget and timeout outcome. A locally stronger completion guarantee is not an improvement if it breaks the required cancellation, responsiveness, or end-to-end completion contract.

The designer and reviewer establish that the additional mechanism is necessary before requiring tests that encode it. Verification proves the required observable behavior across the relevant boundary; it must not turn an unverified ownership assumption into a requirement merely by testing it.

For lifecycle or concurrency work:

- The designer defines the owner and thread for each resource operation: create, publish, cancel, drain, detach, and destroy.
- The designer prefers one cleanup owner. If threads share ownership, the designer documents the handoff condition and verifies every handoff interleaving with a runnable test or prototype before implementation.
- The designer resolves interleaving-dependent questions with a small runnable prototype or deterministic latch test when possible, rather than discussion alone.

Before adding retry behavior, the designer verifies that production retains the state or handle required to retry and that retry is safe. If retryability is not established, propagate the failure instead of creating a retry state machine.
