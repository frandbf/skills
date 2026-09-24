# ci-tools — Claude Code plugin marketplace

Contains two plugins:

- **gha-optimize** — analyzes and optimizes GitHub Actions workflows: it pulls real run history with `gh`,
  builds a baseline (p50/p90 PR wait, runner-minutes, per-phase breakdown, slowest shard, flakes), finds the
  critical path, and proposes changes in a fixed format with before/after validation.
- **test-audit** — a language-agnostic value bar for tests: gates new tests at write time and audits existing
  suites for low-value, implementation-coupled, or duplicative tests and the test-only production seams they
  keep alive. Includes a campaign mode for pruning a whole subsystem's test surface.

## Install (Claude Code)

```bash
claude plugin marketplace add spin-stack/skills
claude plugin install gha-optimize@ci-tools
claude plugin install test-audit@ci-tools
```

Or inside a Claude Code session:

```
/plugin marketplace add spin-stack/skills
/plugin install gha-optimize@ci-tools
/plugin install test-audit@ci-tools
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

## Requirements

For **gha-optimize**:

- `gh` installed and authenticated (`gh auth status`) with read access to the target repo's Actions
- `jq`, `python3` (standard library only)

**test-audit** has no extra requirements; it uses the target repository's own test runner and tooling.

## Layout

```
.claude-plugin/marketplace.json          marketplace catalog
plugins/gha-optimize/
  .claude-plugin/plugin.json             plugin manifest (bump "version" on every release)
  skills/gha-optimize/
    SKILL.md                             procedure, output format, PR acceptance criteria
    references/directive.md              full optimization principles
    references/gh-data-collection.md     gh CLI commands and data rules
    scripts/collect_runs.sh              read-only history download
    scripts/gha_metrics.py               baseline / A-B metrics
plugins/test-audit/
  .claude-plugin/plugin.json             plugin manifest (bump "version" on every release)
  skills/test-audit/
    SKILL.md                             authoring gate, junk patterns, audit workflow
    CAMPAIGN.md                          whole-subsystem pruning campaign
```

## Validate before pushing

```bash
claude plugin validate .
claude plugin validate ./plugins/gha-optimize
claude plugin validate ./plugins/test-audit
```
