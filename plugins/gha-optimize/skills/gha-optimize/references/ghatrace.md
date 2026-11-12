# ghatrace: why a lane runs in sequence

[ghatrace](https://spin-stack.github.io/go-tools/ghatrace/) (`github.com/spin-stack/go-tools/cmd/ghatrace`) draws a run from the run alone: jobs with their wait for a runner, steps, a composite action's own steps (read from the job's log), spans a job records with `ghatrace span` or the Go package's `ghatrace.Record`, and `go test -json` as packages and tests (`ghatrace gotest`). Its last job writes `trace.html`, `trace.json` (Perfetto) and the run's summary, with the critical path of jobs inferred from the timestamps.

`ci_timeline.py` draws what the API has (jobs and steps). ghatrace sees inside a step, and that is where this pass looks: **which parts run one after another, whether they have to, and what overlapping them would save at most.** It is a second pass, after the baseline (Phase 3) and the critical path (Phase 4) say which lanes matter.

## When it applies

The repository already runs ghatrace: a workflow with `ghatrace run`, artifacts named `ghatrace-*`, `trace.html` / `trace.json` among a run's artifacts. Find it with `rg -l ghatrace .github/workflows`. Do not add ghatrace to a repository as part of an analysis; proposing it is a P2-sized change of its own (a final job on `ubuntu-slim`, `if: always()`, off the gate's critical path, as its docs show).

## Collect the last runs

```bash
"$SKILL_DIR/scripts/collect_ghatrace.sh" -w ci.yml -n 20 -o /tmp/gha-ghatrace   # [-e event] [-b branch]
python3 "$SKILL_DIR/scripts/ghatrace_serial.py" /tmp/gha-ghatrace               # [--min 1] [--lane REGEX] [--json]
```

- The source is `trace.html`, not `trace.json`: the page embeds the tree (job > step > span > package > test) with parents, the Perfetto file only tracks packed by time.
- Artifacts uploaded with `archive: false` (as ghatrace's docs recommend) break `gh run download` ("not a valid zip file"). The collector reads them through `repos/{repo}/actions/artifacts/{id}/zip`, which returns the stored file as it is.
- Pages expire with the artifact's `retention-days`. When `trace.html` is gone, the collector writes it again with `ghatrace run -repo R -run ID` if a ghatrace is at hand (`go tool ghatrace` where `go.mod` has it, else on `PATH`, else `-g`). Jobs and steps come back while the run exists, composite steps while its logs are kept, spans only while the `ghatrace-*` artifacts are, which is often a few days. `index.tsv` says which runs came from the artifact, which were regenerated without spans, and which are missing: report it, and do not compare a span-less run's inside with one that has spans.
- Same rules as Phase 2: one workflow and one event per population, at least 20 runs, never commit what was downloaded.

## Read the output

For every node with two or more children of at least `--min` seconds (5 by default; 1 to see tests inside a Go package), across the runs, as medians:

| column | meaning |
|---|---|
| `sum` | the children's time added up |
| `union` | the time at least one of them ran |
| `conc` | `sum / union`; 1.0 is a staircase |
| `ceiling` | `union − longest child`: the most full overlap could save, before dependencies and cores |
| `crit` | share of runs where the node's job was on the critical path |

Rows are ranked by `ceiling` weighted by `crit`. A staircase off the critical path does not shorten the PR wait; it can still shorten the job, which is cost on a runner billed by time (a self-hosted fleet on EC2 included). Say which of the two a proposal targets.

Also printed: the critical chain of jobs and how often each chain occurs (one shard on it in most runs is a balance signal, P7), and each job's wait for a runner (a job queued late because the fleet was full looks like a dependency in a waterfall, and is P9, not a `needs`).

## Why it is serial: read the code, not the trace

The trace says that children ran one after another. The reason is in the workflow, the task runner, or the tests. For each of the top rows, find it and classify:

| what runs in sequence | where the reason usually is | what can change |
|---|---|---|
| jobs | `needs:`; a `concurrency` group; a runner wait | drop a `needs` that carries no artifact or decision; a gate is fail-fast's job (`fail-fast.md`) |
| a job's steps | steps are sequential unless `background:` / `parallel:` | `parallel:` for I/O steps (`platform.md`); a composite action cannot hold `parallel`, but can itself be a background step, or its parts can move into the workflow |
| a composite action's steps | the action's `runs.steps` | the same; first check what each one costs in every lane, since a composite runs in every job that uses it |
| spans inside a step | a task runner: Taskfile `cmds` (sequential) vs `deps` (parallel), make without `-j`, a script's `&&`, a Go runner's loop | overlap what shares nothing; keep the order where one writes what the next reads |
| go test packages | `-p 1`, a shared fixed resource (port, container name, database), the runner's cores | per-package resources; `-p` from the cores |
| tests inside a package | no `t.Parallel()`, `-parallel 1`, shared global state, a `TestMain` holding a lock | `t.Parallel()` where the test owns its state; that is the test's change (the `test-audit` and `test-performance` skills), not CI's |

Classify each row as one of:

- **dependency**: the next child reads what the previous one wrote (setup → bring a stack up → test it). Overlap is not available. Shorten the parts, cache them, or share them between lanes.
- **shared resource**: they would collide on a port, a container name, a directory, a database, memory or disk. Overlap needs isolation first, and that isolation is the proposal.
- **no reason found**: nothing in the code or the history explains the order. This is the candidate. Before proposing, look for one in the commit that introduced the order, comments, or the PR. A sequence is often there because overlapping it once failed (timeouts on a cold cache, a disk filled).
- **deliberate**: the code says why (fail-fast order: cheap and frequent failures first; a cold cache that must be filled once). Record it under "What NOT to change".

**Go tests: a parallel test's span includes its pause.** A test that calls `t.Parallel()` starts at its `=== RUN`, pauses until the package's sequential tests finish, and ends with them all, so its span covers the wait, and `sum` and `conc` for a package overstate its parallelism. The `--- PASS (Xs)` time excludes the pause. To separate the two classes from a trace, a test is sequential when the next test starts after it ends. The package's wall is then the sequential tests' sum plus the parallel phase after the last of them. A sharder that balances the sum of every test's seconds is balancing the wrong quantity whenever both classes exist.

Overlap on one runner scales I/O, not CPU (`platform.md`). Two CPU-bound children on a 2-core runner gain little; `conc` above 1 with children much longer than when they ran alone means they are fighting for cores. The "already overlapped" table is where to check that an overlap pays.

## In the proposal

The Evidence of a proposal from this pass quotes the row: path, runs, crit, sum, union, conc, ceiling. It also quotes the line of code that serializes the children and its classification. Expected impact is never the ceiling: estimate it from the dependencies that remain, and validate with the same collector and `ghatrace_serial.py` on ≥ 20 runs after the change, next to `gha_metrics.py --split-at`.
