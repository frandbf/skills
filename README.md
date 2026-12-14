# ci-tools

A plugin marketplace for [Claude Code](https://code.claude.com/docs/en/skills) and
[Codex](https://learn.chatgpt.com/docs/build-skills): skills for CI, tests, code review and
writing. Every skill runs the same in both hosts, without MCP servers or host-specific tool names.

## Plugins

| Plugin | What it does |
|---|---|
| [gha-optimize](plugins/gha-optimize/skills/gha-optimize/SKILL.md) | Measures GitHub Actions workflows from real run history (`gh`), finds the critical path, wasted minutes and tests run twice, and proposes changes with before/after numbers. Draws a run as a Perfetto timeline. |
| [test-audit](plugins/test-audit/skills/test-audit/SKILL.md) | A value bar for tests: gates new tests as they are written and audits suites for low-value, implementation-coupled or duplicated tests, and the test-only seams they keep alive. |
| [test-performance](plugins/test-performance/skills/test-performance/SKILL.md) | Makes test suites faster and lighter: baseline wall time, startup cost, CPU, RSS and heap, fix the real hotspot, re-measure without losing coverage. Opt-in. |
| [gha-coverage-summary](plugins/gha-coverage-summary/skills/gha-coverage-summary/SKILL.md) | Adds a coverage Job Summary and a retained HTML artifact to an existing GitHub Actions test job (Go, Vitest, Jest), with no PR comments or external services. |
| [kiss-yagni-review](plugins/kiss-yagni-review/skills/kiss-yagni-review/SKILL.md) | Reviews code for unnecessary complexity (KISS, YAGNI, Dave Cheney's principles) and hand-rolled code the standard library already covers. Reports only findings verified against the repository's own rules. |
| [code-to-zero](plugins/code-to-zero/skills/code-to-zero/SKILL.md) | Deletion-first reduction of production code that keeps observable behavior; the existing tests are the oracle and are never touched. Opt-in. |
| [once-and-only-once](plugins/once-and-only-once/skills/once-and-only-once/SKILL.md) | A whole-repository campaign: every decision written once, every behavior tested once, slow paths made faster, each finding backed by a failing test or a surviving mutant. Delegates to the skills above. |
| [ui-hill-climb](plugins/ui-hill-climb/skills/ui-hill-climb/SKILL.md) | Revamps a web UI by visual hill climbing: real browser screenshots each round, judged blind by reviewers from different model families, accepted only on pairwise wins and automated checks. Long and costly; opt-in. |
| [d2-diagrams](plugins/d2-diagrams/skills/d2-diagrams/SKILL.md) | Draws D2 diagrams that read well where they are published: layout engine chosen by shape, styles as classes, a pinned D2, and a look at the render before calling it done. |
| [editorial-council](plugins/editorial-council/skills/editorial-council/SKILL.md) | Reviews, edits or drafts articles and posts against the project's style guide, checks material claims, and reports what remains unverified. |

Two plugins only work inside a [spin-stack](https://github.com/spin-stack) checkout:

| Plugin | What it does |
|---|---|
| [versions-review](plugins/versions-review/skills/versions-review/SKILL.md) | Finds what every `versions.yaml` pins behind its upstream and turns it into one proposal, one PR per repository. |
| [website-docs-sync](plugins/website-docs-sync/skills/website-docs-sync/SKILL.md) | Brings the Spinbox documentation site up to a `spin` release. |

## Install

Claude Code:

```bash
claude plugin marketplace add spin-stack/skills
claude plugin install <plugin>@ci-tools      # e.g. gha-optimize@ci-tools
```

Codex:

```bash
codex plugin marketplace add spin-stack/skills
codex plugin add <plugin>@ci-tools
```

Inside a Claude Code session, `/plugin marketplace add spin-stack/skills` and `/plugin install
<plugin>@ci-tools` do the same.

## Use

Ask in plain words, and the skill whose description matches loads itself:

- "our CI takes 12 minutes per PR, find out why and how to cut it" (gha-optimize)
- "audit the tests in pkg/storage for low-value or duplicated coverage" (test-audit)
- "review the staged diff for overengineering" (kiss-yagni-review)

Or invoke one by name: `/<plugin>:<plugin>` in Claude Code (`/gha-optimize:gha-optimize`),
`$<plugin>` in Codex (`$gha-optimize`). The opt-in skills (test-performance, code-to-zero,
ui-hill-climb) run only when invoked or asked for by name.

## Update

Claude Code:

```bash
claude plugin marketplace update ci-tools
claude plugin update <plugin>@ci-tools
```

Then restart Claude Code. Codex:

```bash
codex plugin marketplace upgrade ci-tools
codex plugin add <plugin>@ci-tools           # installs the refreshed version
```

## Requirements

Most skills use the target repository's own tools. The extras:

- **gha-optimize**: `gh` logged in with read access to the repository's Actions, `jq`, `python3`.
- **test-performance**: `/usr/bin/time` for CPU and RSS, when available.
- **ui-hill-climb**: Node and Playwright in the target repository
  (`npm i -D playwright @axe-core/playwright`), the app running locally, and at least one other
  model CLI (`codex`, `claude`, `gemini`) for an independent council.
- **d2-diagrams**: downloads a pinned, checksum-verified D2; `rsvg-convert` to check the render.
- **versions-review**, **website-docs-sync**: Go, `gh`, `git` and [Task](https://taskfile.dev).

## Layout

Each plugin is a directory under `plugins/`:

```
.claude-plugin/marketplace.json     the catalog (Claude Code; Codex reads it too)
plugins/<plugin>/
  .claude-plugin/plugin.json        Claude Code manifest: bump "version" on every release
  plugin.json                       portable Codex / Agent Plugins manifest
  skills/<plugin>/
    SKILL.md                        the skill
    references/                     loaded when the skill needs them
    scripts/                        helpers the skill runs
```

## Contributing

Run what CI runs before pushing:

```bash
task lint
```

That is `scripts/validate.sh` plus go-tools' workflow gates; it needs [Task](https://taskfile.dev),
Go, Node, `jq`, `python3` and `rg`. `claude plugin validate ./plugins/<plugin>` checks a single
plugin.

## License

[MIT](LICENSE)
