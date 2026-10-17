#!/usr/bin/env python3
"""gha_metrics.py — Computes a repository's CI baseline from the JSON produced by collect_runs.sh.

Usage:
    python3 scripts/gha_metrics.py <outdir> [--json] [--split-at ISO_DATETIME] [--event EV] [--workflow NAME]

Prints (markdown):
  1. Runs per workflow × event: n, queue p50, duration p50/p90/max, runner-minutes p50/mean,
     cancelled/failed counts, superseded runs (same branch, previous run still alive when the new one was created).
  2. Jobs (grouped without matrix suffix): n, p50/p90/max, total runner-minutes, slowest-shard p50/p90.
  3. Steps by category (runner setup, checkout, cache restore, install, build, test, upload/cache save, post):
     p50/p90 per job group, and % of job time.
  4. Failures: which jobs fail and how often (flake indicator: same job fails and passes on the same SHA).
  5. Fail-fast: for runs with a failed job, time to the first failure, runner-minutes the run kept consuming
     after it, jobs still running at that moment, and which job fails first (references/fail-fast.md).

--split-at splits the population into BEFORE/AFTER (by run createdAt) to validate a change.
Do not commit the output to the repository.
"""
import argparse, glob, json, os, re, sys
from collections import defaultdict
from datetime import datetime, timezone

# ---------- helpers ----------

def ts(s):
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

def secs(a, b):
    a, b = ts(a), ts(b)
    return (b - a).total_seconds() if a and b and b >= a else None

def pct(vals, p):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    k = max(0, min(len(vals) - 1, int(round(p / 100 * len(vals) + 0.5)) - 1))
    return vals[k]

def fmt(v):
    if v is None:
        return "-"
    if v >= 3600:
        return f"{v/3600:.1f}h"
    if v >= 60:
        return f"{int(v//60)}m{int(v%60):02d}s"
    return f"{v:.0f}s"

def stat_row(vals):
    return f"{fmt(pct(vals,50))} | {fmt(pct(vals,90))} | {fmt(max(vals) if vals else None)}"

MATRIX_RE = re.compile(r"\s*\(.*\)\s*$")
def job_group(name):
    """'test (3, ubuntu-latest)' -> 'test'; 'build / lint' stays as-is."""
    return MATRIX_RE.sub("", name).strip() or name

STEP_CATS = [
    ("runner_setup", re.compile(r"^set up job$|^initialize containers|^pull .*image|^set up runner", re.I)),
    ("checkout",     re.compile(r"checkout|^run actions/checkout", re.I)),
    ("cache_restore",re.compile(r"restore|^cache\b|^run actions/cache(?!.*save)", re.I)),
    ("install",      re.compile(r"install|npm ci|pnpm|yarn|pip |poetry|bundle|composer|cargo fetch|go mod|apt|brew|setup-node|setup-python|setup-go|setup-java|setup-dotnet|toolchain|nvm", re.I)),
    ("build",        re.compile(r"build|compile|generate|codegen|bundle|tsc|typecheck|prisma|migrat", re.I)),
    ("test",         re.compile(r"test|spec|jest|vitest|pytest|cypress|playwright|e2e|lint|eslint|ruff|check", re.I)),
    ("upload_save",  re.compile(r"upload|save cache|artifact|coverage|codecov|report|publish|push", re.I)),
    ("post",         re.compile(r"^post |^complete job$|^stop containers", re.I)),
]
def step_cat(name):
    for cat, rx in STEP_CATS:
        if rx.search(name or ""):
            return cat
    return "other"

# ---------- load ----------

def load(outdir):
    runs = json.load(open(os.path.join(outdir, "runs.json")))
    jobs = {}
    for f in glob.glob(os.path.join(outdir, "jobs", "*.json")):
        rid = int(os.path.basename(f)[:-5])
        try:
            jobs[rid] = json.load(open(f))
        except Exception:
            pass
    return runs, jobs

# ---------- analysis ----------

def analyze(runs, jobs, label=""):
    out = {"label": label, "workflows": {}, "job_groups": {}, "steps": {}, "failures": {}, "failfast": {}}
    completed = [r for r in runs if r.get("status") == "completed"]

    # superseded: same workflow+event+branch, new run created before the previous one finished
    by_key = defaultdict(list)
    for r in completed:
        by_key[(r["workflowName"], r["event"], r.get("headBranch"))].append(r)
    superseded = set()
    for lst in by_key.values():
        lst.sort(key=lambda r: r["createdAt"])
        for a, b in zip(lst, lst[1:]):
            if ts(b["createdAt"]) < ts(a["updatedAt"]) and a["headSha"] != b["headSha"]:
                superseded.add(a["databaseId"])

    # runs by workflow x event
    grp = defaultdict(list)
    for r in completed:
        grp[(r["workflowName"], r["event"])].append(r)
    for (wf, ev), lst in sorted(grp.items()):
        dur = [secs(r["startedAt"], r["updatedAt"]) for r in lst]
        queue = [secs(r["createdAt"], r["startedAt"]) for r in lst]
        rm = []
        for r in lst:
            js = jobs.get(r["databaseId"])
            if js:
                tot = sum((secs(j.get("started_at"), j.get("completed_at")) or 0) for j in js)
                rm.append(tot / 60)
        concl = defaultdict(int)
        for r in lst:
            concl[r.get("conclusion") or "?"] += 1
        out["workflows"][f"{wf} [{ev}]"] = {
            "n": len(lst), "queue_p50": pct(queue, 50),
            "dur_p50": pct(dur, 50), "dur_p90": pct(dur, 90), "dur_max": max(d for d in dur if d) if any(dur) else None,
            "runner_min_p50": pct(rm, 50), "runner_min_mean": (sum(rm)/len(rm)) if rm else None,
            "cancelled": concl.get("cancelled", 0), "failed": concl.get("failure", 0),
            "superseded": sum(1 for r in lst if r["databaseId"] in superseded),
        }

    # fail-fast: what a failed run kept doing after its first failed job
    for (wf, ev), lst in sorted(grp.items()):
        ff = failfast(lst, jobs)
        if ff:
            out["failfast"][f"{wf} [{ev}]"] = ff

    # jobs & steps
    jg = defaultdict(list)                   # group -> durations
    jg_rm = defaultdict(float)
    slowest = defaultdict(list)              # group -> per-run max shard duration
    steps = defaultdict(lambda: defaultdict(list))  # group -> cat -> durations
    fail = defaultdict(lambda: {"fail": 0, "ok": 0, "shas_flaky": set()})
    sha_results = defaultdict(lambda: defaultdict(set))  # group -> sha -> conclusions
    run_sha = {r["databaseId"]: r.get("headSha") for r in runs}
    for rid, js in jobs.items():
        per_run_max = defaultdict(float)
        for j in js:
            d = secs(j.get("started_at"), j.get("completed_at"))
            g = job_group(j.get("name", "?"))
            if d is not None:
                jg[g].append(d); jg_rm[g] += d / 60
                per_run_max[g] = max(per_run_max[g], d)
                cats = defaultdict(float)
                for s in j.get("steps") or []:
                    sd = secs(s.get("started_at"), s.get("completed_at"))
                    if sd:
                        cats[step_cat(s.get("name"))] += sd
                for c, v in cats.items():
                    steps[g][c].append(v)
            c = j.get("conclusion")
            if c == "failure":
                fail[g]["fail"] += 1
            elif c == "success":
                fail[g]["ok"] += 1
            if c in ("failure", "success"):
                sha_results[g][run_sha.get(rid)].add(c)
        for g, m in per_run_max.items():
            slowest[g].append(m)
    for g in jg:
        out["job_groups"][g] = {
            "n": len(jg[g]), "p50": pct(jg[g], 50), "p90": pct(jg[g], 90), "max": max(jg[g]),
            "runner_min_total": jg_rm[g], "slowest_p50": pct(slowest[g], 50), "slowest_p90": pct(slowest[g], 90),
        }
        out["steps"][g] = {c: {"p50": pct(v, 50), "p90": pct(v, 90),
                               "share": (sum(v)/len(v)) / (sum(jg[g])/len(jg[g])) if jg[g] else None}
                           for c, v in steps[g].items()}
    for g, f in fail.items():
        flaky = sum(1 for sha, cs in sha_results[g].items() if {"failure", "success"} <= cs)
        out["failures"][g] = {"fail": f["fail"], "ok": f["ok"], "flaky_shas": flaky}
    return out

def failfast(lst, jobs):
    """Runs that contain a failed job (conclusion failure, or cancelled with a failed job inside):
    time from run start to the first job failure, runner-minutes consumed after that moment,
    jobs still running at that moment, and which job group fails first."""
    ttff, waste, alive, first = [], [], [], defaultdict(int)
    for r in lst:
        js = jobs.get(r["databaseId"])
        if not js:
            continue
        failed = [j for j in js if j.get("conclusion") == "failure" and j.get("completed_at")]
        if not failed:
            continue
        t_fail = min(ts(j["completed_at"]) for j in failed)
        start = ts(r.get("startedAt") or r["createdAt"])
        ttff.append((t_fail - start).total_seconds())
        first[job_group(min(failed, key=lambda j: ts(j["completed_at"])).get("name", "?"))] += 1
        after, n_alive = 0.0, 0
        for j in js:
            s0, s1 = j.get("started_at"), j.get("completed_at")
            if not s0 or not s1:
                continue
            a, b = ts(s0), ts(s1)
            if b > t_fail:
                n_alive += 1
                after += (b - max(a, t_fail)).total_seconds()
        waste.append(after / 60); alive.append(n_alive)
    if not ttff:
        return None
    return {"n": len(ttff), "ttff_p50": pct(ttff, 50), "ttff_p90": pct(ttff, 90),
            "waste_min_mean": sum(waste) / len(waste), "waste_min_total": sum(waste),
            "alive_mean": sum(alive) / len(alive),
            "first": ", ".join(f"{g} ×{n}" for g, n in sorted(first.items(), key=lambda kv: -kv[1])[:3])}

# ---------- render ----------

def render(a):
    L = []
    if a["label"]:
        L.append(f"## {a['label']}\n")
    L.append("### Runs per workflow × event\n")
    L.append("| workflow [event] | n | queue p50 | dur p50 | p90 | max | runner-min p50 | mean | cancel | fail | superseded |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for k, w in a["workflows"].items():
        rm50 = f"{w['runner_min_p50']:.1f}" if w["runner_min_p50"] is not None else "-"
        rmm = f"{w['runner_min_mean']:.1f}" if w["runner_min_mean"] is not None else "-"
        L.append(f"| {k} | {w['n']} | {fmt(w['queue_p50'])} | {fmt(w['dur_p50'])} | {fmt(w['dur_p90'])} | {fmt(w['dur_max'])} "
                 f"| {rm50} | {rmm} | {w['cancelled']} | {w['failed']} | {w['superseded']} |")
    if not a["job_groups"]:
        L.append("\n_(no jobs downloaded: run collect_runs.sh with -j > 0)_")
        return "\n".join(L)
    L.append("\n### Jobs (grouped without matrix parameters)\n")
    L.append("| job | n | p50 | p90 | max | total runner-min | slowest shard p50 | p90 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for g, j in sorted(a["job_groups"].items(), key=lambda kv: -kv[1]["runner_min_total"]):
        L.append(f"| {g} | {j['n']} | {fmt(j['p50'])} | {fmt(j['p90'])} | {fmt(j['max'])} | {j['runner_min_total']:.0f} | {fmt(j['slowest_p50'])} | {fmt(j['slowest_p90'])} |")
    L.append("\n### Breakdown by phase (p50 / p90 / % of job)\n")
    cats = [c for c, _ in STEP_CATS] + ["other"]
    L.append("| job | " + " | ".join(cats) + " |")
    L.append("|---|" + "---|" * len(cats))
    for g, st in sorted(a["steps"].items(), key=lambda kv: -a["job_groups"][kv[0]]["runner_min_total"]):
        cells = []
        for c in cats:
            s = st.get(c)
            cells.append(f"{fmt(s['p50'])} / {fmt(s['p90'])} / {s['share']*100:.0f}%" if s and s["share"] is not None else "-")
        L.append(f"| {g} | " + " | ".join(cells) + " |")
    if a["failures"]:
        L.append("\n### Failures by job\n")
        L.append("| job | fail | ok | fail rate | SHAs with fail+success (flake?) |")
        L.append("|---|---|---|---|---|")
        for g, f in sorted(a["failures"].items(), key=lambda kv: -kv[1]["fail"]):
            tot = f["fail"] + f["ok"]
            L.append(f"| {g} | {f['fail']} | {f['ok']} | {f['fail']/tot*100:.0f}% | {f['flaky_shas']} |" if tot else f"| {g} | 0 | 0 | - | 0 |")
    if a["failfast"]:
        L.append("\n### Fail-fast: what failed runs kept doing after the first failed job\n")
        L.append("| workflow [event] | failed runs | time to first failure p50 | p90 | runner-min after it, mean | total | jobs still running, mean | fails first |")
        L.append("|---|---|---|---|---|---|---|---|")
        for k, f in sorted(a["failfast"].items(), key=lambda kv: -kv[1]["waste_min_total"]):
            L.append(f"| {k} | {f['n']} | {fmt(f['ttff_p50'])} | {fmt(f['ttff_p90'])} | {f['waste_min_mean']:.1f} | {f['waste_min_total']:.0f} | {f['alive_mean']:.1f} | {f['first']} |")
        L.append("\n> `runner-min after it` is what fail-fast (references/fail-fast.md) can recover: minutes other jobs of the same run consumed after the first job had already failed.")
    L.append("\n> Read these tables with the caveats in `references/gh-data-collection.md` §9: don't mix events or runner types, and confirm the step classification against real step names (high `other` = adjust the regexes or review by hand).")
    return "\n".join(L)

# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--split-at", help="ISO datetime: split BEFORE/AFTER to validate a change")
    ap.add_argument("--event")
    ap.add_argument("--workflow")
    args = ap.parse_args()
    runs, jobs = load(args.outdir)
    if args.event:
        runs = [r for r in runs if r.get("event") == args.event]
    if args.workflow:
        runs = [r for r in runs if args.workflow.lower() in (r.get("workflowName") or "").lower()]
    if not runs:
        sys.exit("no runs left after filtering")
    pops = []
    if args.split_at:
        cut = ts(args.split_at if args.split_at.endswith("Z") or "+" in args.split_at else args.split_at + "+00:00")
        pops.append(("BEFORE " + args.split_at, [r for r in runs if ts(r["createdAt"]) < cut]))
        pops.append(("AFTER " + args.split_at, [r for r in runs if ts(r["createdAt"]) >= cut]))
    else:
        pops.append(("", runs))
    results = []
    for label, rs in pops:
        sub = {r["databaseId"]: jobs[r["databaseId"]] for r in rs if r["databaseId"] in jobs}
        results.append(analyze(rs, sub, label))
    if args.json:
        print(json.dumps(results, indent=2, default=str))
    else:
        n_jobs = sum(1 for r in runs if r["databaseId"] in jobs)
        print(f"# GHA baseline — {len(runs)} runs listed, {n_jobs} with jobs/steps\n")
        for r in results:
            print(render(r)); print()

if __name__ == "__main__":
    main()
