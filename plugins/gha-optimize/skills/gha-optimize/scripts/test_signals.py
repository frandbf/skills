#!/usr/bin/env python3
"""test_signals.py — What the tests themselves cost across CI lanes, from collect_test_logs.sh.

Usage:
    python3 scripts/test_signals.py <dir> [--top N] [--json]

Reads, per run directory: JUnit XML, `go test -json`, and `--- PASS|FAIL|SKIP` lines of plain
`go test -v` logs. A lane is the job or artifact without its matrix or shard suffix.

Prints: tests and summed test time per lane; tests that run in more than one lane within one run;
how concentrated the time is; tests that failed, and whether they also passed on the same commit.

These are a reading order for the test-audit skill, not verdicts: a test that is slow or has never
failed is not thereby worthless. Test time is summed across parallel tests, so it is not wall time.
Plain logs carry no package, so tests that share a name in different packages count as one there,
and a log that repeats a test's line (a step that prints the times again) counts it once.
"""
import argparse, json, os, re, sys
from collections import defaultdict
from statistics import median
from xml.etree import ElementTree

GO_LINE = re.compile(r"^(?:\S+Z )?--- (PASS|FAIL|SKIP): (\S+) \((\d+(?:\.\d+)?)s\)\s*$")
SHARD = re.compile(r"(\s*\(.*\)|[:_ -]\d+_\d+)$")
STATUS = {"PASS": "pass", "FAIL": "fail", "SKIP": "skip"}


def lane_of(name):
    return SHARD.sub("", name).strip() or name


def parse_go_log(path):
    """Top-level tests only: a subtest is indented, and its time is inside its parent's."""
    seen = set()
    with open(path, errors="replace") as f:
        for line in f:
            m = GO_LINE.match(line.rstrip("\n"))
            if m and m.groups() not in seen:
                seen.add(m.groups())
                yield "", m[2], STATUS[m[1]], float(m[3])


def parse_go_json(path):
    with open(path, errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("Test") and "/" not in e["Test"] and e.get("Action") in ("pass", "fail", "skip"):
                yield e.get("Package", ""), e["Test"], e["Action"], float(e.get("Elapsed") or 0)


def parse_junit(path):
    try:
        root = ElementTree.parse(path).getroot()
    except ElementTree.ParseError:
        return
    for c in root.iter("testcase"):
        status = "pass"
        if c.find("failure") is not None or c.find("error") is not None:
            status = "fail"
        elif c.find("skipped") is not None:
            status = "skip"
        yield c.get("classname", ""), c.get("name", ""), status, float(c.get("time") or 0)


def parser_for(path):
    if path.endswith(".xml"):
        return parse_junit
    if path.endswith(".json") or path.endswith(".jsonl"):
        return parse_go_json
    if path.endswith(".log"):
        return parse_go_log
    return None


def load(root):
    """One row per test execution: run, sha, lane, package, test, status, seconds."""
    rows = []
    for run in sorted(os.listdir(root)):
        rundir = os.path.join(root, run)
        if not os.path.isdir(rundir):
            continue
        sha = ""
        meta = os.path.join(rundir, "meta.json")
        if os.path.exists(meta):
            with open(meta) as f:
                sha = json.load(f).get("headSha", "")
        for base, _, files in os.walk(rundir):
            rel = os.path.relpath(base, rundir)
            for fname in files:
                if fname == "meta.json":
                    continue
                parse = parser_for(fname)
                if not parse:
                    continue
                top = rel.split(os.sep)[0] if rel != "." else os.path.splitext(fname)[0]
                lane = lane_of(top)
                rows += [(run, sha, lane, pkg, test, st, sec) for pkg, test, st, sec in parse(os.path.join(base, fname))]
    return rows


def analyze(rows, top=20):
    runs = {r[0] for r in rows}
    lanes = defaultdict(lambda: {"tests": set(), "seconds": 0.0})
    per_run_lanes = defaultdict(lambda: defaultdict(float))  # (run, test) -> lane -> seconds
    per_test = defaultdict(lambda: {"seconds": [], "fail": 0, "pass": 0, "lanes": set()})
    outcomes = defaultdict(set)  # (sha, test) -> statuses
    for run, sha, lane, pkg, test, status, sec in rows:
        key = f"{pkg}::{test}" if pkg else test
        if status == "skip":
            continue
        lanes[lane]["tests"].add(key)
        lanes[lane]["seconds"] += sec
        per_run_lanes[(run, key)][lane] += sec
        t = per_test[key]
        t["seconds"].append(sec)
        t[status] += 1
        t["lanes"].add(lane)
        if sha:
            outcomes[(sha, key)].add(status)

    n = max(len(runs), 1)
    dup = defaultdict(lambda: {"tests": set(), "seconds": 0.0})
    for (_, key), by_lane in per_run_lanes.items():
        if len(by_lane) > 1:
            pair = " + ".join(sorted(by_lane))
            dup[pair]["tests"].add(key)
            # Dropping one copy saves at least the cheapest of them.
            dup[pair]["seconds"] += min(by_lane.values())

    total = sum(l["seconds"] for l in lanes.values()) / n
    by_cost = sorted(per_test.items(), key=lambda kv: -sum(kv[1]["seconds"]))
    running, tests_to_half = 0.0, 0
    for _, t in by_cost:
        if total == 0 or running >= total * n / 2:
            break
        running += sum(t["seconds"])
        tests_to_half += 1

    flaky_shas = defaultdict(int)
    for (sha, key), st in outcomes.items():
        if {"pass", "fail"} <= st:
            flaky_shas[key] += 1

    return {
        "runs": len(runs),
        "lanes": {k: {"tests": len(v["tests"]), "seconds_per_run": round(v["seconds"] / n, 1)} for k, v in sorted(lanes.items())},
        "distinct_tests": len(per_test),
        "seconds_per_run": round(total, 1),
        "tests_for_half_of_the_time": tests_to_half,
        "in_more_than_one_lane": [
            {"lanes": k, "tests": len(v["tests"]), "seconds_of_the_cheaper_copy_per_run": round(v["seconds"] / n, 1)}
            for k, v in sorted(dup.items(), key=lambda kv: -kv[1]["seconds"])
        ],
        "slowest": [
            {"test": k, "median_seconds": round(median(t["seconds"]), 2), "executions": len(t["seconds"]), "failed": t["fail"], "lanes": sorted(t["lanes"])}
            for k, t in by_cost[:top]
        ],
        "failed": [
            {"test": k, "failed": t["fail"], "passed": t["pass"], "commits_with_both": flaky_shas.get(k, 0), "lanes": sorted(t["lanes"])}
            for k, t in sorted(per_test.items(), key=lambda kv: -kv[1]["fail"])
            if t["fail"]
        ][:top],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rows = load(args.dir)
    if not rows:
        sys.exit(f"test_signals: no per-test data under {args.dir}: the lanes need JUnit XML, go test -json, or go test -v in their logs")
    r = analyze(rows, args.top)
    if args.json:
        json.dump(r, sys.stdout, indent=2)
        print()
        return
    print(f"# Test signals — {r['runs']} runs, {r['distinct_tests']} distinct tests, {r['seconds_per_run']} s of test time per run\n")
    print(f"Half of that time is {r['tests_for_half_of_the_time']} tests.\n")
    print("## Lanes\n\n| lane | tests | test s/run |\n|---|---:|---:|")
    for k, v in r["lanes"].items():
        print(f"| {k} | {v['tests']} | {v['seconds_per_run']} |")
    print("\n## Same test in more than one lane of one run\n")
    if r["in_more_than_one_lane"]:
        print("| lanes | tests | s/run of the cheaper copy |\n|---|---:|---:|")
        for d in r["in_more_than_one_lane"]:
            print(f"| {d['lanes']} | {d['tests']} | {d['seconds_of_the_cheaper_copy_per_run']} |")
    else:
        print("None.")
    print("\n## Most test time, over all executions\n\n| test | median s | executions | failed | lanes |\n|---|---:|---:|---:|---|")
    for s in r["slowest"]:
        print(f"| {s['test']} | {s['median_seconds']} | {s['executions']} | {s['failed']} | {', '.join(s['lanes'])} |")
    print("\n## Failed\n")
    if r["failed"]:
        print("| test | failed | passed | commits with both | lanes |\n|---|---:|---:|---:|---|")
        for s in r["failed"]:
            print(f"| {s['test']} | {s['failed']} | {s['passed']} | {s['commits_with_both']} | {', '.join(s['lanes'])} |")
    else:
        print("None in this population. That says nothing about any test's worth: read test-audit before deleting.")


if __name__ == "__main__":
    main()
