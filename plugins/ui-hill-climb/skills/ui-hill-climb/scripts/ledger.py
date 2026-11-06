#!/usr/bin/env python3
"""Summarize a ui-hill-climb ledger: per round, the median score per category, the weakest
category, the pairwise win rate over the baseline, and the noise floor measured on the control.

  python3 ledger.py ui-hill-climb/ledger.jsonl [--json]

Each line of the ledger is one reviewer's un-blinded answer for one round (references/council.md):
  {"round": 3, "reviewer": "codex", "kind": "full", "scores": {...}, "control": {...},
   "pairs": [{"screen": "...", "winner": "candidate|baseline|tie"}], "findings": [...]}

The noise floor of a reviewer is the largest absolute difference, over every category, between its
control scores in a round and its baseline scores in round 0: the images are the same, so any
difference is the reviewer, not the UI. A median gain over round 0 no larger than the noise floor
is flagged.
"""

import json
import statistics
import sys
from collections import defaultdict

CATEGORIES = ["hierarchy", "typography", "spacing", "color", "consistency",
              "density", "usability", "polish", "responsive", "identity"]


def load(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                sys.exit(f"{path}:{n}: {e}")
    return rows


def summarize(rows):
    by_round = defaultdict(list)
    for r in rows:
        by_round[r["round"]].append(r)
    if 0 not in by_round:
        sys.exit("no round 0: the baseline must be scored before anything can be compared")

    # A reviewer's baseline: the mean of its round-0 scores (round 0 is scored twice).
    baseline = defaultdict(lambda: defaultdict(list))
    for r in by_round[0]:
        for c in CATEGORIES:
            baseline[r["reviewer"]][c].append(r["scores"][c])
    baseline = {rv: {c: statistics.mean(v) for c, v in cats.items()} for rv, cats in baseline.items()}

    def drift(r):
        b = baseline.get(r["reviewer"])
        if not b or not r.get("control"):
            return None
        return max(abs(r["control"][c] - b[c]) for c in CATEGORIES)

    base_median = statistics.median(
        statistics.median(r["scores"][c] for r in by_round[0]) for c in CATEGORIES)

    out = []
    for rnd in sorted(by_round):
        rs = by_round[rnd]
        med = {c: statistics.median(r["scores"][c] for r in rs) for c in CATEGORIES}
        overall = statistics.median(med.values())
        weakest = min(med, key=med.get)
        drifts = {r["reviewer"]: drift(r) for r in rs if drift(r) is not None}
        noise = max(drifts.values()) if drifts else None

        pairs = [p for r in rs for p in r.get("pairs", [])]
        wins = sum(p["winner"] == "candidate" for p in pairs)
        losses = sum(p["winner"] == "baseline" for p in pairs)
        # Screens a majority of this round's reviewers say lost to the baseline.
        votes = defaultdict(list)
        for p in pairs:
            votes[p["screen"]].append(p["winner"])
        lost = sorted(s for s, v in votes.items() if v.count("baseline") > len(v) / 2)

        gain = overall - base_median
        out.append({
            "round": rnd,
            "kind": ",".join(sorted({r.get("kind", "full") for r in rs})),
            "reviewers": sorted(r["reviewer"] for r in rs),
            "median": overall,
            "gain": gain,
            "weakest": [weakest, med[weakest]],
            "categories": med,
            "win_rate": wins / len(pairs) if pairs else None,
            "losses": losses,
            "lost_screens": lost,
            "noise_floor": noise,
            "drift": drifts,
            "within_noise": noise is not None and rnd > 0 and abs(gain) <= noise,
        })
    return out


def main():
    argv = [a for a in sys.argv[1:] if a != "--json"]
    if len(argv) != 1:
        sys.exit(__doc__)
    report = summarize(load(argv[0]))
    if "--json" in sys.argv:
        json.dump(report, sys.stdout, indent=2)
        print()
        return
    print(f"{'round':>5} {'kind':<6} {'median':>6} {'gain':>5} {'weakest':<18} {'win%':>5} {'noise':>5}  notes")
    for r in report:
        win = f"{r['win_rate'] * 100:.0f}" if r["win_rate"] is not None else "-"
        noise = f"{r['noise_floor']:.1f}" if r["noise_floor"] is not None else "-"
        notes = []
        if r["within_noise"]:
            notes.append("gain within noise")
        if r["lost_screens"]:
            notes.append("lost: " + ",".join(r["lost_screens"]))
        weakest = f"{r['weakest'][0]} {r['weakest'][1]:g}"
        print(f"{r['round']:>5} {r['kind']:<6} {r['median']:>6.1f} {r['gain']:>+5.1f} {weakest:<18} {win:>5} {noise:>5}  {'; '.join(notes)}")


if __name__ == "__main__":
    main()
