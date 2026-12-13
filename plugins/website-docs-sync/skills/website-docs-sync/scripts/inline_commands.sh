#!/usr/bin/env bash
# Every `spin ...` command a hand-written page quotes inline, checked against a spin binary's
# own subcommand lists. refgen checks the commands in bash blocks; this covers the prose.
#
#   inline_commands.sh <website checkout> [spin binary]
#
# Prints one MISSING line per command path the binary does not have, with where pages say it.
# Exit 1 when any is missing. It checks itself first on a command no spin has.
set -euo pipefail

site=${1:?usage: inline_commands.sh <website checkout> [spin binary]}
spin=${2:-$(command -v spin)}

# A subcommand list, from --help. Cobra answers --help on an unknown subcommand with the
# parent's help and exit 0, so an exit status proves nothing: read the list instead.
subs() { "$spin" "$@" --help </dev/null 2>&1 | awk '/\[command\]/{c=1} c && /^  [a-z][a-z-]* +[A-Z]/{print $1}'; }

# The first word of a command that is not a subcommand where one is expected; nothing when the
# path exists or reaches a command that takes arguments.
missing() {
  local -a words=($1) path=()
  local w list
  for w in "${words[@]:1}"; do
    list=$(subs "${path[@]}")
    [ -z "$list" ] && return 0
    grep -qx -- "$w" <<<"$list" || { echo "spin ${path[*]:+${path[*]} }$w"; return 0; }
    path+=("$w")
  done
}

[ -n "$(missing "spin no-such-command-xyz")" ] || { echo "self-check failed: the probe passes a command spin does not have" >&2; exit 2; }

locs=$(cd "$site" && git ls-files 'src/content/docs/*.md' 'src/content/docs/*.mdx' \
  | grep -v '/reference/' | xargs grep -HnoE '`spin [a-z][a-z -]*' | sed -E 's/ +$//')

status=0
while IFS= read -r cmd; do
  m=$(missing "$cmd")
  [ -z "$m" ] && continue
  status=1
  where=$(grep -F ":\`$m" <<<"$locs" | cut -d: -f1,2 | paste -sd' ' -)
  echo "MISSING: $m  ($where)"
done < <(cut -d'`' -f2 <<<"$locs" | sort -u)
exit $status
