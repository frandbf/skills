# ci-tools — Claude Code and Codex plugin marketplace

Contains three plugins:

- **gha-optimize** — analyzes and optimizes GitHub Actions workflows: it pulls real run history with `gh`,
  builds a baseline (p50/p90 PR wait, runner-minutes, per-phase breakdown, slowest shard, flakes), finds the
  critical path, and proposes changes in a fixed format with before/after validation.
- **test-audit** — a language-agnostic value bar for tests: gates new tests at write time and audits existing
  suites for low-value, implementation-coupled, or duplicative tests and the test-only production seams they
  keep alive. Includes a campaign mode for pruning a whole subsystem's test surface.
- **test-performance** — a language-agnostic workflow for making test suites faster and lighter: baseline
  wall time, import/startup cost, CPU, RSS, and heap growth, fix the real hotspot, and re-measure without
  losing coverage.

## Install (Claude Code)

```bash
claude plugin marketplace add spin-stack/skills
claude plugin install gha-optimize@ci-tools
claude plugin install test-audit@ci-tools
claude plugin install test-performance@ci-tools
```

Or inside a Claude Code session:

```
/plugin marketplace add spin-stack/skills
/plugin install gha-optimize@ci-tools
/plugin install test-audit@ci-tools
/plugin install test-performance@ci-tools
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
```

Use the same natural-language requests as above. Invoke `test-performance`
explicitly in Codex (`$test-performance`) as it is intentionally opt-in.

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
```

## Validate before pushing

```bash
claude plugin validate .
claude plugin validate ./plugins/gha-optimize
claude plugin validate ./plugins/test-audit
claude plugin validate ./plugins/test-performance
./scripts/validate.sh
```
