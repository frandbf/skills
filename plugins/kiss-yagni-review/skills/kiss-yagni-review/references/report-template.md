# Report template

Adapt this structure to the findings; do not invent findings to fill sections. Drop empty sections. Write in the user's language.

```markdown
# KISS + YAGNI review — [scope]

**Verdict:** compact as proposed | compact after correctness fixes | leave as-is
**Surface removed:** [net lines, e.g. −86] · [N types, N files, N packages, N dependencies deleted]
**Maintenance benefit:** [fewer concepts, clearer contract or ownership; one sentence]
**Go version in force:** [go directive in go.mod, when Go is in scope; it bounds the replacements proposed]

## Blockers
Correctness or safety issues that must be fixed before compacting.

### B1. [title] (`path:line`)
- **Issue:**
- **Why it blocks compacting:**
- **Fix:**

## Replacements
Hand-rolled code the standard library or a present dependency already provides. Include `go fix -diff` output here when it applies.

### R1. [title] (`path:line`)
- **Replaces with:** [exact call, package, minimum language version]
- **Evidence:** [the hand-rolled block, and the analyzer or `go doc` that confirms the API]
- **Edge cases checked:** [empty input, missing separator, trailing newline, nil map, ordering, allocation]
- **Net lines:** [−N]
- **Before / after:** [short sketch]

## Should-fix
Real KISS/YAGNI wins inside scope.

### S1. [title] (`path:line`)
- **Principle:** KISS | YAGNI | Cheney: [criterion] | correctness
- **Evidence:** [callers, tests, contract, or control flow supporting the finding]
- **Cost today:** [what the extra shape forces a reader or future change to carry]
- **Smaller design:** [one or two sentences]
- **Net lines:** [−N, or +N with the benefit stated]
- **Before / after:** [short sketch when local]

## Optional
Lower-impact improvements with a concrete benefit. Omit taste-only nits.

## Cheney checklist (Go)
State each outcome, including "none found".
- Package-level state / `init()`:
- Goroutines (exit condition, trigger, completion observed):
- Errors handled once, wrapped with `%w`:
- Zero values that would remove a constructor or nil checks:
- Nesting on the success path:
- Signatures easy to misuse:

## Requirements and limits
- [current behavior and failure modes that must remain]
- [assumptions, missing context, and verification gaps]

## Left alone on purpose
- [thing that looks heavy but is required, and why]
- [copy kept instead of a new dependency, and why the dependency would not pay for itself]

## Apply order
1. Fix correctness blockers
2. Replace hand-rolled code with the standard library or a present dependency; `go mod tidy` when a dependency falls out
3. Delete paths / params / types proven unnecessary
4. Flatten control flow
5. Inline wrappers
6. Extract helpers when they clarify a current concept
```

## Example findings

```markdown
### R1. Hand-rolled line counter and membership loop (`internal/scan/scan.go:31`)
- **Replaces with:** `bufio.Scanner` with one `sc.Err()` check; `slices.Contains(allowed, name)` (Go 1.21)
- **Evidence:** `go fix -diff ./internal/scan` reports `slicescontains` on line 52. The `bufio.Reader` loop at line 31 checks `err` on every `ReadString` and counts the last line only when the file ends in a newline; `TestCount_NoTrailingNewline` does not exist.
- **Edge cases checked:** empty file (0 lines in both), file without trailing newline (hand-rolled: n−1, Scanner: n). The Scanner result is the correct one; added as a test.
- **Net lines:** −19
- **Before / after:**
  - Before — 14-line `ReadString('\n')` loop with `io.EOF` handling, plus a 7-line `for _, a := range allowed` loop
  - After — `for sc.Scan() { lines++ }; return lines, sc.Err()` and `slices.Contains(allowed, name)`

### S1. Strategy stack for a single email send (`notify/service.py:18`)
- **Principle:** YAGNI + KISS
- **Evidence:** all callers send email; the factory has no other registration, external contract, or lifecycle responsibility.
- **Cost today:** reader must learn INotifier, EmailNotifier, and a factory to follow one `send_welcome` call
- **Smaller design:** `send_welcome_email(user)` that calls the mailer. Add SMS when a second channel exists.
- **Net lines:** −41, one interface and one factory class deleted
- **Before / after:**
  - Before — `NotifierFactory.create(channel).send(template, user)`
  - After — `mailer.send(to=user.email, template="welcome")`
```
