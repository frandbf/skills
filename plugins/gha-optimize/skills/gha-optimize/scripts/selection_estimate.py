#!/usr/bin/env python3
"""selection_estimate.py — What test selection would have skipped on a repository's merged PRs.

Usage (from the repository, read-only):
    python3 scripts/selection_estimate.py [-n PRS] [--repo owner/repo] [--full-trigger GLOB]...
        [--docs GLOB]... [--other-stack DIR]... [--go-tags TAGS] [--go-closure NAME=PKG[,PKG]]...
        [--max-share 0.25] [--json]

Each PR's files fall in one class, and anything not understood runs everything:
  docs       only prose no package embeds (pass --full-trigger when a site or test reads it)
  full       touches a full-suite trigger, more files than the listing returns, or a file no
             package claims (selection there would be a guess)
  graph      a Go module's source: selects the test binaries that reach the changed packages
  source     other source, or only files under an --other-stack directory: classes only; measure
             with the runner's own selection (see the reference)

--other-stack dashboard says that directory's files reach no Go test. Say it only after checking:
a Go test or a built binary that reads that directory makes it false.
--go-closure NAME=./cmd/server names what a lane that runs a binary depends on, and reports how
many PRs reach it: a lane is only skippable on the PRs that do not.

The estimate applies today's import graph to old PRs. It reports no time: weigh it by the critical
path before calling it a saving. A static graph cannot see a test that reads a file of another
package or runs a built binary; the shadow period in references/test-selection.md measures that.
"""
import argparse, fnmatch, json, os, subprocess, sys
from collections import Counter, defaultdict
from statistics import median

GH_FILES_LIMIT = 100  # gh pr list returns at most this many files per PR

FULL_TRIGGERS = [
    "package-lock.json", "*/package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock*", "npm-shrinkwrap.json",
    "poetry.lock", "uv.lock", "Pipfile.lock", "requirements*.txt", "*/requirements*.txt", "go.mod", "go.sum", "go.work*",
    "Cargo.lock", ".github/*", "Taskfile*", "taskfiles/*", "Makefile", "*/Makefile", "Dockerfile*", "*/Dockerfile*",
    "docker-compose*", "compose*.y*ml", "versions.yaml", ".tool-versions", ".nvmrc", ".node-version", ".python-version",
    "tsconfig*.json", "*/tsconfig*.json", "vitest.*", "*/vitest.*", "vite.config.*", "*/vite.config.*", "jest.config.*",
    "*/jest.config.*", "playwright.config.*", "*/playwright.config.*", "pytest.ini", "*/pytest.ini", "tox.ini", "conftest.py",
    "*/conftest.py", "pyproject.toml", "*/pyproject.toml", "setup.cfg", "package.json", "*/migrations/*", "migrations/*",
    "*.sql", "*.proto", ".env*", "*/.env*",
]
# Not *.txt or images: an allow list or a golden file is an input to a test.
DOCS = ["*.md", "*.mdx", "*.rst", "LICENSE*", "NOTICE*", "CODEOWNERS"]
FIXTURE_DIRS = {"testdata", "fixtures", "__fixtures__", "__snapshots__"}
SOURCE = ("*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs", "*.cjs", "*.vue", "*.svelte", "*.py", "*.go", "*.rs", "*.java", "*.kt", "*.rb", "*.css", "*.scss", "*.astro", "*.html")


def matches(path, globs):
    return any(fnmatch.fnmatch(path, g) for g in globs)


def is_docs(path, docs, graph):
    if not matches(path, docs) or FIXTURE_DIRS & set(path.split("/")):
        return False
    return graph is None or path not in graph.owners


class GoGraph:
    """Which test binaries reach which packages, and which package owns which file."""

    def __init__(self, tests, owners, closures=None):
        self.tests = tests  # test binary's package -> set of packages it depends on
        self.owners = owners  # module-relative embedded file or package directory -> package
        self.closures = closures or {}

    def owner(self, path):
        """A file's package: its own directory, or an ancestor when under testdata/ (Go ignores that tree). None otherwise."""
        if path in self.owners:
            return self.owners[path]
        d = os.path.dirname(path)
        # The module root is a package in some repositories, and its directory also holds what
        # configures the repository: only its Go files are its own.
        if d in self.owners and (d or path.endswith(".go")):
            return self.owners[d]
        parts = path.split("/")
        if "testdata" in parts:
            return self.owners.get("/".join(parts[: parts.index("testdata")]))
        return None

    def select(self, files):
        """(test binaries reached, packages whose code changed), or None when a file has no owner."""
        code, tests_only = set(), set()
        for f in files:
            pkg = self.owner(f)
            if pkg is None:
                return None
            (tests_only if f.endswith("_test.go") else code).add(pkg)
        selected = {t for t, deps in self.tests.items() if deps & code}
        return selected | {p for p in tests_only if p in self.tests}, code


def strip_variant(path):
    return path.split(" ", 1)[0]


def load_go_graph(tags, closures):
    root = subprocess.check_output(["go", "list", "-m", "-f", "{{.Dir}}"], text=True).strip().splitlines()[0]
    tag_args = [f"-tags={tags}"] if tags else []
    out = subprocess.check_output(["go", "list", "-e", "-test", "-json", *tag_args, "./..."], text=True, cwd=root)
    dec = json.JSONDecoder()
    tests, owners, pos, broken = {}, {}, 0, []
    while pos < len(out):
        while pos < len(out) and out[pos].isspace():
            pos += 1
        if pos >= len(out):
            break
        p, pos = dec.raw_decode(out, pos)
        path = p["ImportPath"]
        if p.get("Error"):
            broken.append(path)
        if path.endswith(".test"):
            tested = path[: -len(".test")]
            tests[tested] = {strip_variant(d) for d in p.get("Deps", [])} | {tested}
            continue
        if " " in path or not p.get("Dir", "").startswith(root):
            continue
        rel = os.path.relpath(p["Dir"], root)
        rel = "" if rel == "." else rel
        owners[rel] = path
        for field in ("EmbedFiles", "TestEmbedFiles", "XTestEmbedFiles"):
            for f in p.get(field) or []:
                owners[os.path.normpath(os.path.join(rel, f))] = path
    if broken:
        print(f"selection_estimate: go list could not load {len(broken)} packages, first {broken[0]}: their edges are missing; check --go-tags", file=sys.stderr)
    named = {}
    for name, pkgs in closures.items():
        # No -e: a closure of a package that does not load would read as a lane no PR reaches.
        listed = subprocess.check_output(["go", "list", "-deps", *tag_args, *pkgs], text=True, cwd=root)
        named[name] = {strip_variant(l) for l in listed.split()}
    return GoGraph(tests, owners, named)


def classify(files, full_triggers, docs, graph, max_share, other_stacks=()):
    """(class, reason, selected test binaries or None, changed packages or None)."""
    if len(files) >= GH_FILES_LIMIT:
        return "full", "listing truncated", None, None
    for f in files:
        if matches(f, full_triggers):
            return "full", f"trigger: {f}", None, None
    rest = [f for f in files if not is_docs(f, docs, graph)]
    if not rest:
        return "docs", "", set(), set()
    outside = [f for f in rest if any(f.startswith(d.rstrip("/") + "/") for d in other_stacks)]
    if outside and len(outside) == len(rest):
        return "source", "", set() if graph else None, set() if graph else None
    rest = [f for f in rest if f not in outside]
    if graph is None:
        for f in rest:
            if not matches(f, SOURCE):
                return "full", f"unknown file: {f}", None, None
        return "source", "", None, None
    chosen = graph.select(rest)
    if chosen is None:
        orphan = next(f for f in rest if graph.owner(f) is None)
        return "full", f"no package owns: {orphan}", None, None
    selected, changed = chosen
    if graph.tests and len(changed) / max(len(set(graph.owners.values())), 1) > max_share:
        return "full", "diff above the package threshold", None, None
    return "graph", "", selected, changed


def fetch_prs(n, repo):
    cmd = ["gh", "pr", "list", "--state", "merged", "-L", str(n), "--json", "number,files"]
    if repo:
        cmd += ["-R", repo]
    return [{"number": p["number"], "files": [f["path"] for f in p["files"]]} for p in json.loads(subprocess.check_output(cmd, text=True))]


def estimate(prs, full_triggers, docs, graph, max_share=0.25, other_stacks=()):
    classes, reasons, shares = Counter(), Counter(), []
    closure_hits, named, prs_on_package = Counter(), Counter(), Counter()
    n_tests = len(graph.tests) if graph else 0
    for pr in prs:
        cls, why, selected, changed = classify(pr["files"], full_triggers, docs, graph, max_share, other_stacks)
        classes[cls] += 1
        if why:
            kind, _, path = why.partition(": ")
            reasons[kind] += 1
            if path:
                named[path.split("/")[0]] += 1
        if graph:
            if cls == "full":
                shares.append(1.0)
            elif n_tests:
                shares.append(len(selected) / n_tests)
            for name, deps in graph.closures.items():
                if cls == "full" or (changed and changed & deps):
                    closure_hits[name] += 1
            code = [f for f in pr["files"] if (f.endswith(".go") and not f.endswith("_test.go")) or f in graph.owners]
            for pkg in {graph.owner(f) for f in code} - {None}:
                prs_on_package[pkg] += 1
    hubs = []
    if graph:
        for pkg, touching in prs_on_package.items():
            reached = sum(1 for deps in graph.tests.values() if pkg in deps)
            if reached:
                hubs.append({"package": pkg, "prs_changing_it": touching, "test_binaries_reaching": reached, "reruns": touching * reached})
    n = max(len(prs), 1)
    out = {
        "prs": len(prs),
        "classes": {k: classes[k] for k in ("docs", "full", "graph", "source")},
        "full_because": dict(reasons.most_common()),
        "full_because_top_path": dict(named.most_common(10)),
    }
    if graph:
        shares.sort()
        out["test_binaries"] = n_tests
        out["selected_share"] = {
            "median": round(median(shares), 3) if shares else None,
            "p90": round(shares[min(len(shares) - 1, int(len(shares) * 0.9))], 3) if shares else None,
            "mean": round(sum(shares) / len(shares), 3) if shares else None,
        }
        out["closures"] = {k: {"prs_reaching": closure_hits[k], "share": round(closure_hits[k] / n, 3)} for k in graph.closures}
        out["hub_packages"] = sorted(hubs, key=lambda h: -h["reruns"])[:15]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", type=int, default=100)
    ap.add_argument("--repo")
    ap.add_argument("--full-trigger", action="append", default=[])
    ap.add_argument("--docs", action="append", default=[])
    ap.add_argument("--other-stack", action="append", default=[])
    ap.add_argument("--go-tags", default="")
    ap.add_argument("--go-closure", action="append", default=[])
    ap.add_argument("--max-share", type=float, default=0.25)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    graph = None
    if os.path.exists("go.mod"):
        closures = {}
        for c in args.go_closure:
            name, _, pkgs = c.partition("=")
            closures[name] = pkgs.split(",")
        graph = load_go_graph(args.go_tags, closures)
    elif args.go_closure:
        sys.exit("selection_estimate: --go-closure needs a go.mod in the current directory")

    r = estimate(fetch_prs(args.n, args.repo), FULL_TRIGGERS + args.full_trigger, DOCS + args.docs, graph, args.max_share, args.other_stack)
    if args.json:
        json.dump(r, sys.stdout, indent=2)
        print()
        return
    print(f"# Selection estimate — {r['prs']} merged PRs\n\n| class | PRs |\n|---|---:|")
    for k, v in r["classes"].items():
        print(f"| {k} | {v} |")
    if r["full_because"]:
        print("\nWhy full: " + ", ".join(f"{k} {v}" for k, v in r["full_because"].items()))
        print("Under: " + ", ".join(f"{k} {v}" for k, v in r["full_because_top_path"].items()))
    if graph:
        s = r["selected_share"]
        print(f"\nShare of {r['test_binaries']} test binaries selected: median {s['median']}, p90 {s['p90']}, mean {s['mean']}")
        for k, v in r["closures"].items():
            print(f"Lane on {k}: {v['prs_reaching']} of {r['prs']} PRs reach its Go closure, so it is skippable on at most {r['prs'] - v['prs_reaching']} (--other-stack PRs count as not reaching it)")
        print("\n## Packages whose changes rerun the most: PRs changing it × test binaries reaching it\n")
        print("| package | PRs | test binaries | reruns |\n|---|---:|---:|---:|")
        for h in r["hub_packages"]:
            print(f"| {h['package']} | {h['prs_changing_it']} | {h['test_binaries_reaching']} | {h['reruns']} |")


if __name__ == "__main__":
    main()
