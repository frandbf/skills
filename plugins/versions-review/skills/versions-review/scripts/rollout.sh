#!/usr/bin/env bash
# Says, per repository under ROOT, how far it has taken go-tools: the go-tools its go.mod pins
# against the latest module version, the Dependabot pull request that moves it, whether a workflow
# refreshes its pins on a schedule, and each `follows` entry of its versions.yaml, which a person
# reads and with may compute. Reads; changes nothing.
#
# ROOT is the first argument, else the parent of the current directory.
set -uo pipefail

root=${1:-$(cd .. && pwd)}
latest=$(go list -m -json github.com/spin-stack/go-tools@latest 2>/dev/null | jq -r .Version)
printf 'go-tools latest: %s\n\n' "${latest:-unknown (no module version yet: go list -m ...@latest)}"

shopt -s nullglob
for mod in "$root"/*/go.mod; do
  repo=$(dirname "$mod")
  name=$(basename "$repo")
  case "$(git -C "$repo" rev-parse --git-common-dir 2>/dev/null)" in
    .git | "") ;;
    *) continue ;;
  esac
  pinned=$(awk '$1 == "github.com/spin-stack/go-tools" { print $2; exit }' "$mod")
  [ -n "$pinned" ] || grep -q '^module github.com/spin-stack/go-tools$' "$mod" || continue
  slug=$(git -C "$repo" remote get-url origin 2>/dev/null | sed -E 's#.*github\.com[:/]##; s#\.git$##')
  printf '=== %s (%s)\n' "$name" "$slug"
  if [ -n "$pinned" ]; then
    mark=""; [ "$pinned" = "$latest" ] || mark="  behind"
    printf 'go.mod go-tools: %s%s\n' "$pinned" "$mark"
    if [ -n "$slug" ]; then
      prs=$(gh pr list -R "$slug" --state open --search "go-tools in:title,body author:app/dependabot" --json number,title --jq '.[] | "#\(.number) \(.title)"' 2>/dev/null)
      printf 'dependabot: %s\n' "${prs:-no open pull request names go-tools}"
    fi
  fi
  refresh=$(grep -lE 'versions refresh|refresh:move|refresh:kernel' "$repo"/Taskfile.yml "$repo"/.github/workflows/*.yml 2>/dev/null | sed "s#$repo/##" | tr '\n' ' ')
  printf 'refresh: %s\n' "${refresh:-none: nothing moves its pins until someone looks}"
  if [ -f "$repo/versions.yaml" ]; then
    awk '/^- name:/ { n = $3 } /^  track: follows / { sub(/^  track: /, ""); printf "follows: %s %s\n", n, $0 }' "$repo/versions.yaml"
  fi
  echo
done
