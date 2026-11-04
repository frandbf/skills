#!/usr/bin/env python3
"""ci_timeline.py — One workflow run as a timeline Perfetto opens: a row per job, its steps inside.

Usage:
    python3 scripts/ci_timeline.py <run-url-or-id> [-R owner/repo] [-o trace.json]
    python3 scripts/ci_timeline.py --jobs <collect_runs-dir>/jobs/<run-id>.json [-o trace.json]

Open the output at https://ui.perfetto.dev (Open trace file). The trace names jobs and steps, so
treat it as you treat the run's page.

Each job's row shows the wait for a runner as a `queued` slice, then the job with its steps nested.
The label has its duration and billed minutes, and a cross on a job that did not succeed. Steps that
overlap (parallel steps) get a row of their own, because slices on one row must nest.
"""
import argparse, json, math, re, subprocess, sys
from datetime import datetime

RUN_URL = re.compile(r"github\.com/([^/]+/[^/]+)/actions/runs/(\d+)(?:/attempts/(\d+))?")
PID = 1
OK = {"success", "skipped", "neutral"}


def ts(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() if value else None


def duration(seconds):
    m, s = divmod(int(round(seconds)), 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


def fetch(run, repo):
    m = RUN_URL.search(run)
    attempt = None
    if m:
        repo, run, attempt = m[1], m[2], m[3]
    if not repo:
        repo = subprocess.check_output(["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], text=True).strip()
    base = f"repos/{repo}/actions/runs/{run}"
    info = json.loads(subprocess.check_output(["gh", "api", base], text=True))
    prefix = f"{base}/attempts/{attempt}" if attempt else base
    # One JSON document per page, and --slurp is newer than the gh some machines have.
    out = subprocess.check_output(["gh", "api", "--paginate", f"{prefix}/jobs?per_page=100"], text=True)
    dec, pos, jobs = json.JSONDecoder(), 0, []
    while pos < len(out):
        if out[pos].isspace():
            pos += 1
            continue
        page, pos = dec.raw_decode(out, pos)
        jobs += page["jobs"]
    return info, jobs


def slice_event(name, tid, start, end, origin, args=None):
    return {"ph": "X", "pid": PID, "tid": tid, "name": name, "ts": int((start - origin) * 1e6), "dur": int(max(end - start, 0) * 1e6), "args": args or {}}


def thread_meta(tid, name, order):
    return [
        {"ph": "M", "pid": PID, "tid": tid, "name": "thread_name", "args": {"name": name}},
        {"ph": "M", "pid": PID, "tid": tid, "name": "thread_sort_index", "args": {"sort_index": order}},
    ]


def step_rows(steps, job_start, job_end):
    """Each step that ran, clamped to its job, on the first row where it overlaps nothing."""
    rows, ends = [], []
    ran = [(s["name"], ts(s.get("started_at")), ts(s.get("completed_at")), s.get("conclusion")) for s in steps]
    for name, start, end, conclusion in sorted((r for r in ran if r[1] and r[2] and r[2] > r[1]), key=lambda r: r[1]):
        start, end = max(start, job_start), min(end, job_end)
        if end <= start:
            continue
        for i, last in enumerate(ends):
            if start >= last:
                rows[i].append((name, start, end, conclusion))
                ends[i] = end
                break
        else:
            rows.append([(name, start, end, conclusion)])
            ends.append(end)
    return rows


def build(info, jobs):
    """(Chrome trace object, summary text)."""
    started = [j for j in jobs if ts(j.get("started_at")) and ts(j.get("completed_at"))]
    if not started:
        sys.exit("ci_timeline: no job of this run has both a start and an end")
    created = [ts(info.get("created_at")), ts(info.get("run_started_at"))] + [ts(j.get("created_at")) for j in started] + [ts(j["started_at"]) for j in started]
    origin = min(c for c in created if c)
    end = max(ts(j["completed_at"]) for j in started)
    billed = sum(math.ceil(max(ts(j["completed_at"]) - ts(j["started_at"]), 1) / 60) for j in started)
    title = f"{info.get('name') or 'run'} {info.get('id', '')}".strip()

    events = [{"ph": "M", "pid": PID, "name": "process_name", "args": {"name": f"{title} · {duration(end - origin)} · {billed} billed min"}}]
    events += thread_meta(1, "run", 0)
    events.append(slice_event(title, 1, origin, end, origin, {"conclusion": info.get("conclusion"), "url": info.get("html_url")}))

    tid = 2
    for order, job in enumerate(sorted(started, key=lambda j: (ts(j["started_at"]), j["name"])), start=1):
        s, e = ts(job["started_at"]), ts(job["completed_at"])
        queued = ts(job.get("created_at"))
        minutes = math.ceil(max(e - s, 1) / 60)
        mark = "" if job.get("conclusion") in OK else " ✗"
        label = f"{job['name']}{mark} · {duration(e - s)} · {minutes} billed"
        job_tid = tid
        tid += 1
        events += thread_meta(job_tid, label, order * 100)
        if queued and queued < s:
            events.append(slice_event("queued", job_tid, queued, s, origin, {"seconds": s - queued}))
        events.append(slice_event(label, job_tid, s, e, origin, {"conclusion": job.get("conclusion"), "runner": job.get("runner_name"), "labels": job.get("labels")}))
        for i, row in enumerate(step_rows(job.get("steps") or [], s, e)):
            row_tid = job_tid
            if i:
                row_tid = tid
                tid += 1
                events += thread_meta(row_tid, f"{job['name']} (overlapping steps {i + 1})", order * 100 + i)
            for name, a, b, conclusion in row:
                step_mark = "" if conclusion in OK else " ✗"
                events.append(slice_event(f"{name}{step_mark} · {duration(b - a)}", row_tid, a, b, origin, {"conclusion": conclusion}))
    last = max(started, key=lambda j: ts(j["completed_at"]))["name"]
    return {"traceEvents": events, "displayTimeUnit": "ms"}, f"{title}: {duration(end - origin)} wall, {billed} billed minutes, {len(started)} jobs; last to finish: {last}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", nargs="?")
    ap.add_argument("-R", dest="repo")
    ap.add_argument("--jobs", help="a jobs/<run-id>.json from collect_runs.sh, instead of asking gh")
    ap.add_argument("-o", dest="out", default="trace.json")
    args = ap.parse_args()
    if args.jobs:
        with open(args.jobs) as f:
            info, jobs = {"id": args.jobs.rsplit("/", 1)[-1].removesuffix(".json")}, json.load(f)
    elif args.run:
        info, jobs = fetch(args.run, args.repo)
    else:
        ap.error("give a run URL or id, or --jobs")
    trace, summary = build(info, jobs)
    with open(args.out, "w") as f:
        json.dump(trace, f)
    print(summary)
    print(f"wrote {args.out}: open it at https://ui.perfetto.dev")


if __name__ == "__main__":
    main()
