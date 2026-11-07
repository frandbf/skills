---
name: ui-hill-climb
description: Revamp the UI/UX of an existing web application by visual hill climbing - change the app, capture real browser screenshots of a fixed set of screens, have a council of read-only reviewers from different model families judge them blind against the baseline and against strong reference products, implement the shared findings, and repeat. Acceptance is gated on blind pairwise wins over the baseline, a measured noise floor for the scores, and automated checks (overflow, clipping, accessibility, the app's own tests), never on a score alone. Use when the user asks to redesign, revamp, polish, or make a frontend look professional or less generic, to improve an app's UI or UX iteratively, or in Spanish (mejorar la UI, rediseñar el frontend, que la interfaz se vea profesional, pulir el diseño). Long and costly: run it only when asked.
license: MIT
metadata:
  version: "1.0.0"
  type: workflow
  requires: node,git,playwright
---

# UI hill climbing

The agent that writes the code is the worst judge of whether the design is good: it sees what it
meant, not what renders. This workflow takes the judgement away from it. Every round the app is
rendered in a real browser, a fixed set of screens is captured, and reviewers that did not write
the code, cannot change it, and do not see each other judge the pixels. The lead agent only
consolidates and implements.

Three things the naive version of this loop gets wrong, and this one does not:

1. **Scores drift with nothing changed.** A model shown the same screenshots twice gives different
   numbers. Every council round therefore re-scores one unchanged *control* set, and a change
   smaller than the drift on the control is noise, not progress (`scripts/ledger.py` computes it).
2. **Absolute scores flatter.** A first pass at 9/10 says more about the reviewer than the UI.
   Reviewers always see reference screenshots of excellent products in the same category, and
   acceptance rests on **blind pairwise** comparisons — baseline vs. candidate, unlabeled, order
   randomized — not on reaching a number.
3. **One screen improves, the product does not.** The screen set is fixed in round 0 and covers
   tables, forms, settings, empty/loading/error states, dense views and mobile, not only the
   dashboard. A round that improves one screen and regresses another is not accepted.

## Files

The working directory is the user's repository, not the skill directory, so invoke bundled files by
absolute path. Set `SKILL_DIR` to the absolute directory containing this `SKILL.md`, using the skill
path supplied by the host (in Claude Code normally `${CLAUDE_PLUGIN_ROOT}/skills/ui-hill-climb`; in
Codex the installed skill's directory).

- `scripts/capture.mjs` — the screen set in a real browser: PNGs and `report.json` (overflow,
  clipping, text overflow, console errors, axe). Run from the target repo so it finds Playwright.
- `scripts/ledger.py` — scores, pairwise win rate and noise floor per round.
- `scripts/compare.mjs` — the before/after page a PR carries: two captures side by side per
  screen, each reviewer's verdict on it, and a full-size view that flips a shot between versions.
- `references/council.md` — rubric, reviewer prompt, invocation per host, recording.
- `references/review.schema.json` — the structured answer every reviewer returns.
- `references/<product>.md` — product direction files (`spinbox.md`).

## Inputs to settle first

Ask only what the repository cannot answer:

- The product, its audience, and the 3–5 workflows that matter most.
- How to run it locally with realistic data (seed, fixtures, a demo account). Screens of an empty
  database are not the product.
- Whether there is a brand or design system to keep. If the product has a direction file in
  `references/` (e.g. [references/spinbox.md](references/spinbox.md) for Spinbox), load it.
- Budget: how many council rounds. Default to at most 8 full council rounds; single-reviewer
  rounds between them are cheap.

## Round 0 — understand and freeze the baseline

1. Read contributor guidance (`CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`), the routing, the
   component tree, the styling system (CSS, Tailwind config, tokens, theme files) and any design
   docs. Run the app's tests and record what passes: that is the functional baseline.
2. Create a dedicated branch in a git worktree. Everything happens there; nothing is merged.
3. Write the **screen set** as `ui-hill-climb/screens.json` in the worktree (format in
   [scripts/capture.mjs](scripts/capture.mjs)): 8–20 screens, each with a route, the steps to reach
   its state (log in, open a dialog, trigger an error), and the viewports and themes to capture.
   Cover at least: the main overview, a list/table at realistic size, a detail view, a form with
   validation errors, settings, an empty state, a loading or error state, a dense technical view
   (logs, diffs, metrics) if the product has one, and mobile for the top workflows. The set does
   not change after this step except to add screens; a screen dropped mid-run hides a regression.
4. Capture the baseline:

   ```
   node "$SKILL_DIR"/scripts/capture.mjs --base-url http://localhost:3000 \
     --screens ui-hill-climb/screens.json --out ui-hill-climb/rounds/00
   ```

   It writes one PNG per screen × viewport × theme and `report.json` with per-shot defects it can
   measure: horizontal overflow, elements clipped by their container, text overflowing its box,
   and console errors. Run axe on the same pages when `@axe-core/playwright` is available
   (`--axe`). These are the objective half of every round.
5. Collect **references**: 3–5 products that are excellent in the *same category* (an
   infrastructure console is compared with infrastructure consoles, not marketing sites).
   Screenshot the equivalent screens where they are public; otherwise use their published docs or
   product screenshots, saved under `ui-hill-climb/references/`. Write one line per reference on
   which pattern is worth taking and why. Never copy a layout wholesale or borrow a brand.
6. Write the **audit** (`ui-hill-climb/AUDIT.md`): hierarchy, typography, spacing and alignment,
   density, component consistency, decoration (borders, cards inside cards, shadows, gradients),
   color and contrast, navigation, responsiveness, accessibility, and the tells of generic
   AI-generated UI. Each finding names a screen.
7. Run the first council on the baseline (see below) twice, the second time with the same images:
   the difference between the two runs is the first measure of reviewer noise.

Do not change code before the audit exists.

## Round 1 — direction, then the first vertical slice

Write `ui-hill-climb/DIRECTION.md`: type scale and families, color roles (semantic, not decorative)
and contrast targets, spacing scale and grid, maximum content width and what is allowed to go full
width (tables, logs), radius and component geometry, navigation hierarchy, density, iconography,
states and motion, light/dark behaviour. Prefer typography, spacing and hierarchy over decoration.

Implement it on 2–3 representative screens first — one dense, one form, one overview — as tokens
and shared components, not per-page overrides. Propagate to the rest only after a council round
says the slice beats the baseline. If the direction loses, change the direction, not the padding.

## The council

Details, rubric, reviewer prompt and invocation for each host are in
[references/council.md](references/council.md). The rules that make it worth its cost:

- **Independent and read-only.** Three reviewers, from different model families when available
  (e.g. Claude via a subagent or `claude -p`, Codex via `codex exec -s read-only`, Gemini via the
  Antigravity CLI, `agy -p`). With only one family, use different models and different reviewer
  personas, and say so in the report: the council is weaker for it.
- **Blind.** Reviewers see product context, the rubric, the references, and images named by
  opaque ids. They are not told which image is new, what the previous scores were, what the other
  reviewers said, or the target score.
- **Two questions per round:** absolute scores per category (with concrete findings: screen,
  location, problem, fix), and a pairwise verdict per screen between the baseline and the
  candidate in random order. Optionally a third pair: candidate vs. the previous round.
- **A control set.** One set of images, unchanged since round 0, is scored again every round. Its
  drift is the noise floor for that reviewer.
- **Cadence.** One reviewer after each meaningful change; the full council after a structural
  change, or every 3 single-reviewer rounds. Never per CSS tweak.

Record every review in `ui-hill-climb/ledger.jsonl` (one JSON object per reviewer per round, schema
in [references/review.schema.json](references/review.schema.json)) and summarize with:

```
python3 "$SKILL_DIR"/scripts/ledger.py ui-hill-climb/ledger.jsonl
```

It prints, per round, the median per category, the minimum category, the pairwise win rate
against the baseline, and the control drift per reviewer, and flags score movements inside the
noise floor.

## The loop

Each round:

1. Read the council's findings. Keep the ones at least two reviewers raise, or one reviewer raises
   with a concrete, checkable defect (a contrast ratio, a misalignment, an overflow). Drop taste
   disagreements that no two reviewers share.
2. Order them: broken or regressed > structural (hierarchy, layout, navigation, density) >
   systemic (tokens, components) > cosmetic. Fix structural problems before polishing.
3. Implement in tokens and shared components so the fix lands on every screen that uses them.
4. Run the app's tests and any typecheck/lint the repository has. A failure stops the round.
5. Capture a fresh round directory. **Never reuse an earlier capture as evidence of the current
   code.**
6. Run the council and append to the ledger.
7. Write two lines in `ui-hill-climb/ROUNDS.md`: what changed, and what the evidence says.

Stop climbing a direction when two consecutive full rounds move neither the pairwise win rate nor
any category beyond the noise floor. Then either change the direction (go back to Round 1 with what
was learned) or stop.

## Acceptance

Scores are a signal; acceptance needs all of:

- **Pairwise:** the candidate beats the baseline on at least 80% of screens for a majority of
  reviewers, and no screen loses for a majority.
- **Scores:** median ≥ 9 across categories, no category below 8, and the gain over round 0 larger
  than the noise floor. A 9 inside the noise is not a 9.
- **Objective:** `report.json` has no horizontal overflow, clipping or text overflow at any
  captured viewport, and no console error the baseline did not have. No new axe violation of
  impact `serious` or `critical`.
- **Function:** every test that passed at round 0 passes. Every control, state (loading, empty,
  error, success), and keyboard path of the screen set still works; nothing real was replaced by a
  mock.
- **Human:** the final before/after is shown to the user. They accept; the skill does not.

## What must not change

Business logic, APIs, data shown, routes, and working flows. Keyboard access and focus order.
Domain-specific information the redesign finds inconvenient. A generic SaaS dashboard is a
regression for a product that was not one: reviewers score *product identity* for this reason.

## Deliverables

1. The branch, and a PR opened as draft and never merged by the skill.
2. **A before/after page, linked from the PR body, every time a PR is opened or a round is pushed to
   it.** A reviewer who has to check out two trees to see the change does not see it; scores and
   prose about a design are no substitute for the pictures. Capture the PR's base and its head back
   to back on one stack state (never an earlier round's capture as the head), then:

   ```
   node "$SKILL_DIR"/scripts/compare.mjs --before <base capture> --after <head capture> \
     --out <dir> --ledger ui-hill-climb/ledger.jsonl --round <n> --title "<Area>, before and after" \
     --note "<what the PR changes, one sentence>"
   ```

   It writes `index.html`, `data.json`, `files.json` and the PNGs. Every screen of the set is on
   it: an unchanged screen is the evidence nothing regressed. Publish the directory as one page
   (in Claude Code: the Artifact tool with `index.html` as `file_path`, `root` set to the
   directory, and `files.json`'s entries other than `index.html` as `files`; the directory must be
   under the working directory, so put `<dir>` somewhere it ignores, such as `_output/`). Where the
   host cannot publish a page, attach the directory to the PR as an artifact of its CI or commit it
   to a branch of its own, never to the PR's. Put the link at the top of the PR body, and say that
   the page is private until shared when the host makes it so. A later round republishes to the
   same page (the same `file_path`), so the link in the body stays the current one.
3. The ledger summary: scores per round, pairwise win rate, noise floor, and the findings that
   drove each structural change.
4. `DIRECTION.md`, summarized in the PR.
5. Functional and accessibility validation: tests, `report.json` diff, axe diff.
6. What is still wrong, and the tradeoffs taken.

## Optional tools

- Visual-diff in the app's own tests after acceptance: Playwright `toHaveScreenshot()` on the screen
  set keeps the new design from regressing.
- Design-exploration tools (Magic Patterns, Superdesign prompt libraries) for generating
  alternative directions when Round 1 needs a structural change. They propose; the council and
  the gates still decide.
