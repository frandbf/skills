#!/usr/bin/env bash
# collect_runs.sh — Downloads GitHub Actions history (runs + jobs + steps) to local JSON.
# Read-only: never cancels, re-runs, or modifies anything.
#
# Usage:
#   scripts/collect_runs.sh [-R owner/repo] [-w workflow] [-e event] [-b branch]
#                           [-n runs] [-j jobs_max] [-o outdir]
#
#   -R  repo (default: the current directory's repo)
#   -w  filter by workflow (name or .yml file)
#   -e  filter by event: pull_request | push | merge_group | schedule ...
#   -b  filter by branch
#   -n  number of runs to list (default 100)
#   -j  max runs to download jobs/steps for (default 60, most recent)
#   -o  output directory (default /tmp/gha-data)
#
# Output:
#   <outdir>/runs.json             run list (gh run list --json)
#   <outdir>/jobs/<run-id>.json    jobs + steps of each run (gh api)
#   <outdir>/workflows.json        repo workflows
#   <outdir>/protection.json       branch protection / rulesets (if permitted)
#
# Then: python3 "$(dirname "$0")/gha_metrics.py" <outdir>

set -euo pipefail

REPO=""; WORKFLOW=""; EVENT=""; BRANCH=""; LIMIT=100; JOBS_MAX=60; OUT=/tmp/gha-data
while getopts "R:w:e:b:n:j:o:h" opt; do
  case $opt in
    R) REPO=$OPTARG ;; w) WORKFLOW=$OPTARG ;; e) EVENT=$OPTARG ;; b) BRANCH=$OPTARG ;;
    n) LIMIT=$OPTARG ;; j) JOBS_MAX=$OPTARG ;; o) OUT=$OPTARG ;;
    h) sed -n '2,25p' "$0"; exit 0 ;;
    *) echo "invalid option" >&2; exit 2 ;;
  esac
done

for bin in gh jq; do
  command -v "$bin" >/dev/null || { echo "ERROR: '$bin' is missing. Continue the analysis from YAML only and state the limitation explicitly." >&2; exit 1; }
done
gh auth status >/dev/null 2>&1 || { echo "ERROR: gh is not authenticated (gh auth status). Do not change authentication; report the limitation." >&2; exit 1; }

if [ -z "$REPO" ]; then
  REPO=$(gh repo view --json nameWithOwner --jq .nameWithOwner) || { echo "ERROR: could not determine the repo; use -R owner/repo" >&2; exit 1; }
fi

mkdir -p "$OUT/jobs"
echo "repo=$REPO limit=$LIMIT jobs_max=$JOBS_MAX out=$OUT" >&2

# No `attempt`: an older gh (2.46, Ubuntu's) does not know the field and refuses the whole list,
# and nothing downstream reads it.
ARGS=(run list -R "$REPO" --limit "$LIMIT"
      --json databaseId,workflowName,workflowDatabaseId,event,status,conclusion,createdAt,startedAt,updatedAt,headBranch,headSha,displayTitle)
[ -n "$WORKFLOW" ] && ARGS+=(--workflow "$WORKFLOW")
[ -n "$EVENT" ]    && ARGS+=(--event "$EVENT")
[ -n "$BRANCH" ]   && ARGS+=(--branch "$BRANCH")

echo ">> listing runs" >&2
gh "${ARGS[@]}" > "$OUT/runs.json"
N=$(jq length "$OUT/runs.json"); echo "   $N runs" >&2

echo ">> workflows" >&2
gh api "repos/$REPO/actions/workflows" --paginate --jq '.workflows[] | {id,name,path,state}' | jq -s . > "$OUT/workflows.json" || true

echo ">> branch protection / rulesets (may fail due to permissions; non-blocking)" >&2
DEFAULT_BRANCH=$(gh repo view "$REPO" --json defaultBranchRef --jq .defaultBranchRef.name)
{
  echo '{'
  echo "\"default_branch\": \"$DEFAULT_BRANCH\","
  echo '"protection":'
  gh api "repos/$REPO/branches/$DEFAULT_BRANCH/protection" 2>/dev/null || echo 'null'
  echo ',"rulesets":'
  gh api "repos/$REPO/rulesets" --paginate 2>/dev/null | jq -s 'add' || echo 'null'
  echo '}'
} | jq . > "$OUT/protection.json" 2>/dev/null || echo '{"error":"no permission to read branch protection"}' > "$OUT/protection.json"

echo ">> jobs/steps for up to $JOBS_MAX runs (completed only)" >&2
i=0
for id in $(jq -r '.[] | select(.status=="completed") | .databaseId' "$OUT/runs.json"); do
  [ "$i" -ge "$JOBS_MAX" ] && break
  f="$OUT/jobs/$id.json"
  if [ ! -s "$f" ]; then
    # --paginate concatenates pages; jq -s merges them. Simple retry on network/rate-limit errors.
    for attempt in 1 2 3; do
      if gh api "repos/$REPO/actions/runs/$id/jobs?per_page=100" --paginate 2>/dev/null | jq -s 'map(.jobs) | add // []' > "$f.tmp"; then
        mv "$f.tmp" "$f"; break
      fi
      sleep $((attempt * 3))
    done
    [ -s "$f" ] || { echo "   ! could not fetch jobs for $id" >&2; rm -f "$f.tmp"; }
  fi
  i=$((i+1))
  [ $((i % 10)) -eq 0 ] && echo "   $i runs processed" >&2
done

echo "OK: data in $OUT. Next step: python3 "$(dirname "$0")/gha_metrics.py" $OUT" >&2
