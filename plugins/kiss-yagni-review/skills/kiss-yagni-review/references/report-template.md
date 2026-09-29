# Report template

Adapt this structure to the findings; do not invent findings to fill sections. Drop empty sections. Write in the user's language.

```markdown
# KISS + YAGNI review — [scope]

**Verdict:** compact as proposed | compact after correctness fixes | leave as-is
**Maintenance benefit:** [fewer concepts, clearer contract or ownership; quantify only when useful]

## Blockers
Correctness or safety issues that must be fixed before compacting.

### B1. [title] (`path:line`)
- **Issue:**
- **Why it blocks compacting:**
- **Fix:**

## Should-fix
Real KISS/YAGNI wins inside scope.

### S1. [title] (`path:line`)
- **Principle:** KISS | YAGNI | Cheney criterion | correctness
- **Evidence:** [callers, tests, contract, or control flow supporting the finding]
- **Cost today:** [what the extra shape forces a reader or future change to carry]
- **Smaller design:** [one or two sentences]
- **Before / after:** [short sketch when local]

## Optional
Lower-impact improvements with a concrete benefit. Omit taste-only nits.

## Requirements and limits
- [current behavior and failure modes that must remain]
- [assumptions, missing context, and verification gaps]

## Left alone on purpose
- [thing that looks heavy but is required, and why]

## Apply order
1. Fix correctness blockers
2. Delete paths / params / types proven unnecessary
3. Flatten control flow
4. Inline wrappers
5. Extract helpers when they clarify a current concept
```

## Example finding

```markdown
### S1. Strategy stack for a single email send (`notify/service.py:18`)
- **Principle:** YAGNI + KISS
- **Evidence:** all callers send email; the factory has no other registration, external contract, or lifecycle responsibility.
- **Cost today:** reader must learn INotifier, EmailNotifier, and a factory to follow one `send_welcome` call
- **Smaller design:** `send_welcome_email(user)` that calls the mailer. Add SMS when a second channel exists.
- **Before / after:**
  - Before — `NotifierFactory.create(channel).send(template, user)`
  - After — `mailer.send(to=user.email, template="welcome")`
```
