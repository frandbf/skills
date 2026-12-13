#!/usr/bin/env bash
# Validates the cross-host package structure without changing user settings.
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
plugins=(gha-optimize test-audit test-performance gha-coverage-summary kiss-yagni-review versions-review ui-hill-climb code-to-zero d2-diagrams editorial-council website-docs-sync once-and-only-once)

for plugin in "${plugins[@]}"; do
  claude_manifest="$root/plugins/$plugin/.claude-plugin/plugin.json"
  portable_manifest="$root/plugins/$plugin/plugin.json"
  skill="$root/plugins/$plugin/skills/$plugin/SKILL.md"

  jq -e --arg name "$plugin" '.name == $name' "$claude_manifest" >/dev/null
  jq -e --arg name "$plugin" '.name == $name and ."$schema" == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"' "$portable_manifest" >/dev/null
  test "$(jq -r .version "$claude_manifest")" = "$(jq -r .version "$portable_manifest")"
  test -f "$skill"
  jq -e --arg name "$plugin" 'any(.plugins[]; .name == $name and .source == ("./plugins/" + $name))' "$root/.claude-plugin/marketplace.json" >/dev/null
  awk 'NR == 1 { ok = ($0 == "---") } NR > 1 && NR < 20 && $0 == "---" { end = 1 } END { exit !(ok && end) }' "$skill"
done

jq -e --argjson count "${#plugins[@]}" '.name == "ci-tools" and (.plugins | length == $count)' "$root/.claude-plugin/marketplace.json" >/dev/null
bash -n "$root/plugins/gha-optimize/skills/gha-optimize/scripts/collect_runs.sh"
bash -n "$root/plugins/gha-optimize/skills/gha-optimize/scripts/collect_test_logs.sh"
bash -n "$root/plugins/gha-optimize/skills/gha-optimize/scripts/collect_ghatrace.sh"
bash -n "$root/plugins/versions-review/skills/versions-review/scripts/check_all.sh"
bash -n "$root/plugins/versions-review/skills/versions-review/scripts/rollout.sh"
for script in gha_metrics ci_timeline test_signals selection_estimate scan_repos ghatrace_serial; do
  python3 -m py_compile "$root/plugins/gha-optimize/skills/gha-optimize/scripts/$script.py"
done
ui="$root/plugins/ui-hill-climb/skills/ui-hill-climb"
node --check "$ui/scripts/capture.mjs"
python3 -m py_compile "$ui/scripts/ledger.py"
jq -e '.properties.scores and .properties.pairs' "$ui/references/review.schema.json" >/dev/null
python3 -B "$root/plugins/gha-optimize/skills/gha-optimize/scripts/selection_test.py" 2>&1 | tail -n 1 | grep -qx OK
bash -n "$root/plugins/d2-diagrams/skills/d2-diagrams/scripts/render.sh"
bash -n "$root/plugins/website-docs-sync/skills/website-docs-sync/scripts/inline_commands.sh"
! rg -F '"${CLAUDE_PLUGIN_ROOT}"/skills/' "$root/plugins" --glob 'SKILL.md'

if command -v claude >/dev/null; then
  claude plugin validate "$root" >/dev/null
  for plugin in "${plugins[@]}"; do
    claude plugin validate "$root/plugins/$plugin" >/dev/null
  done
fi

printf 'Cross-host skill validation passed.\n'
