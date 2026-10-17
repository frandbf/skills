# Repository context, risk tier, rounds

A review without the repository's own rules reports generic findings, and generic findings get ignored. This file covers what to load before reviewing, how to size the review to the risk of the change, how to stop a review thread from looping, and what to do when a review misses.

## What to load, in this order

Read what exists; do not create any of these files unless asked.

1. **`CLAUDE.md`, `AGENTS.md`** at the repository root and in the directories under review. Stack, conventions, build and test commands, goals and non-goals. The commands are what "verified" means in the report.
2. **`REVIEW.md`** at the root, `.github/REVIEW.md`, or `docs/REVIEW.md`, written by the code owners. It overrides this skill's defaults wherever it speaks: what counts as a failure in this codebase, the cap on optional findings, paths to ignore, idioms that look like smells but are intended, abstractions the owners have refused before.
3. **Linter and formatter configuration**: `.golangci.yml`, `revive.toml`, `.eslintrc`, `pyproject.toml`'s `[tool.ruff]`, `staticcheck.conf`. Whatever a configured linter already enforces is not a finding: the linter will report it. When a pattern recurs and a rule can express it, propose the rule, not a comment.
4. **`go.mod`, the lockfile, the `go` directive or runtime version**, for the reuse pass.
5. **Recent reverts and incident notes** when the user points at them. A revert caused by a compaction is a finding about this skill's past output, not about the author.

Keep the load proportional: these files are read for the rules they state, not summarized back to the user.

If `CLAUDE.md` or `REVIEW.md` is long enough that its rules contradict each other or bury the ones that matter, say so in one line under *Requirements and limits*, and offer a pruning as a separate task. Do not prune it inside a code review.

## REVIEW.md, what the owners write

A `REVIEW.md` is short, specific to the area, and changes when a review misses. A template:

```markdown
# Review rules for <area>

## What is a failure here
- A dropped error from <package> is a blocker; it is how we lose <data>.
- Any change to <path> that is not covered by <test> is a blocker.

## Intended, do not flag
- `<Interface>` has one implementation on purpose: the test double in <path> is the second.
- `<helper>` wraps <call> because <reason>; inlining it was tried in #<pr> and reverted.

## Simplicity rules of this codebase
- Prefer guard clauses; no `else` after a `return`.
- No new package under internal/ without two importers.
- No new dependency without a line in go.mod's comment saying what it replaces.

## Caps and evidence
- At most 2 optional findings per review; everything else goes in a follow-up issue.
- Every finding cites `path:line` and the caller, test, or contract it rests on.

## Ignore
- `gen/`, `*.pb.go`, `testdata/`
```

The owners' rules win over the skill's defaults. When a rule and the skill disagree on principle, follow the rule and name the disagreement once under *Left alone on purpose*.

## Risk tier

Set the tier in step 2 from the paths touched and what they do. It sizes the review; it never lowers the correctness gate.

| Tier | What is in scope | Depth |
|---|---|---|
| **Low** | Documentation, comments, CI and lint configuration, tests only, generated code, a purely additive change behind a flag that is off | Reuse pass and the obvious YAGNI (dead code, unused parameter, single-value flag). No restructuring proposals. Report in a paragraph when there is nothing to fix. |
| **Medium** | Everything else: business logic, handlers, CLI, build tooling | The full workflow. |
| **High** | Authentication and authorization, money and billing, cryptography, concurrency primitives and lifecycle, data migrations and persistence formats, consensus or replication, anything `REVIEW.md` names as high | The full workflow with the correctness gate first and strict. A compaction is proposed only with a test that pins the behavior it preserves, or with the pin named as a precondition. Domain complexity is the model, not ceremony: the default verdict when in doubt is *leave as-is*, said plainly. |

A diff that touches two tiers is reviewed at the higher one, and the report says which files set it.

## Rounds

A review thread converges or it stops. At most three rounds on the same change.

- **Round 1** is the full review.
- **Round 2 and 3** review only the delta since the previous round: `git diff <previous-sha>..HEAD` on the files in scope. Findings from the previous round are listed by number as *fixed*, *still open*, or *declined by the author*, in one line each, not re-argued.
- A finding the author declined with a reason is not raised again unless new code made it worse. The reason goes under *Left alone on purpose* with attribution.
- After round 3, the verdict is final: *compact as proposed* for what remains agreed, *leave as-is* for the rest. Say that the thread is closed from this skill's side and why. Do not open a fourth round to re-state the same findings.

If a round produces no new finding, say "nothing new since <sha>" and stop. That is the success case.

## When a review misses

A miss is any of: a bug introduced by a compaction this skill proposed, an over-engineered change this skill passed, or a finding that turned out to be a false positive the author had to argue down. When the user reports one, ask one question, "what context would have caught this?", and turn the answer into the cheapest durable form, in this order:

1. A linter or `go vet` rule, or a `go fix` modernizer, when the pattern is mechanical.
2. A test that pins the behavior the compaction broke.
3. One line in `REVIEW.md` under *What is a failure here* or *Intended, do not flag*.
4. A line in this skill's references, when the miss is general and not about one repository.

Propose the addition as a one-line diff. Prefer the deterministic forms: a rule runs on every change for free, a sentence in a file is read when someone remembers to.
