# What the platform offers now (checked November 2026)

GitHub Actions changed in ways that move the cost model this skill reasons with. This file records each change, its source, and what it does to the directive's rules. Check the date of the installed runner and the repository's plan before proposing any of it; self-hosted runners need a recent `actions/runner` for the newer syntax, and GitHub Enterprise Server lags GitHub.com.

## Parallel steps inside a job (June 2026)

Source: [changelog, 2026-06-25](https://github.blog/changelog/2026-06-25-actions-steps-can-now-be-run-in-parallel/) and the workflow syntax reference, `jobs.<job_id>.steps[*].background`, `wait`, `wait-all`, `cancel`, `parallel`.

Semantics that matter for a proposal:

- `background: true` starts a `run` or `uses` step and moves on. Give it an `id` to `wait` for it or `cancel` it. At most 10 background steps run at once per job; more are queued.
- `wait: id` or `wait: [id, id]` blocks until those steps finish; `wait-all:` blocks until every active background step finishes. Outputs and environment changes of a background step are visible only after a `wait` that includes it. **A failed background step fails the job at the next `wait` or `wait-all` that includes it**, not when it fails, unless that wait step has `continue-on-error`. An implicit `wait-all` runs before post-job cleanup, so an unwaited failure still fails the job, at the very end.
- `cancel: id` sends SIGTERM, then SIGKILL after a grace period. Made for services started with `background: true`.
- `parallel:` takes a list of steps, runs them all in the background and ends with an implicit wait. Shorthand for the "build three things at once" case; `background` is the primitive.
- `wait`, `wait-all`, and `cancel` steps always run and cannot carry `if`. Neither `background` nor `parallel` works inside a composite action; a composite action can itself be a background step.

```yaml
steps:
  - uses: actions/checkout@<sha>
  - parallel:
      - uses: actions/setup-go@<sha>
        with: { go-version-file: go.mod }
      - run: docker pull postgres:17
      - run: sudo apt-get install -y --no-install-recommends ripgrep
  - run: go test ./...
```

What it changes in the cost model:

- **Same runner, same bill.** Background steps share the job's runner, so they add parallelism without starting another runner, without another rounded-up minute, and without another checkout. This is the first time the latency of a job can drop at zero marginal runner cost.
- **It scales I/O, not CPU.** On a 2-core runner, three CPU-bound builds in `parallel` finish in about the same time as in sequence. Downloads, `docker pull`, `apt`, cache restore, artifact upload, image pushes, waiting for a service to become healthy: those overlap well. Look at the step breakdown (`gha_metrics.py`, phase table) and parallelize steps whose category is network or wait, not `build` or `test`, unless the runner has idle cores.
- **Consolidation gets cheaper (directive §9).** Several small jobs that existed only to run in parallel (lint, vet, typecheck, each with its own checkout and setup) become one job with one setup and a `parallel` group. Each removed job saves one runner startup, one checkout, one rounded-up partial minute and the queue time between `needs`.
- **Non-blocking work leaves the critical path without leaving the job (directive §3).** Coverage upload, artifact upload, cache save, telemetry: `background: true` after the step that produces them, and let the implicit `wait-all` at job end collect them. The job's success still depends on them unless the wait has `continue-on-error`; decide which.
- **Services without `sleep`.** A database started with `background: true` and stopped with `cancel` replaces `docker run -d` + a polling loop + a cleanup step, and its logs stay separate from the test step's.
- **Fail-fast interaction (fail-fast.md).** Because the failure surfaces at the wait, place the `wait` for anything whose failure should stop the job as early as its result is needed, not at the end. A `parallel` group of three builds fails only once all three have finished; if one build is the usual culprit, run it in the foreground first and the other two in the background.

Before proposing: confirm the runner supports it (GitHub-hosted does; self-hosted needs the runner version the changelog names, so check `actions/runner` releases and the repository's runner fleet), and confirm nothing in the group writes to the same path or port.

## Concurrency groups with a queue (May 2026)

Source: [changelog, 2026-05-07](https://github.blog/changelog/2026-05-07-github-actions-concurrency-groups-now-allow-larger-queues/).

`concurrency.queue: max` lets a group hold up to 100 pending runs or jobs that execute in order, where before a group kept one pending run and cancelled the older one. It applies only when `cancel-in-progress` is false or unset; combining the two is a validation error. It is for deployments and other work against a shared resource. It is not for `pull_request` workflows, where `cancel-in-progress: true` (directive §13) stays the rule: a superseded PR run is waste, not a queue item.

## Pricing and runner catalogue (January 2026)

Sources: [pricing changelog, 2025-12-16](https://github.blog/changelog/2025-12-16-coming-soon-simpler-pricing-and-a-better-experience-for-github-actions/), [runner pricing reference](https://docs.github.com/en/billing/reference/actions-runner-pricing), [1 vCPU runner GA, 2026-01-22](https://github.blog/changelog/2026-01-22-1-vcpu-linux-runner-now-generally-available-in-github-actions/), [arm64 for public repositories GA, 2025-08-07](https://github.blog/changelog/2025-08-07-arm64-hosted-runners-for-public-repositories-are-now-generally-available/).

Hosted runner prices fell by up to 39% on 2026-01-01. The announced $0.002 per minute charge for self-hosted runners was postponed without a new date. Per-minute billing stays, and **each job's minutes are rounded up to the next whole minute**: a 20-second job bills one minute, and ten 20-second jobs bill ten.

| Runner (`runs-on`) | USD / minute | Note |
|---|---|---|
| `ubuntu-slim`, Linux 1 vCPU, 5 GB RAM | 0.002 | container, not a VM; 15-minute hard limit; for labelers, change detection, gate and summary jobs, lint of a few files |
| Linux 2-core x64 (`ubuntu-latest`) | 0.006 | |
| Linux 2-core arm64 (`ubuntu-24.04-arm`) | 0.005 | standard arm64 is free in public repositories, unavailable in private ones (larger arm64 runners instead) |
| Linux 4-core x64 / arm64 | 0.012 / 0.008 | |
| Linux 8-core x64 / arm64 | 0.022 / 0.014 | |
| Linux 16-core x64 / arm64 | 0.042 / 0.026 | |
| Linux 32-core x64 / arm64 | 0.082 / 0.050 | |
| Linux 64-core x64 / arm64 | 0.162 / 0.098 | |
| Windows 2-core | 0.010 | |
| macOS 3- or 4-core | 0.062 | |

Larger runners need Team or Enterprise Cloud, do not consume included minutes, and are not free for public repositories.

What it changes in the cost model:

- **Rounding makes short jobs expensive twice.** Directive §9 (consolidate small jobs) now has a price: each sub-minute job bills a full minute plus its startup. Count jobs per run × 1 minute as the floor of the bill.
- **arm64 is the cheapest change that is not a refactor**, 17% on 2-core and 36% on 8-core, when the toolchain and every binary dependency have arm64 builds and the artifacts are not architecture-specific. It is still P9 (runner infrastructure): measure first, and keep x64 where the product ships on x64 and the tests exercise architecture-dependent code.
- **`ubuntu-slim` is for the jobs that exist to decide, not to compute**: change detection, the aggregate `gate` job, labelers, notifications, a lint of changed files. One third of the price of `ubuntu-latest`, and the same rounded minute. The 15-minute limit and the container make it wrong for anything that builds, runs Docker, or needs a VM.
- **Public repositories: standard runners are free**, so there the only metric is latency; do not propose cost work on a public repository's standard runners.

## Cache (2025 to 2026)

Sources: [cache service v2, 2025-02](https://github.blog/changelog/2024-12-05-notice-of-upcoming-releases-and-breaking-changes-for-github-actions/), [cache above 10 GB, 2025-11-20](https://github.blog/changelog/2025-11-20-github-actions-cache-size-can-now-exceed-10-gb-per-repository/), [read-only cache for untrusted triggers, 2026-06-26](https://github.blog/changelog/2026-06-26-read-only-actions-cache-for-untrusted-triggers/).

- The cache backend was rewritten in February 2025 (uploads up to about 80% faster on hosted runners; `actions/cache` v4+ and runner 2.231.0+ required). Older measurements of `cache save` cost are stale; re-measure before keeping a "save is too slow" conclusion.
- The 10 GB per-repository limit is now a default an admin can raise, with the excess billed at $0.07 per GiB-month measured hourly at peak. Least-recently-used entries are evicted at the limit. Raising it is a cost decision, so a proposal must show the hit rate that the eviction is costing (directive §5).
- **Runs from untrusted triggers get a read-only cache token** (June 2026): a `pull_request` from a fork can restore the default branch's cache but cannot save. Their hit rate depends on `push` to the default branch keeping the cache warm, and a key that includes the PR's lockfile hash will miss whenever the PR changes the lockfile. Design the key for restore from the default branch (`restore-keys` with a prefix) and expect saves only from trusted events.

## Artifacts and retention

Sources: [non-zipped artifacts, 2026-02-26](https://github.blog/changelog/2026-02-26-github-actions-now-supports-uploading-and-downloading-non-zipped-artifacts/), [retention covers checks, runs and statuses, 2026-10-01](https://github.blog/changelog/2026-10-01-actions-retention-now-covers-checks-runs-and-statuses/).

- `actions/upload-artifact` v7 with `archive: false` (and `download-artifact` v8) stores files as they are. Use it for already-compressed artifacts (images, tarballs, binaries) to stop the double compression; for uncompressible content `compression-level: 0` with the default archive is the other option. Measure the upload step before and after; the changelog claims convenience, not speed.
- Retention settings now apply to checks, workflow runs and statuses as well as to artifacts and logs. Storage is billed for artifacts and logs, so shortening retention is a storage-cost lever with no effect on runner minutes.

## Workflow dependency lockfiles (November 2026)

Sources: [docs, workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles), the [`github/gh-actions-lock`](https://github.com/github/gh-actions-lock) extension, and [Hugo van Kemenade, "Lock your GitHub Actions", 2026-11-11](https://hugovk.dev/blog/2026/lock-github-actions/) for a migration done on real repositories (Pillow, CPython, release-tools, miss-islington).

What it is:

- `gh extension install github/gh-actions-lock`, then `gh actions-lock` in the repository, validates every workflow, rewrites `uses: owner/repo@<sha> # vX.Y.Z` to `uses: owner/repo@vX.Y.Z`, and writes `.github/workflows/actions.lock`. The file is machine-generated: never edit it by hand, rerun the command.
- For each dependency the lockfile records the ref, the commit, `owner_id` and `repo_id`. **The locked commit is what runs**, and what the allowed-actions policy checks. A commit that exists only in a fork or is no longer reachable from the recorded tag is rejected at run time, and the IDs catch a repository that was deleted and re-created under the same name. The lock covers transitive dependencies (actions that your actions use).
- For onboarded workflows the lockfile satisfies the "Require actions to be pinned to a full-length commit SHA" policy, so SHA pins in the YAML are no longer needed.
- It does **not** cover `jobs.<job_id>.uses` (reusable workflow calls): those stay pinned by full SHA. A reusable workflow's own actions are covered by the lockfile of the repository that defines it. It does not control inputs, secrets, or the runner image.
- Dependabot and Renovate update the lockfile with the pins. Configure a cooldown so an update does not land on the day a tag is published.
- `gh actions-lock --verify` fails when the lockfile is out of sync with the workflows or a locked pin no longer verifies upstream. GitHub publishes a `verify-lockfile.yml` template for it.
- zizmor before v1.32.0 reports tag-pinned `uses:` as unpinned; v1.32.0 is the first version that understands the lockfile. Bump zizmor in the same change that adopts the lockfile, or its check turns red.

What it changes for this skill:

- **Every workflow edit is also a lockfile edit.** In a repository with `actions.lock`, adding an action, changing its version, or adding a workflow file (a split, a new summary or gate workflow) requires rerunning `gh actions-lock` and committing the result. A PR that moves steps between jobs without touching `uses:` does not change the lock, but running the command is cheap and settles it. Write proposals with `@vX.Y.Z` tags in that case, matching the repository, not with SHAs.
- **The verify check is a deciding job, not a computing one.** It checks out, installs one `gh` extension, and reads YAML: `ubuntu-slim` (one rounded minute at $0.002) is the right runner, with a short `timeout-minutes` because it touches the network. It must not sit in front of the test fan-out (`needs`): it rarely fails, and when it does the fix is unrelated to the tests. If a cheap lint or gate job already exists, the two commands can be steps of that job, one runner and one checkout fewer; otherwise give it its own job running in parallel. Keep it free of `paths` filters if it is required (`fail-fast.md` §6), and gate it with a job-level `if` if anything.
- **Pin the extension** (`gh extension install github/gh-actions-lock --pin vX.Y.Z`) and note that the pin needs bumping by hand; Dependabot does not see it.

```yaml
  # Fails when actions.lock is out of sync with the workflows,
  # or a locked pin no longer verifies upstream.
  lockfile:
    runs-on: ubuntu-slim
    timeout-minutes: 5
    env:
      GH_TOKEN: ${{ github.token }}
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
      - run: gh extension install github/gh-actions-lock --pin v0.4.1
      - run: gh actions-lock --verify
```

Adopting the lockfile is a security change, not an optimization: it is its own PR, never mixed into one that targets latency or cost (SKILL.md Phase 7, one hypothesis per PR). An analysis that finds a repository with neither SHA pins nor a lockfile mentions it under Limitations as out of scope, with this section as the pointer.

## Observability

Source: [Actions Performance Metrics GA, 2025-03-14](https://github.blog/changelog/2025-03-14-actions-performance-metrics-are-generally-available-and-enterprise-level-metrics-are-in-public-preview/).

Repository and organization Insights show workflow and job run times, queue times and failure rates for up to a year. There is no REST API for these views, so `collect_runs.sh` stays the primary source; use Insights to cross-check a baseline and to see a year of trend that 100 runs cannot show.

## Smaller changes worth knowing

- Reusable workflows: up to 10 levels of nesting and 50 calls per run (November 2025). Deep trees add queue time per level; the limit is not the reason to flatten them, the latency is.
- Service containers accept `entrypoint` and `command` (April 2026), which removes wrapper scripts and some "wait for the service" steps.
- `schedule` accepts an IANA `timezone` (March 2026). Nightly jobs that drifted with DST can be pinned.
- Environments can be used without creating a deployment (`deployment: false`, March 2026), so a job that only needs an environment's secrets stops producing deployment records.
- `job.workflow_ref`, `job.workflow_sha`, `job.workflow_repository`, `job.workflow_file_path` (September 2026) let a reusable workflow identify itself, which matters for pinning and for attributing minutes to the right workflow.
- A runner scale set client (February 2026, public preview) lets a fleet autoscale without Kubernetes; a REST endpoint reports when a runner version stops being accepted (September 2026). Both belong to P9 and to the fleet's owners, not to a workflow change.
