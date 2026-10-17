# Directive: GitHub Actions workflow optimization

Complete reference of principles. `SKILL.md` contains the procedure; this file explains the *why* and the details of each area. Read the section matching the area you are diagnosing.

## Contents

- Objective and core principle
- 1. Before modifying any workflow (workflow model, job classification)
- 2. Mandatory metrics
- 3. Analyze the critical path (and remove non-blocking work)
- 4. Checkout as infrastructure; network timeouts/retries
- 5. Caching is not free: when to remove a cache (read-only tokens on untrusted triggers)
- 6. Reduce setup before increasing parallelism (cost model)
- 7. Remove repeated setup (move to images/composite actions/snapshots)
- 8. Install only what is needed (monorepos, filters)
- 9. Consolidate small jobs (parallel steps inside one job)
- 10. Profile tests by real cost (slowest shard)
- 11. Process reuse and test isolation (opt-in)
- 12. Evaluate the toolchain before micro-optimizing YAML
- 13. Cancel stale work (`concurrency`), and stop at the first failure (`fail-fast.md`)
- 14. Merge queue as an independent consumer
- 15. Runner selection: identify the limiting resource first (prices in `platform.md`)
- 16. Optimization strategy (one hypothesis per change)
- 17. Validation (p50/p90/max, multiple runs)
- 18. Mandatory proposal format
- 19. Opportunity priority (P0–P9)
- 20. Anti-patterns
- 21. Repositories modified by coding agents
- 22. Invariants
- 23. Final decision rule
- Executive summary

---

## Objective

Your task is to optimize GitHub Actions workflows to reduce, simultaneously where possible:

1. **Feedback latency**
   - Time until the set of checks that blocks a PR or merge queue finishes.
   - Top priority for changes affecting the experience of developers and coding agents.

2. **CI cost**
   - Runner-minutes per run.
   - Runner-minutes per test.
   - Number of runners started.
   - Work wasted on stale runs, repeated setup, or inefficient parallelism.

Do not optimize simply to "make the workflow faster". Every optimization must first identify which of these problems it is trying to solve.

---

## Core principle

Optimize the **critical path**, not the YAML.

Order of attack:

1. Infrastructure and toolchain.
2. Jobs that block other jobs or the merge.
3. Repeated setup.
4. Test execution.
5. Additional parallelism.

Do not start by adding shards, caches, or larger runners without first showing that the bottleneck is there.

---

## 1. Before modifying any workflow

Build a model of the current workflow. Identify:

- jobs;
- `needs` dependencies;
- matrices;
- shards;
- required checks;
- checks used by the merge queue;
- post-merge jobs;
- informational jobs;
- execution time per job;
- setup time per job;
- effective test/build time;
- checkout time;
- dependency install time;
- cache restore/save;
- artifact uploads;
- number of runners used.

Classify each job as:

```text
required
blocking
parallel
post-merge
informational
```

Distinguish especially between a **slow job** and a **job on the critical path**.

A 20-second job that blocks 20 shards can matter more than a 5-minute job running in parallel at the end.

---

## 2. Mandatory metrics

Before proposing changes, try to obtain at least:

```text
PR wait p50
PR wait p90
PR wait max

runner-minutes per PR
runner-minutes per test

checkout time
dependency install time
cache restore time
cache save time

setup time per shard
test execution time per shard

slowest shard duration

cache hit rate
cache miss rate

flake rate

runner startup overhead
```

As the suite grows, also report:

```text
machine-time / test
```

Do not use total workflow duration as the only indicator. A workflow can keep taking 5 minutes while the number of tests grows significantly; that is a real efficiency improvement.

---

## 3. Analyze the critical path

Build a DAG, mentally or explicitly:

```text
job
 ↓
job
 ↓
fan-out
 ↓
required check
```

Look especially for jobs that:

- block fan-out;
- block shards;
- block the merge queue;
- serialize work that could run in parallel;
- perform unnecessary I/O before releasing other jobs.

Prioritize changes to these jobs.

### Never keep non-blocking work on the critical path

Examples:

- cache save;
- artifact upload;
- reporting;
- telemetry;
- coverage upload;
- notifications;
- statistics generation;
- cleanup that can run later.

If it doesn't affect the merge decision, try to move it out of the required path.

---

## 4. Treat checkout as infrastructure

Do not assume that

```yaml
- uses: actions/checkout@...
```

is a negligible cost. For each job, ask:

```text
Does it really need the repository?
Does it need all files?
Does it need blobs?
Does it need history?
Does it need tags?
Does it only need a diff?
```

Apply the minimal checkout compatible with the task.

- Consider `fetch-depth: 1` when history is not needed.
- Consider `filter: blob:none` when compatible.
- Consider sparse checkout when the job only works on a subset of the monorepo.
- For change detection, evaluate whether the information can be obtained through GitHub APIs without a full checkout.

### Network

Operations such as:

```text
git fetch
package registry
apt
docker pull
artifact download
```

must have:

- a timeout;
- retry;
- backoff where appropriate.

Do not allow indefinite stalls.

---

## 5. Do not assume caching is an optimization

Every cache must justify its existence. For each cache, compute conceptually:

```text
benefit = rebuild_cost − restore_cost
```

and also consider:

```text
hit_rate
invalidation_frequency
variability
save_cost
```

If

```text
restore_time >= rebuild_time
```

remove the cache.

Pay special attention to caches whose key depends on frequently changing files, such as

```text
package-lock.json
pnpm-lock.yaml
yarn.lock
```

in active monorepos.

Prefer caching relatively stable components:

- toolchains;
- images;
- compilers;
- layers;
- snapshots;
- expensive, deterministic generated data.

Avoid adding `actions/cache` automatically.

Two platform facts change the arithmetic (`platform.md`): since June 2026 a run from an untrusted trigger, such as a `pull_request` from a fork, can restore the default branch's cache but cannot save, so its hit rate is whatever `push` to the default branch keeps warm, and a key that hashes the PR's lockfile misses whenever the PR touches it; use `restore-keys` with a stable prefix and expect saves only from trusted events. And the 10 GB per-repository limit is now a default an admin can raise against billed storage ($0.07 per GiB-month), so raising it is a cost decision that needs the hit rate the eviction is costing.

---

## 6. Reduce setup before increasing parallelism

Model approximately:

```text
total_runner_cost ≈ number_of_shards × setup_time + test_execution_cost
```

and perceived time:

```text
PR_wait ≈ critical_setup + duration_of_slowest_shard
```

If setup is high, adding shards can:

- reduce wall-clock time only slightly;
- increase runner-minutes a lot.

Therefore:

```text
first reduce setup
then add shards
```

Never propose more parallelism without estimating:

```text
Δ wait
Δ runner-minutes
```

---

## 7. Remove repeated setup

Look for operations repeated in every shard:

```text
apt install
toolchain download
database client installation
full dependency install
database migration
code generation
schema bootstrap
repository checkout
```

Determine which can move to:

- the runner image;
- a container image;
- a custom image;
- a reusable workflow;
- a composite action;
- a previously generated snapshot.

**Rule:** a system dependency installed in every shard is usually a candidate for the image.

---

## 8. Install only what is needed

In monorepos, avoid installing the whole workspace by default. Determine the dependency subgraph each job needs.

Conceptual examples:

```text
API + dependencies
frontend + dependencies
affected package + dependencies
```

Evaluate mechanisms such as:

```text
pnpm --filter
npm workspaces
turbo filters
nx affected
bazel targets
```

depending on the repository. The goal is to minimize, per job:

```text
bytes transferred
packages installed
scripts executed
filesystem operations
```

---

## 9. Consolidate small jobs

A job is not free. Each job may involve:

```text
runner startup
checkout
cache restore
dependency install
environment setup
```

If there are several independent, short checks, evaluate consolidating them. Example:

```text
lint
format
generated-code-check
yaml-check
license-check
```

can be cheaper as one or a few jobs than as five separate runners.

Do not consolidate work that:

- has very different resource profiles;
- needs real isolation;
- would create an artificial dependency on the critical path.

The optimization sought is **fewer setups**, not simply **fewer jobs**.

Since June 2026 the consolidated job keeps its parallelism: a `parallel:` group runs the five checks at once on the same runner, with one checkout and one setup, and the implicit wait fails the job if any of them failed (`platform.md`). Each job removed also removes a startup, a checkout, a queue wait between `needs`, and one rounded-up partial minute from the bill. Parallel steps share the runner's cores, so the group should contain checks that are short or I/O-bound; two CPU-bound builds on a 2-core runner gain little from overlapping.

---

## 10. Profile tests by real cost

Do not assume shards are balanced. Get duration per:

```text
test
test file
package
suite
```

Look for outliers. A scheme such as

```text
100 files / 8 shards
```

does not imply a 1/8 cost split if a few files dominate the runtime.

Prioritize:

- splitting extremely large files;
- distributing by historical duration when the tool allows it;
- identifying expensive fixtures;
- reducing initialization cost.

Always watch the **slowest shard**, because it usually defines the total fan-out time.

---

## 11. Process reuse and test isolation

Reusing workers, processes, modules, or state can significantly reduce test cost. But it must never be enabled globally without analyzing correctness.

Use an opt-in model. Conceptual example:

```text
safe_for_shared_worker = true
```

Requirements:

- explicit teardown;
- no persistent global state;
- no incompatible fake timers;
- no implicit order dependency;
- no shared mutations without cleanup.

If coding agents generate tests, these constraints must also exist in:

- AGENTS.md;
- skills;
- templates;
- linters;
- test helpers.

Do not rely on human knowledge alone.

---

## 12. Evaluate the toolchain before micro-optimizing YAML

If a job spends most of its time in a

```text
compiler
typechecker
linter
bundler
test runner
code generator
```

first ask: **is there a significantly faster implementation?**

A toolchain change can deliver bigger improvements than:

- cache tuning;
- YAML restructuring;
- runner sizing.

First analyze where CPU is consumed.

---

## 13. Cancel stale work, and stop at the first failure

In PR workflows, evaluate

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
```

when semantically safe.

If a new commit makes the previous run obsolete, continuing to consume runners normally adds no value. This is especially important when coding agents push commits frequently.

`concurrency.queue: max` (May 2026) is the opposite tool: it queues up to 100 runs in order for deployments against a shared resource, and it is rejected together with `cancel-in-progress: true`. It has no place in a PR workflow.

A run that has already failed is stale work too. The minutes it keeps consuming after its first red job are measured by `gha_metrics.py` (fail-fast table) and recovered in layers: step order inside jobs, timeouts sized to p90, matrix `fail-fast`, a cheap gate before the fan-out, a cancel step when siblings must stop together, a summary job that fails when a dependency failed, and change-based skipping that keeps required checks reporting. The layers, their trade-offs, and what fail-fast must never do are in `fail-fast.md`.

---

## 14. Merge queue

Treat the merge queue as an independent consumer. Do not assume an optimization of the PR workflow automatically improves the merge queue.

Measure separately:

```text
PR critical path
merge queue critical path
```

Look for work duplicated between both.

Do not move critical computation out of the merge queue just to improve metrics.

---

## 15. Runner selection

Do not automatically recommend:

```text
larger runner
self-hosted
third-party runner
arm64
```

First determine whether the bottleneck is:

```text
CPU
disk IO
network
runner startup
dependency install
cache
test execution
```

A faster machine can hide a structurally inefficient workflow. Consider infrastructure changes only after identifying the limiting resource.

Prices moved in January 2026 and the catalogue grew (`platform.md`): each job bills whole minutes rounded up; Linux arm64 costs 17% less than x64 at 2 cores and 36% less at 8; a 1-vCPU `ubuntu-slim` runner at a third of the 2-core price, with a 15-minute limit and a container instead of a VM, fits jobs that decide rather than compute (change detection, the aggregate gate, labelers). Standard runners are free in public repositories, where only latency counts. A runner change is still the last lever: it does not remove a single repeated step.

---

## 16. Optimization strategy

Apply small iterations. Each change should address one concrete hypothesis. Example:

```text
Hypothesis:
Full checkout adds ~25 s to change detection.

Change:
fetch-depth + blobless checkout.

Expected:
p50 −15 s
p90 −20 s
runner-minutes roughly neutral.
```

Avoid PRs that simultaneously mix:

```text
runner migration
cache redesign
job consolidation
test sharding
toolchain migration
```

because they make it impossible to attribute improvements.

---

## 17. Validation

For each optimization, compare BEFORE and AFTER, preferably over multiple equivalent runs. Minimum:

```text
p50
p90
max
runner-minutes
flake rate
```

Do not declare success based on a single run. Workflows are highly variable due to:

- network;
- cache;
- runner startup;
- registry;
- GitHub infrastructure.

---

## 18. Mandatory proposal format

Every optimization proposal must follow this structure:

**Observed problem** — concrete description.

**Evidence** — metrics or workflow parts supporting the hypothesis.

**Critical path** — explain whether this component blocks the PR, the merge queue, or other jobs.

**Proposed change** — minimal change.

**Expected impact**

```text
PR wait:
runner-minutes:
reliability:
complexity:
```

**Risk** — what can break.

**Validation** — what to measure before/after.

---

## 19. Opportunity priority

Order opportunities roughly as follows:

```text
P0  Reliability / flakes / hangs on the critical path
P1  Stop the run at the first failure
P2  Remove work from the critical path
P3  Reduce checkout and setup
P4  Remove repeated work; run only what the change can affect
P5  Consolidate short jobs (parallel steps inside one job)
P6  Optimize toolchain
P7  Balance tests
P8  Add shards
P9  Change runner infrastructure
```

This order is not absolute, but deviating from it requires explicit justification.

---

## 20. Anti-patterns

Treat as automatically suspicious:

```text
fetch-depth: 0 in every job
actions/cache added without benchmarks
node_modules cache with a highly mutable lockfile
apt install repeated in every shard
installing the whole monorepo for a single package
full migrations per shard
many jobs of <30–60 seconds
artifact uploads in required checks
cache writes before releasing the merge
more shards with setup > test time
a single test file dominating a shard
missing timeouts on git/registry/network
old runs still executing after new commits
fail-fast: false on a required matrix
continue-on-error on a required step
a summary job with if: always() that ignores needs.*.result
timeout-minutes missing, or left at the 360 default
expensive steps ahead of cheap, frequently failing ones
paths filters on a required workflow (its checks stay pending)
a service started with & or -d followed by a sleep loop
sequential downloads and setups in one job that could overlap
```

This does not mean they are all wrong. It means they must be justified.

---

## 21. Optimization for repositories modified by coding agents

Assume that **the number of tests will grow continuously**, and that new tests and workflows may be created automatically.

Therefore, do not optimize only the current state. Design mechanisms that prevent regression. Examples:

```text
test file size limits
lint for unsafe patterns
test templates
skills for coding agents
workflow conventions
guards on new jobs
historical observability
```

A coding agent that generates tests must know the same performance constraints as the agent optimizing CI.

---

## 22. Invariants

Never sacrifice for performance:

```text
correctness
necessary test coverage
determinism
security
reproducibility
```

An optimization that introduces flakes is not an optimization. Neither is one that removes a necessary check.

---

## 23. Final decision rule

Before modifying a workflow, answer:

```text
1. What does the user currently wait for?
2. What is the critical path?
3. Where is runner time consumed?
4. How much is setup and how much is real execution?
5. What work is repeated?
6. What work can leave the critical path?
7. What work can be removed?
8. What work can be precomputed?
9. Only then: do we need more parallelism?
10. How will we prove the change improved something?
```

If you cannot answer these questions, you do not yet have enough information to rewrite the workflow.

---

## Executive summary

Use this model:

```text
MEASURE
  ↓
FIND CRITICAL PATH
  ↓
REMOVE NON-BLOCKING WORK
  ↓
REDUCE CHECKOUT
  ↓
REDUCE SETUP
  ↓
REMOVE DUPLICATED WORK
  ↓
CONSOLIDATE CHEAP JOBS
  ↓
OPTIMIZE TOOLCHAIN
  ↓
PROFILE TEST DISTRIBUTION
  ↓
INCREASE PARALLELISM
  ↓
MEASURE AGAIN
```

The goal is not to produce a more sophisticated workflow. The goal is to maximize

```text
feedback / runner-minute
```

while maintaining

```text
correctness
reliability
maintainability
```

Every new layer of complexity must quantitatively justify its existence.
