# ci-tools — Claude Code plugin marketplace

Contains one plugin, **gha-optimize**, with a skill that analyzes and optimizes GitHub Actions workflows:
it pulls real run history with `gh`, builds a baseline (p50/p90 PR wait, runner-minutes, per-phase breakdown,
slowest shard, flakes), finds the critical path, and proposes changes in a fixed format with before/after validation.

## Install (Claude Code)

```bash
claude plugin marketplace add spin-stack/skills
claude plugin install gha-optimize@ci-tools
```

Or inside a Claude Code session:

```
/plugin marketplace add spin-stack/skills
/plugin install gha-optimize@ci-tools
```

Then, in any repository with GitHub Actions:

```
/gha-optimize:gha-optimize
```

or just ask: "our CI takes 12 minutes per PR, find out why and how to cut it".

## Requirements

- `gh` installed and authenticated (`gh auth status`) with read access to the target repo's Actions
- `jq`, `python3` (standard library only)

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
```

## Validate before pushing

```bash
claude plugin validate .
claude plugin validate ./plugins/gha-optimize
```
