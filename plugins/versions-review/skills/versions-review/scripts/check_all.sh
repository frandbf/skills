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
    # The proposal is about what is merged: a checkout on another branch (a peer's work, an
    # old base) is checked at origin/main's file, and the output says so.
    file=versions.yaml
    branch=$(git branch --show-current 2>/dev/null)
    if [ -n "$branch" ] && [ "$branch" != main ] && git rev-parse -q --verify origin/main >/dev/null 2>&1; then
      file="$out/$name.main.yaml"
      git show origin/main:versions.yaml >"$file" 2>/dev/null || file=versions.yaml
      [ "$file" = versions.yaml ] || echo "(origin/main's file: the checkout is on $branch)"
    fi
    # go-tools' latest release, the command every repository's `go tool task` puts on its PATH:
    # what its CI runs, whatever its go.mod pins of go-tools as a library. go-tools itself runs
    # its own tree. A file no go-tools reads (its header says what does: website's `task
    # sources:bump` and sync.yml) is reported, not checked.
    if grep -q '^module github.com/spin-stack/go-tools$' go.mod 2>/dev/null; then
      go run ./cmd/versions check -file "$file"
    elif grep -q 'spin-stack/go-tools' go.mod 2>/dev/null; then
      go run github.com/spin-stack/go-tools/cmd/versions@latest check -file "$file"
    else
      echo "no go-tools in go.mod: this file is read by what its header names"; head -5 versions.yaml; exit 3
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
