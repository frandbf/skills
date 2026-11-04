#!/usr/bin/env python3
"""scan_repos.py — One row per repository of a checkout: its tests, and what selects them in CI.

Usage:
    python3 scripts/scan_repos.py <directory-of-repositories> [--json]

Read-only and static: it reads tracked files and greps workflows and task files, so each cell is a hint to confirm
by reading the workflow. It ranks nothing: rank by run history (gha_metrics.py), because a repository
with many tests and a short gate has nothing to gain from selection.
A directory whose .git is a file is a worktree of another repository, and is skipped.
"""
import argparse, json, os, re, subprocess

TESTS = {
    "go": re.compile(r"_test\.go$"),
    "ts": re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$"),
    "py": re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$"),
}
SELECTORS = {
    "vitest --changed": r"vitest\b.*--changed|vitest related",
    "jest changed": r"--changedSince|--findRelatedTests",
    "testmon": r"--testmon",
    "nx affected": r"nx affected",
    "turbo": r"turbo\b.*(--affected|--filter)",
    "bazel": r"bazel-diff|rdeps\(",
    "pants": r"--changed-since",
    "go graph": r"go list\b.*-deps|go list\b.*\.Deps",
    "path filter": r"dorny/paths-filter|tj-actions/changed-files|git diff --name-only",
    "named affected or touched": r"\b(affected|touched)\b",
}
RUNNERS = {"vitest": "vitest", "jest": "jest", "@playwright/test": "playwright"}


def tracked(repo):
    return subprocess.check_output(["git", "-C", repo, "ls-files"], text=True).splitlines()


def scan(repo):
    files = tracked(repo)
    tests = {k: sum(1 for f in files if rx.search(f)) for k, rx in TESTS.items()}
    runners = set()
    for f in files:
        if os.path.basename(f) == "package.json":
            try:
                with open(os.path.join(repo, f)) as fh:
                    text = fh.read()
            except OSError:
                continue
            runners |= {name for dep, name in RUNNERS.items() if f'"{dep}"' in text}
    if tests["go"]:
        runners.add("go test")
    if tests["py"]:
        runners.add("pytest")

    workflows = [f for f in files if re.match(r"\.github/workflows/.*\.ya?ml$", f)]
    text = {}
    for f in workflows:
        try:
            with open(os.path.join(repo, f), errors="replace") as fh:
                text[f] = fh.read()
        except OSError:
            pass
    joined = "\n".join(text.values())
    # A workflow that only calls `task ci` keeps its selection in the task file.
    commands = joined
    for f in files:
        if re.match(r"(Taskfile[^/]*\.ya?ml|Makefile|package\.json)$", f):
            try:
                with open(os.path.join(repo, f), errors="replace") as fh:
                    commands += "\n" + fh.read()
            except OSError:
                pass
    selectors = sorted(n for n, rx in SELECTORS.items() if re.search(rx, commands))
    return {
        "repo": os.path.basename(os.path.abspath(repo)),
        "tests": tests,
        "runners": sorted(runners),
        "workflows": len(workflows),
        "selectors": selectors,
        "pr_paths_filter": sorted(f for f, t in text.items() if re.search(r"pull_request[^\n]*:\s*\n(\s+\S[^\n]*\n)*?\s+paths(-ignore)?:", t)),
        "full_on_push": bool(re.search(r"(^|\n)\s*push:", joined)),
        "merge_group": "merge_group" in joined,
        "schedule": bool(re.search(r"(^|\n)\s*schedule:", joined)),
        "fetch_depth_0": sum(len(re.findall(r"fetch-depth:\s*0\b", t)) for t in text.values()),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rows = []
    for name in sorted(os.listdir(args.dir)):
        repo = os.path.join(args.dir, name)
        if os.path.isdir(os.path.join(repo, ".git")):
            rows.append(scan(repo))
    if args.json:
        print(json.dumps(rows, indent=2))
        return
    print("| repo | go/ts/py test files | runners | selection today | workflow `paths` on PR | full on push | merge_group | schedule | fetch-depth 0 |")
    print("|---|---|---|---|---|---|---|---|---:|")
    for r in rows:
        t = r["tests"]
        print(f"| {r['repo']} | {t['go']}/{t['ts']}/{t['py']} | {', '.join(r['runners']) or '-'} | {', '.join(r['selectors']) or '-'} | {', '.join(os.path.basename(f) for f in r['pr_paths_filter']) or '-'} | {'yes' if r['full_on_push'] else 'no'} | {'yes' if r['merge_group'] else 'no'} | {'yes' if r['schedule'] else 'no'} | {r['fetch_depth_0']} |")


if __name__ == "__main__":
    main()
