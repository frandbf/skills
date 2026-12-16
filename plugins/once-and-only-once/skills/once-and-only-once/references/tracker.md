# The campaign tracker

The campaign reports in one workbook: a spreadsheet with several sheets that the owner and the
lanes keep up to date. The first sheet lists the slices. Each slice then has its own sheet, with
one row per finding, so every item can be followed from the finding to its closing evidence.

- Make it before the first slice, link it from the campaign issue, and update it as each row
  moves. It is the report: the chat summary only points at it.
- Publish it as a Claude Sheet (the Sheets artifact type, written through the Claude Docs
  connector; read its `topic.sheets` and `topic.sheets-building` guides first). Where the host
  has no Sheets, write an `.xlsx` with the same sheets, columns and dropdowns.
- Labels, values and dropdown options are in English, whatever language the conversation is in.
- A row is never deleted. It changes status. A finding outside the slice goes on the sheet of the
  slice that will touch it, or stays open where it was found with a note saying where it goes.

## Sheets, in order

1. **Slices**: the headline figures, then the table of slices.
2. **S0 Setup**: the steps in "Before the first slice", one row each.
3. **S1 ...**, **S2 ...**: one sheet per slice, named `S<n> <the state it moves>` (short:
   `S1 ICP inboxes`, `S3 Person`). A slow path is its own slice and has its own sheet.
4. **Contract map**: what the map in "Before the first slice" found.
5. **Rules**: the campaign's rules as agreed with the owner.

## Slices sheet

Row 1 is the title (`once-and-only-once campaign: <repository>`). Rows 3 and 4 are the headline
figures, side by side, label over value; row 5 is one line that says how they are counted. The
table of slices starts under its own title, two rows down.

| Bugs fixed | Copies merged | Overlapping tests merged | Open items |
|---|---|---|---|
| `=COUNTIFS('S1 …'!A2:A,"F*",'S1 …'!B2:B,"fix",'S1 …'!C2:C,"Done")+…` | same with `"M*"`, `"merge"` | same with `"T*"`, `"merge"` | `=SUM(D9:D)-SUM(E9:E)` |

Each figure is a formula over every slice sheet, never a typed number, so it cannot drift from
the rows. Only items in `Done` count. Lines of code are not a figure.

The table of slices:

| Column | Holds |
|---|---|
| # | `S0`, `1`, `2`, … |
| Slice (the state it moves) | "Bring a workspace up and put it down", not "the workspace service" |
| Status | dropdown: `To review` (gray), `In progress` (blue), `Done` (green) |
| Items | `=COUNTA('S1 …'!A2:A)` |
| Done | `=COUNTIF('S1 …'!C2:C,"Done")+COUNTIF('S1 …'!C2:C,"Left")` |
| Note | what decides the slice: a prerequisite, an adversarial reviewer, code no contract reaches |
| Contracts covered | the routes, RPCs, commands or tools the slice reads |

A slice is `Done` when Items equals Done and its bugs are fixed or filed.

## Slice sheets

One table per sheet, header in row 1, row 1 and column A frozen, declared as a table.

| Column | Holds |
|---|---|
| ID | prefix by kind, numbered within the slice: `P` setup step, `F` bug fixed, `M` copy in production code merged, `T` overlapping tests merged or a test gap closed, `D` delete, `L` leave |
| Verdict | dropdown: `fix` (red), `merge` (blue), `delete` (orange), `leave` (gray) |
| Status | dropdown: `To do` (gray), `Awaiting decision` (yellow), `Blocked` (orange), `Issue open` (purple), `In progress` (blue), `PR open` (teal), `Done` (green), `Left` (light gray) |
| Finding | what is wrong or duplicated, in the user's terms first, then the cause. A decision the owner made goes here with its date. For `leave`, the one sentence that says why |
| Evidence (on main) | what shows it before any change: a probe and its output, a test that fails on main (runs ×2), the grep that finds no caller, the copies listed |
| Issue | link to the issue, as `[#123](url)`. Bugs get one before the fix |
| PR | link to the PR; several when it took several |
| Closing evidence | how it was shown done: merge commit and date, fails on main ×2 and passes ×2, mutants killed/total, which probes the kept tests caught, the gate green. For a slow path, the new p50/p90 against the baseline |
| Files | `path:line` of each copy or of the code changed |

Rules for the rows:

- `Done` needs Closing evidence. `Left` needs the reason in Finding. `Awaiting decision` names
  the question in Finding.
- An ID is never reused. Findings added later take the next number.
- A setup step that turns out to be a bug gets an `F` ID, so it counts.

Example rows:

| ID | Verdict | Status | Finding | Evidence (on main) | Issue | PR | Closing evidence | Files |
|---|---|---|---|---|---|---|---|---|
| F1 | fix | Done | Skipping a post leaves it in the feed when the member commented twice: the list dedupes after filtering, the summary over all rows. | Probe on a clean DB, 2 runs: list `["b"]`, summary pending 0. | #469 | #472 | Merged (a6da5906) 2026-12-15. `feed.db.test`: fails on main ×2, passes ×2. Gate green. | `lib/comments.mjs:67` vs `:203-236` |
| M3 | merge | Done | "The card accepts actions" is written 4 times. Moving it into the UPDATE's WHERE also fixes F3 and F4. | Copies listed. | #483 | #484 | Merged (978651eb). Test fails on main ×2, passes after; mutants 19/19 killed. | `mutations.mjs:57, :104; suggested.mjs:317` |
| T1 | merge | Done | The normalize block is tested twice (8 + 8 tests of one function): one table. | Same cases in both files. | | #496 | Merged (d51fc800). 18 tests → table of 11; 8 probes, the table fails on each. | `comments.test.mjs:17-69 = posts.test.mjs:17-67` |
| D1 | delete | Done | The routes translate an error code nothing throws since 94688a4e. | grep: no producer in server, clients or tests. | | #480 | Merged (c1dd7bce). Suite green ×2. | |
| L1 | leave | Left | Two `/people` routes return the same thing: two contracts the frontend uses one per source, one implementation. | `frontend/api.ts:161` | | | | `posts.mjs:245` |
| M7 | merge | To do | Outside the slice: 25 copies of reading an error's code by hand; `getErrorCode` exists. Merge in the slice that touches each file. | grep: 25 matches. | | | | |

## Contract map sheet

| Surface | Contracts | Modules reached | Where | Note |
|---|---|---|---|---|
| HTTP API | 182 | 345 | `server/lib/routes/` (25 files) | |
| MCP tools | 36 | 212 | `tooling/mcp/src` | calls the server's code |

Under it, the code no contract reaches (workers, sweeps, start-up), with the slice that reads it.

## Rules sheet

Two columns, Rule and Detail: how progress is counted, who approves a delete a person could
notice, the PR rules (`Part of #N`, small, one theme), each verdict's bar from "Verdicts and
evidence", bugs before fixes, the prerequisites before any merge or delete, and what each step
reports when it ends.
