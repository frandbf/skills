#!/usr/bin/env bash
# Runs `versions check` in every repository under ROOT that has a versions.yaml, in parallel, and
# prints each repository's table under its name with the command's exit status: 0 nothing behind,
# 1 something behind, anything else an error (no network, no go.mod, a track check cannot read).
#
# ROOT is the first argument, else the parent of the current directory: a spin-stack checkout is
# one directory per repository, side by side.
set -uo pipefail

root=${1:-$(cd .. && pwd)}
# Seven repositories asking api.github.com at once is past the unauthenticated limit (403 on
# every github-release track): the command sends GITHUB_TOKEN when set, so gh's token is lent.
if [ -z "${GITHUB_TOKEN:-}" ] && command -v gh >/dev/null; then
  GITHUB_TOKEN=$(gh auth token 2>/dev/null) && export GITHUB_TOKEN
fi
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

shopt -s nullglob
for file in "$root"/*/versions.yaml; do
  repo=$(dirname "$file")
  name=$(basename "$repo")
  # A worktree of another repository in the checkout is that repository at another branch,
  # not a repository: its drift is the branch's, and its PR would be the other's.
  case "$(git -C "$repo" rev-parse --git-common-dir 2>/dev/null)" in
    .git | "") ;;
    *) printf '=== %s (skipped: a worktree of %s)\n\n' "$name" "$(git -C "$repo" rev-parse --git-common-dir)"; continue ;;
  esac
  (
    cd "$repo" || exit 2
    # go-tools is the command's own module: `go tool versions` is not pinned there.
    if grep -q '^module github.com/spin-stack/go-tools$' go.mod 2>/dev/null; then
      go run ./cmd/versions check
    else
      go tool versions check
    fi
  ) >"$out/$name.txt" 2>&1 &
  echo "$name $!" >>"$out/pids"
done
while read -r name pid; do
  wait "$pid"
  echo $? >"$out/$name.status"
done <"$out/pids"

for status in "$out"/*.status; do
  name=$(basename "$status" .status)
  printf '=== %s (exit %s)\n' "$name" "$(cat "$status")"
  cat "$out/$name.txt"
  echo
done
