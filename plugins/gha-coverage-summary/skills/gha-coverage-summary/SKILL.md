---
name: gha-coverage-summary
description: Add test-coverage reporting to an existing GitHub Actions test job, writing a Job Summary and retained HTML artifact without PR comments or external coverage services. Use for Go, Vitest, or Jest coverage in GitHub Actions; not for third-party coverage platforms.
---

# GitHub Actions coverage summary

Add useful coverage output while keeping the workflow local to GitHub Actions: a Job Summary and an HTML artifact retained for 7 days. Modify the existing test job rather than adding a duplicate workflow.

## Boundaries

- Do not add Codecov, Coveralls, SonarCloud, Code Climate, third-party tokens, or PR comments. Do not add `pull-requests: write`.
- Preserve existing `permissions`, test commands, matrix settings, paths, and `working-directory`. Do not replace permissions with `contents: read` if the job already needs other permissions.
- Add `if: always()` to summary and upload steps. A step that reads coverage output must first check that it exists and write a short explanation to `$GITHUB_STEP_SUMMARY` when it does not.
- Use `actions/upload-artifact@v4` for artifacts. Give each stack in a monorepo a distinct artifact name, such as `coverage-go` and `coverage-web`.
- Add a coverage threshold only when the user supplies it. Never invent one.

## Workflow

1. Inspect `go.mod`, `package.json`, runner configuration, and `.github/workflows/` to identify the existing test job and its effective working directory. A monorepo may need one coverage block per test stack.
2. Extend that job's current test command to emit the coverage files required by its stack. Preserve its meaningful flags and target paths.
3. Add the summary and artifact steps below after tests. Use paths relative to the step's `working-directory`; do not assume the repository root.
4. If the user gave a threshold, add the gate after the test command and before the `always()` steps. Use the runner-native threshold mechanism where available.
5. Validate changed workflow files with `actionlint` when available. Otherwise inspect the YAML structure and the rendered `run: |` shell block; YAML alone cannot validate GitHub Actions expressions and schema.
6. Report the changed workflow, artifact name, and where the user can find the result: Actions run → job → **Summary**; HTML under **Artifacts** for 7 days.

## Go

If the existing command does not already produce a cover profile, add `-covermode=atomic -coverprofile=coverage.out` without removing its flags or package arguments.

```yaml
- name: Test
  run: go test -covermode=atomic -coverprofile=coverage.out ./...

- name: Coverage summary
  if: always()
  run: |
    if [ ! -f coverage.out ]; then
      echo "coverage.out was not produced; tests may have failed before coverage ran." >> "$GITHUB_STEP_SUMMARY"
      exit 0
    fi
    {
      echo "## Go coverage"
      echo
      echo "**$(go tool cover -func=coverage.out | awk '/^total:/ {print $3}')** total"
      echo
      echo '<details><summary>Function detail</summary>'
      echo
      echo '```'
      go tool cover -func=coverage.out
      echo '```'
      echo '</details>'
    } >> "$GITHUB_STEP_SUMMARY"
    go tool cover -html=coverage.out -o coverage.html

- name: Upload Go coverage HTML
  if: always()
  uses: actions/upload-artifact@v4
  with:
    name: coverage-go
    path: coverage.html
    retention-days: 7
    if-no-files-found: ignore
```

For a supplied minimum, derive the total from `go tool cover -func` and fail only when it is below that supplied value. Do not make the gate `always()`.

## Vitest and Jest

Prefer the runner's built-in reporters and a short Node script over a coverage-reporting action. It avoids extra permissions and works identically for Vitest and Jest because both write `coverage/coverage-summary.json` in Istanbul's format.

Configure or invoke the runner to produce `text`, `html`, and `json-summary` reports. For example:

```yaml
- run: npx vitest run --coverage.enabled true
# or: npx jest --coverage --coverageReporters=text --coverageReporters=html --coverageReporters=json-summary

- name: Coverage summary
  if: always()
  run: |
    if [ ! -f coverage/coverage-summary.json ]; then
      echo "coverage summary was not produced; tests may have failed before coverage ran." >> "$GITHUB_STEP_SUMMARY"
      exit 0
    fi
    node - <<'NODE' >> "$GITHUB_STEP_SUMMARY"
    const { total } = require('./coverage/coverage-summary.json');
    console.log('## JavaScript coverage\n');
    console.log('| Metric | Covered | Total | % |');
    console.log('|---|---:|---:|---:|');
    for (const key of ['lines', 'statements', 'functions', 'branches']) {
      const metric = total[key];
      console.log(`| ${key} | ${metric.covered} | ${metric.total} | ${metric.pct}% |`);
    }
    NODE

- name: Upload JavaScript coverage HTML
  if: always()
  uses: actions/upload-artifact@v4
  with:
    name: coverage-web
    path: coverage/lcov-report
    retention-days: 7
    if-no-files-found: ignore
```

For Vitest, ensure its configuration enables an HTML reporter and `json-summary`; its coverage provider may require the project's corresponding coverage package. For Jest, prefer a user-supplied `coverageThreshold` in its configuration as the gate. If either project changes the output directory, update all paths consistently.

## Final checks

- The job does not gain PR-write permission, a PR-commenting action, secrets, or an external coverage service.
- The coverage producer, summary, and artifact use the same directory.
- The summary and upload steps tolerate missing output; the normal test result still determines job failure.
- No coverage threshold was introduced unless requested.
