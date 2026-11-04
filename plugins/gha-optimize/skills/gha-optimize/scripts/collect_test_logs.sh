#!/usr/bin/env bash
# collect_test_logs.sh — Downloads the per-test evidence of a workflow's runs: each job's log and,
# with -a, the artifacts holding JUnit XML or `go test -json`. Read-only.
#
# Usage:
#   scripts/collect_test_logs.sh -w workflow [-R owner/repo] [-e event] [-n runs] [-J regex]
#                                [-a artifact-glob] [-o outdir]
#
#   -w  workflow name or .yml file (required: one workflow is one population)
#   -e  event filter (default: any)
#   -n  completed runs to download (default 10)
#   -J  download the logs of jobs whose name matches this extended regex (default: all)
#   -a  also download artifacts matching this glob
#   -o  output directory (default /tmp/gha-tests)
#
# Output: <outdir>/<run-id>/meta.json, <outdir>/<run-id>/<job>.log, <outdir>/<run-id>/<artifact>/...
# Then:   python3 "$(dirname "$0")/test_signals.py" <outdir>

set -euo pipefail

REPO=""; WORKFLOW=""; EVENT=""; LIMIT=10; JOBS=""; ARTIFACT=""; OUT=/tmp/gha-tests
while getopts "R:w:e:n:J:a:o:h" opt; do
  case $opt in
    R) REPO=$OPTARG ;; w) WORKFLOW=$OPTARG ;; e) EVENT=$OPTARG ;; n) LIMIT=$OPTARG ;;
    J) JOBS=$OPTARG ;; a) ARTIFACT=$OPTARG ;; o) OUT=$OPTARG ;;
    *) sed -n '2,16p' "$0"; exit 2 ;;
  esac
done
[ -n "$WORKFLOW" ] || { echo "collect_test_logs: -w is required" >&2; exit 2; }
[ -n "$REPO" ] || REPO=$(gh repo view --json nameWithOwner --jq .nameWithOwner)

args=(-R "$REPO" -w "$WORKFLOW" -s completed -L "$LIMIT" --json databaseId,headSha,conclusion,event,createdAt)
[ -z "$EVENT" ] || args+=(-e "$EVENT")

mkdir -p "$OUT"
# Into a variable first: a listing that failed inside a pipe would read as no runs.
runs=$(gh run list "${args[@]}")
echo "$runs" | jq -c '.[]' | while read -r run; do
  id=$(jq -r .databaseId <<<"$run")
  dir="$OUT/$id"
  mkdir -p "$dir"
  printf '%s\n' "$run" > "$dir/meta.json"
  gh api --paginate "repos/$REPO/actions/runs/$id/jobs?per_page=100" --jq '.jobs[] | [.id, .name] | @tsv' |
    while IFS=$'\t' read -r job name; do
      if [ -n "$JOBS" ] && ! grep -qE -- "$JOBS" <<<"$name"; then continue; fi
      # A log gone with the retention window is a hole in the data, not a stop.
      gh api "repos/$REPO/actions/jobs/$job/logs" > "$dir/${name//\//_}.log" 2>/dev/null ||
        { echo "collect_test_logs: no log for run $id job $name" >&2; rm -f "$dir/${name//\//_}.log"; }
    done
  if [ -n "$ARTIFACT" ]; then
    gh run download "$id" -R "$REPO" -p "$ARTIFACT" -D "$dir" 2>/dev/null ||
      echo "collect_test_logs: no artifact matching $ARTIFACT in run $id" >&2
  fi
done
echo "wrote $OUT"
