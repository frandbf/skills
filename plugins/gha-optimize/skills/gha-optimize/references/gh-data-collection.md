# Data collection with the GitHub CLI (`gh`)

How to obtain real GitHub Actions history before inferring performance from YAML. The scripts in `scripts/` automate sections 2–5 and 9; do the rest by hand when relevant.

Before inferring performance from YAML, try to obtain real historical data from the repository. If `gh` is installed, authenticated, and has access to the repository, **use it as the primary source for analyzing past GitHub Actions runs**. Do not ask the user for metrics that can be obtained directly with `gh`.

## 1. Check availability

First check:

```bash
command -v gh
gh auth status
gh repo view --json nameWithOwner
```

If `gh` is unavailable, not authenticated, or lacks sufficient permissions, continue with the available information and state the limitation explicitly. Do not modify authentication or permissions.

---

## 2. Extract workflow history

Get enough recent runs to distinguish normal behavior from outliers:

```bash
gh run list --limit 100 \
  --json databaseId,workflowName,event,status,conclusion,createdAt,startedAt,updatedAt,headBranch,headSha
```

Filter by workflow when useful:

```bash
gh run list \
  --workflow <workflow> \
  --limit 100 \
  --json databaseId,event,status,conclusion,createdAt,startedAt,updatedAt,headBranch,headSha
```

Do not base performance conclusions on one or two runs. As an initial reference, analyze **20–50 comparable runs**, and increase the sample when variability is high.

---

## 3. Inspect the jobs of each run

For relevant runs:

```bash
gh run view <run-id> --json jobs
```

Extract when available: job name, `startedAt`, `completedAt`, conclusion, steps, step `startedAt`, step `completedAt`.

This lets you separate:

```text
runner/setup
checkout
dependency install
cache
build
test
artifact/cache upload
```

Do not use only the overall run duration if the internal jobs let you locate the bottleneck.

---

## 4. Use the API when `gh run` does not expose enough

`gh api` queries GitHub Actions directly.

```bash
# runs
gh api repos/{owner}/{repo}/actions/runs --paginate

# jobs of a run
gh api repos/{owner}/{repo}/actions/runs/<run-id>/jobs --paginate

# workflows
gh api repos/{owner}/{repo}/actions/workflows
```

When you need repeated data, prefer `gh api --jq '...'` to reduce volume and extract only the needed fields:

```bash
gh api repos/{owner}/{repo}/actions/runs/<run-id>/jobs \
  --paginate \
  --jq '.jobs[] | {name, started_at, completed_at, conclusion}'
```

For billable time per run (where the plan exposes it):

```bash
gh api repos/{owner}/{repo}/actions/runs/<run-id>/timing
```

---

## 5. Determine required checks and branch protection

Do not assume every job matters for merge. When permissions allow, inspect branch protection and rulesets:

```bash
gh api repos/{owner}/{repo}/branches/<branch>/protection
gh api repos/{owner}/{repo}/rulesets
gh api repos/{owner}/{repo}/rules/branches/<branch>     # effective rules for a branch
```

Use this to distinguish `required`, `blocking`, `informational`, and `post-merge`. If the API does not allow you to determine it because of permissions or configuration, say so explicitly and do not invent it.

---

## 6. Analyze the merge queue separately

Look for runs whose event is `merge_group`, when the repository uses a merge queue:

```bash
gh run list \
  --event merge_group \
  --limit 50 \
  --json databaseId,workflowName,createdAt,startedAt,updatedAt,conclusion
```

Do not automatically mix statistics from `pull_request`, `push`, `merge_group`, and `schedule`. Each run type can have a different critical path.

---

## 7. Detect cancelled or wasted runs

Use history to quantify runs that were cancelled, superseded, failed during setup, or re-run:

```bash
gh run list \
  --limit 100 \
  --json databaseId,event,conclusion,headBranch,headSha,createdAt,updatedAt,attempt
```

An older gh (2.46, Ubuntu's) refuses `attempt` and lists nothing; drop the field there, and count re-runs from the jobs' `run_attempt` instead.

Look especially for multiple runs of the same PR or branch that became obsolete after new pushes. This can justify:

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
```

but do not add it without first checking that cancelling earlier runs is semantically safe.

A failed run that kept going is wasted work of the same kind. `gha_metrics.py` prints a fail-fast table per workflow × event: time to the first failed job, runner-minutes the other jobs of that run consumed after it, how many jobs were still running at that moment, and which job fails first. Those numbers are the evidence a fail-fast proposal needs (`fail-fast.md`). A cancelled run that contains a failed job counts there as a failure, not as superseded work. To see what one such run did:

```bash
gh run view <id> --json jobs --jq '.jobs[] | [.name, .conclusion, .startedAt, .completedAt] | @tsv' | sort -k3
```

---

## 8. Investigate failures and flakes

For failed jobs:

```bash
gh run view <run-id> --log-failed
# or
gh run view <run-id> --log
```

Use the logs to distinguish:

```text
real test failure
flake
timeout
network stall
registry error
runner failure
checkout failure
```

Do not automatically classify every intermittent failure as a flake. Look for historical repetition (e.g. the same job failing and passing on the same SHA).

---

## 9. Build metrics from history

From the collected runs, try to compute:

```text
workflow duration p50 / p90 / max
critical path p50 / p90
job duration p50 / p90
checkout duration
install duration
test duration
slowest shard
cancelled run rate
failure rate
flake indicators
```

With enough data, compare by workflow, event, branch, runner type, and matrix configuration. Avoid mixing different populations.

---

## 10. Compare before and after a change

If the repository has commits before and after an optimization, use GitHub Actions history for an A/B comparison:

```text
before: 20 comparable runs
after:  20 comparable runs
```

Compare p50, p90, max, failure rate, and slowest shard. Do not declare an improvement based solely on the run of the PR that introduced the optimization.

---

## 11. Use real data before estimates

Source priority:

```text
1. Real GitHub Actions history
2. Job/step logs and timings
3. Workflow configuration
4. Repository structure
5. Estimates
```

If a value can be measured with `gh`, avoid estimating it. For example, don't say "checkout probably takes a while" if you can fetch 30 runs and determine `checkout p50 = 24 s`, `checkout p90 = 39 s`.

The repository's and organization's Insights tab (Actions Performance Metrics, GA since March 2025) shows run and queue times and failure rates per workflow and job for up to a year. It has no REST API, so it does not replace `collect_runs.sh`; use it to cross-check a baseline and to see a trend that 100 runs cannot.

---

## 12. No destructive changes through `gh`

During analysis, use `gh` in read-only mode. Unless explicitly instructed, do not:

```text
cancel runs
re-run workflows
edit secrets
edit variables
change branch protection
change rulesets
trigger workflows
merge PRs
```

The initial goal is to observe and measure.

---

## 13. Persist a small sample for local analysis

If you need to compute percentiles or correlate jobs, you can temporarily save JSON:

```bash
gh run list \
  --limit 100 \
  --json databaseId,workflowName,event,conclusion,createdAt,startedAt,updatedAt \
  > /tmp/gha-runs.json
```

and combine it with job information. Do not add these artifacts to the repository.

---

## 14. Recommended procedure

When `gh` is available, follow this order:

```text
inspect workflows
        ↓
gh auth/repo check
        ↓
list recent runs
        ↓
separate by event/workflow
        ↓
inspect jobs and steps
        ↓
identify required/critical path
        ↓
calculate baseline
        ↓
inspect YAML/code
        ↓
form hypothesis
        ↓
propose minimal change
```

The YAML explains **how CI is supposed to work**. GitHub Actions history shows **how it actually works**. Use both, but prioritize observed evidence over assumptions.
