#!/usr/bin/env python3
"""ghatrace_serial.py — Across a workflow's last runs, which parts run one after another and what that costs.

Usage:
    python3 scripts/ghatrace_serial.py <collect_ghatrace-dir> [--min 5] [--top 25] [--lane REGEX] [--json]
    python3 scripts/ghatrace_serial.py run1/trace.html run2/trace.html ...

Reads the tree ghatrace embeds in each trace.html (job > steps > composite steps > spans > go test
packages > tests) and, for every node with two or more children of at least --min seconds, measures:

    sum         the children's durations added up
    union       the time at least one child was running
    conc        sum / union: 1.0 is a staircase, N is N children side by side
    ceiling     union - the longest child: what full overlap would save at most, ignoring the
                dependencies between children and the runner's cores (an upper bound, never a promise)
    crit        share of runs in which the node's job was on ghatrace's critical path

A node is reported per path (job / step / span / ...), with the median over the runs it appears in,
ranked by ceiling weighted by crit, so a staircase on the critical path comes before one off it.
The trace says THAT the children ran in sequence; WHY (a `needs`, Taskfile `cmds` instead of
`deps`, `go test -p 1`, tests without `t.Parallel()`, a data dependency) is read in the code:
references/ghatrace.md.

Also printed: wall time per run, the critical chain of jobs and how often it repeats, and each job's
wait for a runner, since a job queued late because no runner was free looks serial too.
"""
import argparse, json, os, re, statistics, sys
from collections import Counter, defaultdict

DATA = "const data = "


def load(path):
    text = open(path, encoding="utf-8").read()
    i = text.find(DATA)
    if i < 0:
        raise ValueError(f"{path}: no ghatrace data (is it a ghatrace trace.html?)")
    data, _ = json.JSONDecoder().raw_decode(text, i + len(DATA))
    return data


def pages(args):
    out = []
    for p in args:
        if os.path.isdir(p):
            for d in sorted(os.listdir(p)):
                f = os.path.join(p, d, "trace.html")
                if os.path.isfile(f):
                    out.append((d, f))
        else:
            out.append((os.path.basename(os.path.dirname(os.path.abspath(p))) or p, p))
    return out


def union(intervals):
    total, end = 0, None
    for s, e in sorted(intervals):
        if end is None or s >= end:
            total += e - s
            end = e
        elif e > end:
            total += e - end
            end = e
    return total


def walk(node, path, lane, critical, minimum, rows):
    kids = [c for c in node.get("c", []) if c.get("k") != "queue"]
    long = [c for c in kids if c["e"] - c["s"] >= minimum]
    if len(long) >= 2:
        durs = [c["e"] - c["s"] for c in long]
        u = union([(c["s"], c["e"]) for c in long])
        rows[path].append({
            "lane": lane, "critical": critical, "kind": node.get("k"), "children": len(long),
            "sum": sum(durs), "union": u, "longest": max(durs), "duration": node["e"] - node["s"],
            "names": [c["n"] for c in sorted(long, key=lambda c: c["s"])],
        })
    for c in kids:
        walk(c, f"{path} / {c['n']}", lane, critical, minimum, rows)


def chain(lanes):
    crit = sorted((l for l in lanes if l.get("critical")), key=lambda l: l["job"]["s"])
    return " → ".join(l["job"]["n"] for l in crit)


def secs(ms):
    s = int(round(ms / 1000))
    m, s = divmod(s, 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


def pct(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--min", type=float, default=5, help="seconds a child must last to count (default 5; 1 for go tests)")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--lane", help="only jobs whose name matches this regex")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    runs = pages(a.paths)
    if not runs:
        sys.exit("no trace.html found")
    lane_re = re.compile(a.lane) if a.lane else None
    rows, walls, chains, waits, seen = defaultdict(list), [], Counter(), defaultdict(list), 0
    for run, f in runs:
        try:
            d = load(f)
        except (ValueError, json.JSONDecodeError) as e:
            print(f"skip {run}: {e}", file=sys.stderr)
            continue
        seen += 1
        walls.append(d["wall"])
        chains[chain(d["lanes"])] += 1
        for l in d["lanes"]:
            name = l["job"]["n"]
            if lane_re and not lane_re.search(name):
                continue
            waits[name].append(l["queue"]["e"] - l["queue"]["s"])
            walk(l["job"], name, name, bool(l.get("critical")), a.min * 1000, rows)

    groups = []
    for path, rs in rows.items():
        med = lambda k: statistics.median(r[k] for r in rs)
        u = med("union")
        groups.append({
            "path": path, "runs": len(rs), "kind": rs[0]["kind"], "children": round(med("children")),
            "sum_ms": med("sum"), "union_ms": u, "conc": round(med("sum") / u, 2) if u else 0,
            "ceiling_ms": max(0, u - med("longest")), "crit": round(sum(r["critical"] for r in rs) / len(rs), 2),
            "order": Counter(tuple(r["names"]) for r in rs).most_common(1)[0][0],
        })
    groups.sort(key=lambda g: g["ceiling_ms"] * (0.25 + 0.75 * g["crit"]), reverse=True)
    serial = [g for g in groups if g["conc"] < 1.15]
    overlapped = [g for g in groups if g["conc"] >= 1.15]

    if a.json:
        json.dump({"runs": seen, "wall_ms": walls, "chains": chains.most_common(), "serial": serial,
                   "overlapped": overlapped,
                   "waits_ms": {k: {"p50": pct(v, .5), "p90": pct(v, .9)} for k, v in waits.items()}},
                  sys.stdout, indent=1, ensure_ascii=False)
        return

    print(f"# ghatrace: what runs one after another ({seen} runs)\n")
    print(f"wall p50 {secs(pct(walls, .5))} · p90 {secs(pct(walls, .9))} · max {secs(max(walls))}\n")
    print("## Critical chain of jobs\n\n| runs | chain |\n|---:|---|")
    for c, n in chains.most_common(5):
        print(f"| {n} | {c} |")
    print("\n## Wait for a runner, per job\n\n| job | runs | p50 | p90 |\n|---|---:|---:|---:|")
    for k, v in sorted(waits.items(), key=lambda kv: -pct(kv[1], .9))[:a.top]:
        print(f"| {k} | {len(v)} | {secs(pct(v, .5))} | {secs(pct(v, .9))} |")
    print(f"\n## In sequence (conc < 1.15, children ≥ {a.min:g}s), by ceiling × critical share\n")
    print("| path | kind | runs | crit | children | sum | union | conc | ceiling | order (most frequent) |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for g in serial[:a.top]:
        order = " → ".join(g["order"][:6]) + (" → …" if len(g["order"]) > 6 else "")
        print(f"| {g['path']} | {g['kind']} | {g['runs']} | {g['crit']:.0%} | {g['children']} | {secs(g['sum_ms'])} "
              f"| {secs(g['union_ms'])} | {g['conc']} | {secs(g['ceiling_ms'])} | {order} |")
    print("\n## Already overlapped (conc ≥ 1.15): check the overlap pays, not that it exists\n")
    print("| path | runs | crit | children | sum | union | conc | ceiling |\n|---|---:|---:|---:|---:|---:|---:|---:|")
    for g in overlapped[:a.top]:
        print(f"| {g['path']} | {g['runs']} | {g['crit']:.0%} | {g['children']} | {secs(g['sum_ms'])} | {secs(g['union_ms'])} "
              f"| {g['conc']} | {secs(g['ceiling_ms'])} |")
    print("\nceiling = union − longest child: the most full overlap could save, before dependencies and cores.")


if __name__ == "__main__":
    main()
