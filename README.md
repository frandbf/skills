# ci-tools — Claude Code and Codex plugin marketplace

Contains twelve plugins:

- **gha-optimize** — analyzes and optimizes GitHub Actions workflows: it pulls real run history with `gh`,
  builds a baseline (p50/p90 PR wait, runner-minutes, per-phase breakdown, slowest shard, flakes, minutes
  burned after the first failure), finds the critical path, and proposes changes in a fixed format with
  before/after validation. Every run is made to stop at its first failure, and the proposals use what the
  platform offers as of October 2026: parallel steps inside a job, per-job minute rounding, arm64 and
  1-vCPU runner prices, read-only caches on untrusted triggers. It draws a run as a timeline for Perfetto,
  estimates what test selection would really skip on merged PRs before proposing any, finds tests run twice
  across lanes and hands the test code's candidates to test-audit, and scans every repository of a checkout.
- **test-audit** — a language-agnostic value bar for tests: gates new tests at write time and audits existing
  suites for low-value, implementation-coupled, or duplicative tests and the test-only production seams they
  keep alive. Includes a campaign mode for pruning a whole subsystem's test surface.
- **test-performance** — a language-agnostic workflow for making test suites faster and lighter: baseline
  wall time, import/startup cost, CPU, RSS, and heap growth, fix the real hotspot, and re-measure without
  losing coverage.
- **gha-coverage-summary** — adds local test-coverage summaries and retained HTML artifacts to existing
  GitHub Actions test jobs, without PR comments or external coverage services.
- **kiss-yagni-review** — reviews unnecessary complexity using KISS, YAGNI, and Dave Cheney’s
  design principles, and replaces hand-rolled code with the standard library or a dependency the
  module already has (stdlib first, then what `go.mod` lists, then a well-known library only when it
  pays for itself). Runs `go fix -diff` on Go 1.26+ for the mechanical cases, carries a Go catalog
  of replacements with minimum versions, reports net lines removed per finding, and applies changes
  only when requested. Loads the repository's own rules first (`CLAUDE.md`, `REVIEW.md`, linter
  configuration), sizes the review to the risk of the change, reports only findings that survived an
  independent verification, and closes a review thread after three rounds.
- **versions-review** — runs go-tools' `versions check` in every repository of a spin-stack checkout at
  once and turns the result into one proposal: one row per bump across repositories, with the version
  proposed, the entry's own verification step, the drift between repositories that pin the same input,
  and the entries that are a decision rather than a bump. Everything is proposed, the person names the
  exceptions, and the accepted bumps become one PR per repository. It also rolls a go-tools change
  out: per repository, the go-tools it has taken, its Dependabot PR, whether a workflow refreshes its
  pins, and which `follows` entries could be `with`.
- **ui-hill-climb** — revamps an existing web UI by visual hill climbing: a fixed set of screens
  captured in a real browser every round, a council of read-only reviewers from different model
  families judging blind against the baseline and against reference products of the same category,
  and the shared findings implemented in tokens and shared components. Re-scores an unchanged
  control set each round to measure how much the scores drift on their own, and accepts on blind
  pairwise wins, overflow/clipping/axe checks and the app's own tests, not on a score. Opt-in: long
  and costly.
- **d2-diagrams** — draws diagrams with D2 that read well where they are published: the layout engine
  chosen for the diagram's shape (TALA for a direction per container, ELK or dagre for one direction, a
  grid when the arrangement must not move), styles as classes, icons placed with `icon.near`, a pinned
  and checksum-verified D2 with the page's own fonts, and a look at the render (with librsvg, as a PNG
  pipeline would) before calling it done. Carries what was verified about D2 0.9.0 and what was tried
  for the spin-stack blog, so the next iteration starts from there.
- **code-to-zero** — reduces production code by repeatedly attempting coherent deletions, retaining
  only changes supported by the existing behavior oracle. It preserves observable behavior and never
  creates, changes, skips, or removes tests: test work belongs to **test-audit**.
- **website-docs-sync** — brings the Spinbox documentation site (spin-stack/website) up to a spin
  release, usually the one the installed `spin` reports: moves the pin on the sync branch, regenerates
  the reference, fixes the tooling when refgen fails before the pages, sorts refgen's findings into
  hard failures and stale reads, fans the pages out to agents on disjoint files, checks every inline
  `spin` command in the prose against the real binary, and verifies each change against the source
  before it lands.
- **editorial-council** — reviews, edits, or drafts articles, blog posts, and newsletters against the
  project's style guide, checks material factual claims, and reports what remains unverified.
- **once-and-only-once** — runs a whole-repository campaign so every decision is written once and
  every behavior is tested once, kept that way, with the slow paths measured and made faster and the
  bugs found on the way fixed. It reviews contract by contract from the API down, one slice read whole
  by one reader against eight questions, gives each finding a verdict (fix, merge, delete, leave)
  with formal evidence (a test that fails before and passes after, run twice, or a mutant the old
  tests miss), and hands the work to the skills above. Progress is bugs fixed, copies merged and
  overlapping tests merged; size decides nothing.

## Install (Claude Code)

```bash
claude plugin marketplace add spin-stack/skills
claude plugin install gha-optimize@ci-tools
claude plugin install test-audit@ci-tools
claude plugin install test-performance@ci-tools
claude plugin install gha-coverage-summary@ci-tools
claude plugin install kiss-yagni-review@ci-tools
claude plugin install versions-review@ci-tools
claude plugin install ui-hill-climb@ci-tools
claude plugin install code-to-zero@ci-tools
claude plugin install d2-diagrams@ci-tools
claude plugin install editorial-council@ci-tools
claude plugin install website-docs-sync@ci-tools
claude plugin install once-and-only-once@ci-tools
```

Or inside a Claude Code session:

```
/plugin marketplace add spin-stack/skills
/plugin install gha-optimize@ci-tools
/plugin install test-audit@ci-tools
/plugin install test-performance@ci-tools
/plugin install gha-coverage-summary@ci-tools
/plugin install kiss-yagni-review@ci-tools
/plugin install versions-review@ci-tools
/plugin install ui-hill-climb@ci-tools
/plugin install code-to-zero@ci-tools
/plugin install d2-diagrams@ci-tools
/plugin install editorial-council@ci-tools
/plugin install website-docs-sync@ci-tools
/plugin install once-and-only-once@ci-tools
```

Then, in any repository with GitHub Actions:

```
/gha-optimize:gha-optimize
```

or just ask: "our CI takes 12 minutes per PR, find out why and how to cut it".

For tests, `test-audit` triggers whenever Claude writes, changes, or reviews tests, or run it explicitly:

```
/test-audit:test-audit
```

or ask: "audit the tests in pkg/storage for low-value or duplicated coverage".

`test-performance` only runs when invoked explicitly:

```
/test-performance:test-performance
```

for example `/test-performance:test-performance the storage package tests take 90s and 2GB RSS`.

## Install (Codex)

```bash
codex plugin marketplace add spin-stack/skills
codex plugin add gha-optimize@ci-tools
codex plugin add test-audit@ci-tools
codex plugin add test-performance@ci-tools
codex plugin add gha-coverage-summary@ci-tools
codex plugin add kiss-yagni-review@ci-tools
codex plugin add versions-review@ci-tools
codex plugin add ui-hill-climb@ci-tools
codex plugin add code-to-zero@ci-tools
codex plugin add editorial-council@ci-tools
codex plugin add website-docs-sync@ci-tools
codex plugin add once-and-only-once@ci-tools
```

Use the same natural-language requests as above. Invoke `test-performance`
explicitly in Codex (`$test-performance`) as it is intentionally opt-in. For coverage,
invoke `$gha-coverage-summary` or ask to add a GitHub Actions coverage summary.

## Update

Refresh the marketplace, then update each installed plugin.

Claude Code:

```bash
claude plugin marketplace update ci-tools
claude plugin update <plugin>@ci-tools   # for each installed plugin, e.g. editorial-council@ci-tools
```

Restart Claude Code to load the new versions. Inside a session, `/plugin marketplace update ci-tools`
refreshes the catalog and `/plugin` lists installed plugins with their available updates.

Codex:

```bash
codex plugin marketplace upgrade ci-tools
codex plugin add <plugin>@ci-tools   # re-run for each installed plugin
```

`upgrade` refreshes the Git snapshot; re-running `add` installs the refreshed version of the plugin.

## KISS / YAGNI review

After installation, invoke with a concrete scope:

- Codex: `$kiss-yagni-review review the staged diff`
- Claude Code: `/kiss-yagni-review:kiss-yagni-review review the staged diff`

The same skill and bundled references run in both hosts, without MCP dependencies
or host-specific tool names. See the [skill](plugins/kiss-yagni-review/skills/kiss-yagni-review/SKILL.md),
the [Cheney criteria and source](plugins/kiss-yagni-review/skills/kiss-yagni-review/references/dave-cheney.md),
the [Go standard-library replacement catalog](plugins/kiss-yagni-review/skills/kiss-yagni-review/references/go-stdlib-replacements.md),
and the [repository context, risk tier and rounds reference](plugins/kiss-yagni-review/skills/kiss-yagni-review/references/review-context.md),
which includes a `REVIEW.md` template for code owners.
Skill format and invocation: [OpenAI documentation](https://learn.chatgpt.com/docs/build-skills)
and [Claude Code documentation](https://code.claude.com/docs/en/skills).

## Code to zero

Use this when the goal is behavior-preserving deletion of production code, not a test cleanup:

- Codex: `$code-to-zero reduce the changed production code without changing behavior`
- Claude Code: `/code-to-zero:code-to-zero reduce the changed production code without changing behavior`

The skill treats the current tests, fixtures, fuzz corpora, and CI checks as immutable evidence. It
does not add or alter them; route test quality, coverage, and obsolete-test work to `test-audit`.
See the [skill](plugins/code-to-zero/skills/code-to-zero/SKILL.md).

## versions.yaml review

In a spin-stack checkout (one directory per repository), ask "are there updates?" or run:

- Claude Code: `/versions-review:versions-review`
- Codex: `$versions-review`

It needs Go (each repository pins `go tool versions` in its go.mod), `gh` logged in (the GitHub
release checks borrow its token; seven repositories at once are past the anonymous limit), `git` and
Task. See the [skill](plugins/versions-review/skills/versions-review/SKILL.md).

## Website docs against a spin release

In a spin-stack checkout with the website and a `spin` binary, ask "is the documentation current?" or run:

- Claude Code: `/website-docs-sync:website-docs-sync`
- Codex: `$website-docs-sync`

It needs Go, `gh` logged in with read access to spin, `git`, Task and the `spin` binary. See the
[skill](plugins/website-docs-sync/skills/website-docs-sync/SKILL.md).

## UI hill climbing

In the repository of a web app, with the app running locally on realistic data:

- Claude Code: `/ui-hill-climb:ui-hill-climb revamp the dashboard and settings`
- Codex: `$ui-hill-climb`

It needs Node and Playwright in the target repository (`npm i -D playwright @axe-core/playwright`),
and for an independent council at least one other model CLI (`codex`, `claude`, `gemini`). It works
on a branch in a worktree and opens a draft PR; it never merges. Product direction files live in
`references/` ([Spinbox](plugins/ui-hill-climb/skills/ui-hill-climb/references/spinbox.md)). See the
[skill](plugins/ui-hill-climb/skills/ui-hill-climb/SKILL.md) and the
[council](plugins/ui-hill-climb/skills/ui-hill-climb/references/council.md).

## Editorial Council

Review, edit, or draft articles, blog posts, and newsletters. The skill applies
any relevant project style guide, checks material factual claims against
available sources, and reports what remains unverified.

- Codex `$editorial-council review this draft`
- Claude Code `/editorial-council:editorial-council review this draft`

See the [skill](plugins/editorial-council/skills/editorial-council/SKILL.md) for the workflow.

## Once and only once

In any repository, with a goal like "remove duplicated code and make sure nothing is tested twice":

- Claude Code: `/once-and-only-once:once-and-only-once`
- Codex: `$once-and-only-once`

It delegates to `kiss-yagni-review`, `code-to-zero`, `test-audit`, `test-performance` and
`gha-optimize`, so install those too. See the
[skill](plugins/once-and-only-once/skills/once-and-only-once/SKILL.md).

## Requirements

For **gha-optimize**:

- `gh` installed and authenticated (`gh auth status`) with read access to the target repo's Actions
- `jq`, `python3` (standard library only)

**test-audit** and **test-performance** have no extra requirements; they use the target repository's own
test runner and tooling. `test-performance` uses `/usr/bin/time` for CPU/RSS numbers when available.

## Layout

```
.claude-plugin/marketplace.json          Claude catalog (also recognized by Codex)
plugins/gha-optimize/
  .claude-plugin/plugin.json             plugin manifest (bump "version" on every release)
  plugin.json                            portable Codex/Agent Plugins manifest
  skills/gha-optimize/
    SKILL.md                             procedure, output format, PR acceptance criteria
    references/directive.md              full optimization principles
    references/gh-data-collection.md     gh CLI commands and data rules
    references/fail-fast.md              the layers that stop a run at its first failure
    references/platform.md               platform capabilities and prices as of October 2026
    scripts/collect_runs.sh              read-only history download
    scripts/gha_metrics.py               baseline / A-B metrics
plugins/test-audit/
  .claude-plugin/plugin.json             plugin manifest (bump "version" on every release)
  plugin.json                            portable Codex/Agent Plugins manifest
  skills/test-audit/
    SKILL.md                             authoring gate, junk patterns, audit workflow
    CAMPAIGN.md                          whole-subsystem pruning campaign
plugins/test-performance/
  .claude-plugin/plugin.json             plugin manifest (bump "version" on every release)
  plugin.json                            portable Codex/Agent Plugins manifest
  skills/test-performance/
    SKILL.md                             benchmark, diagnose, and fix test-suite hotspots
plugins/gha-coverage-summary/
  .claude-plugin/plugin.json             Claude Code manifest
  plugin.json                            portable Codex/Agent Plugins manifest
  skills/gha-coverage-summary/
    SKILL.md                             local coverage summary and artifact workflow
```

The `kiss-yagni-review` plugin follows the same layout: manifests at its root and
`skills/kiss-yagni-review/` containing `SKILL.md` and `references/`. So does `versions-review`:
`skills/versions-review/SKILL.md` and `scripts/check_all.sh`, the parallel check. And
`ui-hill-climb`: `SKILL.md`, `references/` (council, review schema, product directions) and
`scripts/` (`capture.mjs`, `ledger.py`).
`code-to-zero` follows the same plugin layout and keeps its self-contained reduction workflow in
`skills/code-to-zero/SKILL.md`. So does `once-and-only-once`, whose `SKILL.md` names the sibling
skills it hands work to.

## Validate before pushing

```bash
claude plugin validate .
claude plugin validate ./plugins/gha-optimize
claude plugin validate ./plugins/test-audit
claude plugin validate ./plugins/test-performance
claude plugin validate ./plugins/gha-coverage-summary
claude plugin validate ./plugins/kiss-yagni-review
claude plugin validate ./plugins/versions-review
claude plugin validate ./plugins/ui-hill-climb
claude plugin validate ./plugins/code-to-zero
claude plugin validate ./plugins/website-docs-sync
claude plugin validate ./plugins/once-and-only-once
task lint
```

`task lint` is what CI runs: `scripts/validate.sh`, and go-tools' gates, which fail on a workflow
step that is not one task and on a package install that skips Socket Firewall. It needs
[Task](https://taskfile.dev), Go, Node, `jq`, `python3` and `rg`.
