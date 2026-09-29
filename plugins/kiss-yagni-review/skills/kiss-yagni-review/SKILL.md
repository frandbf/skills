---
name: kiss-yagni-review
description: Review code or diffs for unnecessary complexity using KISS, YAGNI, and Dave Cheney’s design principles. Use for simplification, maintainability, or overengineering reviews (simplificar, revisar sobreingeniería), including Go-specific guidance when relevant.
license: MIT
metadata:
  version: "1.1"
  type: workflow
  principles: kiss,yagni,dave-cheney
---

# KISS + YAGNI Code Review

Review code to make it smaller, clearer, and cheaper to maintain. Apply **KISS** (prefer the simplest readable solution that works) and **YAGNI** (do not keep speculative features, unused paths, or premature abstractions). Preserve current behavior and safety.

This skill produces a ranked review plus concrete compact alternatives. It is not a full security audit and not a license to delete error handling, validation, or tests.

Read [references/dave-cheney.md](references/dave-cheney.md) during the review. Apply its general criteria across languages and its Go guidance only to Go code. The reference is bundled; browsing is not required to run this skill.

## When this skill applies

Use for reviews whose goal is reducing complexity or improving maintainability.

Do **not** use this skill as the primary path when the user only wants a security audit, performance tuning with measurements, or a large behavior-changing rewrite.

## Workflow

Follow these steps in order. Do not skip scope or intent.

### 1. Lock scope

Identify exactly what is under review:

- Pasted snippet
- Named files or directories
- Working tree or staged diff (`git diff`, `git diff --staged`)
- Branch vs base (`git diff BASE...HEAD`)

Use scope already established in the conversation. If none is established, inspect repository status and use staged plus unstaged tracked changes when present, stating that assumption. Include untracked files only when relevant to the task. If no review target can be inferred, ask for files, a diff, or a base branch. Do not invent a whole-repo rewrite or assume a branch base.

Default to **diff-scoped** review. Read surrounding code only when needed to judge whether an abstraction, flag, or helper is actually used.

### 2. Recover current requirements

State the requirement that the code must satisfy **today**:

- What inputs, outputs, and failure modes are in play now?
- Which paths are exercised by existing tests, callers, or product behavior?
- What is explicitly out of scope?

Infer requirements from callers, tests, documentation, and the request. Ask only when unresolved ambiguity changes the recommendation; otherwise state the assumption and continue.

YAGNI is judged against **current** requirements, not a hypothetical roadmap.

### 3. Correctness gate before compacting

Scan first for issues that simplification must not hide:

- Logic bugs, off-by-one, broken edge cases
- Dropped error handling or validation
- Race, partial-update, or resource-leak risks introduced by a "simpler" path
- Tests that would go stale if structure changes

If a compact rewrite would change behavior, say so explicitly and keep the behavioral change optional.

### 4. KISS pass

Ask, for each function/module in scope:

- Can a new teammate understand this in one sitting without the author?
- Does nesting obscure the main path? Consider guard clauses or a named helper when they improve comprehension.
- Does a function mix unrelated responsibilities? Keep cohesive orchestration together; split only when it reduces reasoning effort.
- Is there a clever one-liner, bit-trick, dense regex, or implicit control flow that should become boring explicit code?
- Are names describing *what* instead of *how*?
- Is an extra layer (wrapper, factory, generic helper, middleware) earning its keep, or is it indirection?
- Would a well-known library or language construct be simpler than a hand-rolled mini-framework?

KISS target: fewer concepts in the reader's head, not fewer characters at any cost.

Read [references/smells.md](references/smells.md) when you need examples of KISS smells vs legitimate complexity.

### 5. YAGNI pass

Ask, for each abstraction, parameter, flag, type, or module in scope:

- Is this used by a current requirement, test, or caller — or only by a future story?
- Does a parameter/config/option only ever take one value?
- Is there an interface/protocol/base class with a single implementation?
- Is there a plugin/event/strategy system with one subscriber?
- Are there dead branches, unused exports, feature flags that never flip, or "just in case" fields?
- Does an abstraction express a useful present concept or merely anticipate reuse? Usage counts are clues, not thresholds.

Propose removing speculative surface area only with evidence. Check callers, exports, configuration, dynamic registration, and compatibility obligations before calling code unused. No local caller does not prove a public API is dead. If evidence is incomplete, mark the uncertainty and avoid an unconditional deletion. A single implementation can still support a useful consumer contract, test boundary, or dependency boundary.

YAGNI does **not** mean skip architecture boundaries, error handling, or input validation. Those are current production costs, not future features.

### 6. Resolve principle tension

When principles collide, use this order:

1. **Correctness and safety stay.** Never strip a real failure mode to look simple.
2. **YAGNI beats premature DRY.** Duplicate a small block twice rather than invent the wrong shared abstraction. Extract when the shared concept and maintenance benefit are clear, regardless of count.
3. **KISS beats clever compression.** A few extra clear lines beat a compact puzzle.
4. **Delete beats rearrange.** Prefer removing a layer, flag, or branch over moving the same complexity around.
5. **Match local style** when the codebase already has a simple idiom. Do not introduce a new pattern for one call site.

### 7. Propose compact alternatives

For every finding you want the user to act on, give:

- Location (`path:line` or diff hunk)
- Principle (`KISS`, `YAGNI`, a named Cheney criterion, or correctness)
- Evidence from callers, tests, or control flow and the concrete maintenance cost
- A smaller design in words
- A before/after sketch when the rewrite is local enough to show

Cap the proposal to the reviewed scope. Do not "improve" unrelated files unless a tiny extract is required to delete complexity in-scope.

Prefer remedies in this order: delete unused code, flatten control flow, inline a useless wrapper, replace an interface that serves no current contract with a function, extract a short named helper, then split a file.

### 8. Report

Use the structure in [references/report-template.md](references/report-template.md).

Always include:

- Scope and inferred current requirements
- Verdict (`compact as proposed` / `compact after correctness fixes` / `leave as-is`)
- Ranked findings (`blocker`, `should-fix`, `optional`)
- What you deliberately did **not** simplify, and why
- A suggested apply order (correctness blockers first, then proven safe deletes and simplifications)

If the code is already simple enough, say so in one paragraph. Do not invent nits to look thorough.

## Output rules

- Lead with ranked actionable findings after a brief scope/verdict. Reserve blockers for demonstrated correctness or safety issues. Keep uncertain suggestions optional; omit taste-only nits.
- Concrete beats generic. "Remove `NotificationStrategy` and call `send_email`" is useful. "Consider simplifying" is not.
- Explain the maintenance benefit: fewer concepts or clearer contracts, names, state ownership, and control flow. More lines can be justified; do not require a numerical reduction.
- Remove redundant narration, but preserve useful API documentation, invariants, examples, and explanations of intent.
- Do not apply edits unless the user asked to apply them. Default deliverable is the review report plus proposed patches.
- If the user asks to apply, change one concern per patch when possible. Run relevant existing checks; add tests only for meaningful uncovered behavior. Report what ran and any verification gaps.

## Boundaries

Stop or downgrade a suggestion when:

- The domain is inherently complex (authz rules, money, timezones, crypto, consensus) and the extra code is the model, not ceremony
- Performance, security, or compliance constraints require the current shape
- Tests or callers outside the snippet prove a "dead" path is live
- Simplifying would require an unbounded rewrite outside the agreed scope

## Language and tone

Match the user's language. Be direct and specific. Do not soften a real YAGNI violation into a style nit. Do not be rude.
