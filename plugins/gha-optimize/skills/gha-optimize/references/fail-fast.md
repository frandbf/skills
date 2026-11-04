# Stop at the first failure

A failing run that keeps consuming runners is the purest waste in CI: every minute after the first red job is billed, rounded up per job, and tells the author nothing they did not already know. Every proposal in this skill states where the run stops when something fails and how many runner-minutes run past the first failure today. `gha_metrics.py` measures both (`time to first failure`, `runner-min after first failure`).

GitHub Actions has no single switch for this. Fail-fast is built in layers, from the cheapest to apply to the most invasive. Apply them in this order and stop when the measured waste is gone.

## 1. Order the steps inside a job by cost and failure probability

Put what fails most often and costs least first: formatting, vet, lint, a compile of the changed packages, schema or workflow validation. Put the expensive and rarely-failing work last: the full test suite, integration tests, image builds. A job that runs tests for 6 minutes and then fails on `gofmt` wasted 6 minutes; the reverse order fails in 10 seconds.

Shell steps must fail when a command fails: the default shell for `run` already uses `bash -e`, but a pipeline (`cmd | tee`) needs `set -o pipefail`, and `|| true` or `; exit 0` hide failures. `continue-on-error: true` belongs only on steps whose result does not affect the merge decision, and such steps belong outside the required path anyway (directive §3).

## 2. Timeouts sized to the data, on every job and on network steps

The default `timeout-minutes` is 360. A hung job on a 4-core runner at that default burns up to 6 hours at $0.012 per minute before GitHub stops it, and blocks the PR all that time. Set `timeout-minutes` on every job to about two to three times its p90, measured from history, and revisit when the suite grows. Set step-level `timeout-minutes` on anything that talks to a network: `git fetch`, registry installs, `apt`, `docker pull`, artifact download, cache restore. A step without a timeout that stalls will wait for the job timeout.

Never pick the number from intuition: `gha_metrics.py` prints p90 per job group.

## 3. Matrices: keep `fail-fast`, use `max-parallel` only as a cost cap

`strategy.fail-fast` defaults to `true`: when one matrix job fails, GitHub cancels the queued and in-progress siblings. Do not set `fail-fast: false` on a required matrix without a written reason; the usual reason, "I want to see every platform's result", belongs to an informational matrix, not to the merge decision. A job with `continue-on-error: true` does not trigger the cancellation.

`max-parallel` caps concurrent matrix jobs. It reduces peak runner usage, not total minutes, and it lengthens the critical path, so it is a cost control for concurrency limits, not a fail-fast tool.

## 4. Across jobs: a gate before the fan-out, and a cancel step when the gate is not enough

`fail-fast` does not cross job boundaries. Sibling jobs keep running after one fails; so do jobs that do not `needs` the failing one.

**A cheap gate before the fan-out.** Make the shards `needs` a short job that runs the most frequent failures (format, vet, lint, compile). The trade-off is explicit:

```text
cost saved on a failing PR    ≈ fail_rate × shards × (setup + time until the gate's failure would have surfaced)
latency added on a green PR   ≈ gate duration + one extra runner startup
```

Take the gate when the first number is clearly larger than the second across the measured population; a repository where 5% of PR runs fail does not want a 90-second gate in front of eight 3-minute shards, one where 40% fail does. The gate itself should be the cheapest runner that fits (a 1-vCPU runner for a lint of changed files, see platform.md).

**A cancel step when parallel jobs must stop together.** When the shards are siblings with no useful gate, a failing shard can cancel the run:

```yaml
jobs:
  test:
    permissions:
      contents: read
      actions: write          # only this job, only for the cancel
    steps:
      - run: go test ./...
      - if: failure()
        run: gh run cancel "$GITHUB_RUN_ID" -R "$GITHUB_REPOSITORY"
        env:
          GH_TOKEN: ${{ github.token }}
```

Costs of this pattern, to state in the proposal: `actions: write` is a broader permission than a test job needs, so grant it only on the job that cancels and never on jobs that run untrusted code (`pull_request_target`, forks); the run's conclusion becomes `cancelled`, so dashboards and `gha_metrics.py` must count a cancelled run that contains a failed job as a failure, not as superseded work; and the failing job's log stays intact, since the cancel happens after its own steps. Never apply it to deploy, publish, or release jobs.

**Merge queue.** A failed required check already removes the PR from the queue. Cancelling the rest of that run saves minutes and nothing else; the same rules apply.

## 5. The summary job must fail when anything it needs failed

A required aggregate job (`ci-ok`, `gate`, `summary`) with `if: always()` passes by default even when a dependency failed or was cancelled, because the job itself ran fine. It must look at the results:

```yaml
  gate:
    needs: [lint, test, build]
    if: always()
    runs-on: ubuntu-slim
    steps:
      - run: |
          echo '${{ toJSON(needs) }}' | jq -e 'all(.[]; .result == "success")' >/dev/null
```

`skipped` counts as not-success here, which is what a required check wants: a job that did not run must not unlock the merge. If a dependency is legitimately optional, name it in the expression rather than loosening the rule.

## 6. Run only what the change can affect, without leaving required checks pending

A workflow skipped by `paths`, `paths-ignore`, or `branches` filters leaves its checks in `Pending`, and GitHub's own documentation states that a pull request requiring those checks "will be blocked from merging". So required workflows cannot use path filters. Instead:

- a first short job computes what changed (`git diff --name-only` against the merge base, `dorny/paths-filter`, or `gh api repos/{owner}/{repo}/compare/{base}...{head}`), on the cheapest runner;
- every expensive job carries `if: needs.changes.outputs.<area> == 'true'`;
- the summary job (§5) treats `skipped` as success **only** for jobs the change could not affect, by consulting the same outputs, so the required check turns green quickly on a docs-only change.

Go to the build system when it already knows the dependency graph: `go list -deps` and `go test` on the affected packages, `turbo run test --filter=...[origin/main]`, `nx affected`, `bazel query rdeps`. Run the full suite where the risk is: `merge_group`, `push` to the default branch, and `schedule`. The merge queue keeps the full-suite guarantee, so the PR path can be selective without lowering the bar for what lands. Estimate what it would skip and shadow it first: `test-selection.md`.

## 7. Superseded work

A new push makes the previous run of the same PR obsolete. `concurrency` with `cancel-in-progress: true` on `pull_request` workflows stops it (directive §13). Do not combine it with `queue: max`, which exists for the opposite case, ordered deployments, and is rejected together with `cancel-in-progress: true`.

## What fail-fast must not do

- Hide a failure: a cancelled run must still show the failing job, and the required check must still be red.
- Remove a required check or relax an assertion to make the run end sooner (directive §22).
- Cancel deploy, publish, release, or anything with a side effect that is not idempotent.
- Broaden `permissions` beyond the job that needs them, or grant `actions: write` where untrusted code runs.
- Turn flaky tests into `continue-on-error`. A flake is a P0 reliability problem, not a fail-fast problem.

## Evidence to collect before proposing

```text
fail rate per workflow × event                      gha_metrics.py, "fail" column
time to first failure p50 / p90 (failed runs)       gha_metrics.py, fail-fast table
runner-minutes after the first failure, mean        gha_metrics.py, fail-fast table
jobs still running after the first failure, mean    gha_metrics.py, fail-fast table
which job fails first, how often                    gha_metrics.py, fail-fast table
timeout-minutes per job vs its p90                  job table (Phase 1) against gha_metrics.py
```

A fail-fast proposal without the second and third numbers is a guess.
