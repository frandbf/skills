#!/usr/bin/env bash
# collect_ghatrace.sh — The ghatrace page (trace.html) of a workflow's last runs, for ghatrace_serial.py.
# Read-only: never cancels, re-runs, or modifies anything.
#
# For a repository whose workflow already runs ghatrace (https://spin-stack.github.io/go-tools/ghatrace/).
# Each run's trace.html is taken from the run's artifacts while GitHub still holds it. When it has
# expired, the page is written again with `ghatrace run -run <id>` if a ghatrace is at hand: the jobs
# and steps come from the API as long as the run exists, composite steps from the logs while they are
# kept, and the spans only while the run's ghatrace-* artifacts are (often days, not weeks).
#
# Usage:
#   scripts/collect_ghatrace.sh -w workflow [-R owner/repo] [-e event] [-b branch] [-n runs]
#                               [-o outdir] [-g ghatrace-command]
#
#   -w  the workflow that runs ghatrace (name or .yml file); required
#   -R  repo (default: the current directory's repo)
#   -e  filter by event: pull_request | push | merge_group ...
#   -b  filter by branch
#   -n  number of completed runs (default 20)
#   -o  output directory (default /tmp/gha-ghatrace)
#   -g  the command that runs ghatrace, to write expired pages again
#       (default: `go tool ghatrace` when go.mod has it as a tool, else `ghatrace` on PATH, else none)
#
# Output:
#   <outdir>/runs.json              the runs listed
#   <outdir>/<run-id>/trace.html    one page per run that has one
#   <outdir>/index.tsv              run, source (artifact | regenerated | regenerated-no-spans | missing),
#                                   conclusion, event, created
#
# Then: python3 "$(dirname "$0")/ghatrace_serial.py" <outdir>

set -euo pipefail

REPO=""; WORKFLOW=""; EVENT=""; BRANCH=""; LIMIT=20; OUT=/tmp/gha-ghatrace; GT=""
while getopts "R:w:e:b:n:o:g:h" opt; do
  case $opt in
    R) REPO=$OPTARG ;; w) WORKFLOW=$OPTARG ;; e) EVENT=$OPTARG ;; b) BRANCH=$OPTARG ;;
    n) LIMIT=$OPTARG ;; o) OUT=$OPTARG ;; g) GT=$OPTARG ;;
    h) sed -n '2,31p' "$0"; exit 0 ;;
    *) echo "invalid option" >&2; exit 2 ;;
  esac
done
[ -n "$WORKFLOW" ] || { echo "ERROR: -w workflow is required (the one whose YAML runs ghatrace)" >&2; exit 2; }

for bin in gh jq; do
  command -v "$bin" >/dev/null || { echo "ERROR: '$bin' is missing." >&2; exit 1; }
done
gh auth status >/dev/null 2>&1 || { echo "ERROR: gh is not authenticated (gh auth status). Do not change authentication; report the limitation." >&2; exit 1; }
if [ -z "$REPO" ]; then
  REPO=$(gh repo view --json nameWithOwner --jq .nameWithOwner) || { echo "ERROR: could not determine the repo; use -R owner/repo" >&2; exit 1; }
fi
if [ -z "$GT" ]; then
  if [ -f go.mod ] && grep -q 'go-tools/cmd/ghatrace' go.mod; then GT="go tool ghatrace"
  elif command -v ghatrace >/dev/null; then GT="ghatrace"; fi
fi

mkdir -p "$OUT"
echo "repo=$REPO workflow=$WORKFLOW runs=$LIMIT out=$OUT regenerate=${GT:-no}" >&2

ARGS=(run list -R "$REPO" --workflow "$WORKFLOW" --status completed --limit "$LIMIT"
      --json databaseId,event,conclusion,createdAt,headBranch)
[ -n "$EVENT" ]  && ARGS+=(--event "$EVENT")
[ -n "$BRANCH" ] && ARGS+=(--branch "$BRANCH")
gh "${ARGS[@]}" > "$OUT/runs.json"

# An artifact uploaded with `archive: false` is the file itself, and `gh run download` fails on it
# ("not a valid zip file"); the API's zip endpoint hands back whatever was stored, so read the magic.
fetch_artifact() { # <artifact-id> <dest-file>
  local tmp="$2.part"
  gh api "repos/$REPO/actions/artifacts/$1/zip" > "$tmp" || return 1
  if [ "$(head -c 2 "$tmp")" = "PK" ]; then
    unzip -p "$tmp" "$(basename "$2")" > "$2" 2>/dev/null || unzip -p "$tmp" > "$2"
    rm -f "$tmp"
  else
    mv "$tmp" "$2"
  fi
}

printf 'run\tsource\tconclusion\tevent\tcreated\n' > "$OUT/index.tsv"
jq -r '.[] | [.databaseId, .conclusion, .event, .createdAt] | @tsv' "$OUT/runs.json" |
while IFS=$'\t' read -r id conclusion event created; do
  dir="$OUT/$id"; mkdir -p "$dir"
  src=missing
  arts=$(gh api "repos/$REPO/actions/runs/$id/artifacts" --paginate --jq '.artifacts[] | select(.expired | not) | [.id, .name] | @tsv' 2>/dev/null || true)
  page=$(awk -F'\t' '$2 == "trace.html" || $2 ~ /^trace\.html/ {print $1; exit}' <<<"$arts")
  if [ -s "$dir/trace.html" ]; then
    src=$(cat "$dir/.source" 2>/dev/null || echo artifact)
  elif [ -n "$page" ] && fetch_artifact "$page" "$dir/trace.html" && grep -q 'const data = ' "$dir/trace.html"; then
    src=artifact
  elif [ -n "$GT" ]; then
    spans=$(awk -F'\t' '$2 ~ /^ghatrace-/' <<<"$arts" | wc -l)
    if GH_TOKEN=${GH_TOKEN:-$(gh auth token)} $GT run -repo "$REPO" -run "$id" -out "$dir" >"$dir/summary.md" 2>"$dir/ghatrace.err" && [ -s "$dir/trace.html" ]; then
      if [ "$spans" -gt 0 ]; then src=regenerated; else src=regenerated-no-spans; fi
    fi
  fi
  [ "$src" = missing ] && rm -f "$dir/trace.html"
  echo "$src" > "$dir/.source"
  printf '%s\t%s\t%s\t%s\t%s\n' "$id" "$src" "$conclusion" "$event" "$created" >> "$OUT/index.tsv"
  echo "   $id $src" >&2
done

echo ">> $(awk -F'\t' 'NR > 1 && $2 != "missing"' "$OUT/index.tsv" | wc -l) of $(jq length "$OUT/runs.json") runs have a page; see $OUT/index.tsv" >&2
