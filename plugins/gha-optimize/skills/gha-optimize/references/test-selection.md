# Test selection and the test surface

Read this when tests dominate the critical path or the bill, or when asked to run fewer tests. It answers three questions in order: are tests the problem, is the same work being done twice, and only then, which tests can a change skip.

## 1. Are tests the bottleneck?

Draw the run first:

```bash
python3 "$SKILL_DIR/scripts/ci_timeline.py" <run-url> -o /tmp/trace.json   # open at https://ui.perfetto.dev
```

A row per job with its steps nested and its wait for a runner shows the critical path and the idle gaps at a glance. Check that the picture agrees with `gha_metrics.py` over 20 or more runs: one run is an illustration, not a baseline.

If the test steps are not what the user waits for, selection saves money at most, so say that. Selection in a lane off the critical path leaves PR wait unchanged.

## 2. Spend in this order

Each rung is cheaper and safer than the next. Do not propose a rung until the one before is measured.

| Rung | What | How to measure it |
|---|---|---|
| 1 | Results the runner can already reuse | Go: the share of `ok ... (cached)` lines. Go keys a result on the size and mtime of the files a test opens, and a fresh checkout writes new mtimes, so a restored `GOCACHE` can still rerun everything. Print the `ok` lines where a lane's output goes to a file, or this cannot be seen |
| 2 | The same test in more than one lane | `test_signals.py`, "Same test in more than one lane" |
| 3 | Tests that should not exist | Section 6, through the `test-audit` skill |
| 4 | Change classes: docs, one stack of a monorepo | `selection_estimate.py`, classes |
| 5 | Selection by the build tool's dependency graph | `selection_estimate.py`, or the runner's own listing (section 4) |
| 6 | Selection by per-test coverage | A shadow period, only after rung 5 has been measured and fell short |
| 7 | Predictive or ML selection | A shadow period, and an answer to what code leaves the runner |

Measure the graph before designing around it. On one measured monorepo, 124 of 150 merged PRs reached the Go closure of the binaries its end-to-end lanes run, and 71 of 150 touched a full-suite trigger. So graph selection could skip those lanes on at most 26 PRs, and the median PR's wait would not move. If your numbers look like that, selection is not your wait-time lever: report it and go back to rungs 1 to 3.

A lane that runs a built binary depends on the binary's whole closure, not on the packages under test. Estimate it with `--go-closure NAME=./cmd/server`.

## 3. Estimate before building

```bash
python3 "$SKILL_DIR/scripts/selection_estimate.py" -n 150 --go-tags <the lane's tags> \
  --go-closure e2e=./cmd/server,./cmd/worker
```

Run it from the repository. It classifies each merged PR and fails towards running everything. A file no package owns, a truncated listing, and a diff above 25% of packages all count as `full`. Read `Why full` and `Under`: if one directory dominates, decide whether it is a separate stack. Pass `--other-stack web` only after checking that nothing in the other stack reads that directory; a lane that exercises the stack still has to run for those PRs, and the closure line does not count that.

Before a change class skips anything, grep what reads those files. Prose counts as `docs` only if no site, embed, or test reads it. Add `--full-trigger` for each input the defaults do not know about.

## 4. The mechanisms

Prefer the runner's or the build tool's own graph. A hand-written path map drifts as the code moves.

| Stack | Select | List without running, to measure |
|---|---|---|
| Vitest | `vitest run --changed <base>`, `vitest related <files> --run` | `vitest list --changed <base> --filesOnly` |
| Jest | `jest --changedSince=<base>`, `jest --findRelatedTests <files>`. `--onlyChanged` reads uncommitted changes, so it selects nothing in CI | add `--listTests` |
| Nx | `nx affected -t test --base=<base> --head=HEAD` | `nx show projects --affected` |
| Turborepo | `turbo run test --affected`, or `--filter='...[<base>]'` | add `--dry=json` |
| pytest | `pytest --testmon` (coverage-based; depends on a `.testmondata` that has seen the code) | shadow period |
| Go | `go list -test -deps -json ./...` gives each test binary's dependencies; select the binaries that reach a changed package | `selection_estimate.py` |
| Bazel, Pants | `bazel-diff` or `rdeps`, `--changed-since --changed-dependents=transitive` | the same query |

Known gaps:

- **Vitest** reruns everything for its config, `package.json`, setup files, and the other files its documentation lists under `changed`. Anything else is yours to add to `forceRerunTriggers`, including what a test reaches without an import: `execa('node', ['dist/index.js'])` builds no module graph.
- **Go**: a test that opens a file of another package, or runs a built binary, is invisible to the import graph. `go test`'s own cache sees files opened through `os`, but only on a run that executes the test.
- **testmon** inherits coverage.py's limits and goes stale after refactors and environment changes. Its author says that sharing `.testmondata` across runners works less well than their hosted service, so measure it rather than assuming a cached file is enough.

Be slow to adopt young tools for something that decides what not to test. As of November 2026: `go-impact-analyzer` reports affected resources rather than selecting tests and has no adoption; `pytest-tia` has no published release; PruneTest is a 0.1.0 pre-release that names external embedding and LLM services, and its page does not say what is sent to them. Codecov ATS is an open beta for Python only. CircleCI and CloudBees offer selection on their own platforms.

Do not copy a shell one-liner for Go reverse dependencies without running it. Filter paths with `git diff --name-only <base>...HEAD`, and treat an empty or failed listing as "run everything": `go test` given no packages tests the current directory and passes.

## 5. Guardrails

**Run everything when any of these changes:**

- lockfiles and manifests;
- `.github/**`, and every script or task file that decides what CI runs. This is the costliest class to get wrong: a selector that skips its own configuration cannot catch its own break;
- test runner and compiler configuration, images, tool versions;
- shared fixtures, global setup, snapshots used across packages;
- migrations, schema, generated-code sources;
- runtime configuration read at startup;
- anything the selector does not understand, and any failure of the selector itself.

**What must stay true:**

- Selection fails open. An error, a truncated listing, or an empty selection on a change that has code runs everything. The compare API returns at most 300 files, and `gh pr list --json files` at most 100: at the limit, treat it as truncated.
- A full run happens where it decides what lands: the merge queue if there is one, otherwise every push to the default branch, plus a schedule that includes slow and quarantined tests. Without a merge queue a miss lands, so the full run on `push` needs an alert someone reads and a revert path.
- A partial run proves nothing it did not run. If anything reads "this tree passed" (a release gate, a skip of later lanes, a cache of results), it must check which lanes ran on that tree, or a partial PR run becomes proof of a release.
- The required check still reports: job-level `if` and a summary job, never workflow-level `paths` (`fail-fast.md` §6).
- A person can force a full run with a label or a commit trailer.
- `fetch-depth: 0` only in the job that computes the diff, and the API's compare may make it unnecessary. Add `filter: blob:none` if that job only needs history.

**Shadow period before skipping anything.** For one or two weeks run the full suite, compute the selection beside it, and save the selected set as an artifact.

- A **miss** is a test that failed in the full run on a change whose selection did not include it, where the failure is real rather than a flake. Classify flakes first (Phase 2) or they will read as misses.
- Report recall as caught failures over real failures, plus the mean share of tests selected, each miss with its cause, and PR wait p50 and p90.
- Each miss is a missing edge: add a trigger or fix the graph. Keep measuring after the switch, because the graph keeps changing. A class whose misses exceed the bar the user sets goes back to running everything.

Selection data ages. Anything built from coverage needs a regular rebuild on the default branch, and the people who operate it own a system: lag or stale history silently selects the wrong tests, and that needs monitoring like anything else in the path.

## 6. The test surface, and the hint for the test code

CI already holds evidence about the tests. Collect it:

```bash
"$SKILL_DIR/scripts/collect_test_logs.sh" -w ci.yml -n 10 -J '<test jobs regex>' -o /tmp/gha-tests
python3 "$SKILL_DIR/scripts/test_signals.py" /tmp/gha-tests
```

Go lanes need `go test -v` or `-json` in the log. Other runners need JUnit XML as an artifact (`-a <glob>`); if there is none, adding it is the first proposal. Use at least 10 runs to look at time, and many more before saying anything about failures.

| Signal | What it may mean | What to do |
|---|---|---|
| The same test in two lanes of one run | A lane reruns another's tests, for example an integration lane that lists every package rather than only the tagged ones | Check whether the copies differ on purpose: `-race`, `-short` branches, build tags, another database. If not, change the lane's selection, which deletes no test |
| A few tests hold half the time | Sleeps, polling, a fixture started per test | `test-performance` skill. Check the timeline for where the shards wait |
| Failed and passed on one commit | Flake | P0. Fix or quarantine it |
| Package changes that rerun the most (`selection_estimate.py`) | A hub package that many tests import and that changes often, which also defeats selection | Split what changes from what is imported, a code change the user decides on |
| A full-suite trigger that dominates | Generated code or config that every package imports | Narrow what depends on it, or accept it |
| The selection has to run everything because of a file read at runtime | A hidden dependency between a test and another package's files | Move the input under the test's own `testdata`, or declare the edge |

**These signals order the reading; they do not decide.** A test that is slow, or has never failed in the window, is not thereby worthless: a guard fails only when someone breaks what it guards. Hand the candidates to the `test-audit` skill, whose retention bar and candidate evidence apply in full, and prove a redundancy by breaking the code rather than by reading it (`test-audit`, "Candidates from CI").

Report what was found as code changes the repository's owners can take: which tests to look at first and why, which hub to split, which hidden dependency to declare. Deleting tests never counts as a CI optimization by itself, and a required check or an assertion is never dropped to make a run shorter.

## 7. Many repositories

```bash
python3 "$SKILL_DIR/scripts/scan_repos.py" <directory-of-repositories>
```

It is static and gives one row per repository: test files per stack, runner, what selects today, workflow-level `paths` on PRs, and which safety nets exist. Its cells are hints from a grep. Then run `collect_runs.sh` and `gha_metrics.py` on each repository that has tests and rank by measured PR wait and runner-minutes. Propose selection only where the suite is large, tests are on the critical path, and changes are local. Most small repositories need none of this: a 2-minute gate has nothing to gain, so say so and move on. Each repository gets its own proposals and its own PR.
