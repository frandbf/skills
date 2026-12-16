# The campaign tracker

The campaign reports in one workbook: a spreadsheet with several sheets that the owner and the
lanes keep up to date. The first sheet lists the slices. Each slice then has its own sheet, with
one row per finding, so every item can be followed from the finding to its closing evidence.

- Make it before the first slice, link it from the campaign issue, and update it as each row
  moves. It is the report and the one place the rows live: issues and the chat summary link to
  it.
- Publish it as a Claude Sheet: create it with the Artifact tool's Sheets type and write it
  through the Claude Docs connector, after reading its `topic.sheets` and
  `topic.sheets-building` guides. Where the host has no Sheets, write an `.xlsx` with the same
  sheets, columns, formulas and dropdowns. The formulas below use whole columns (`A:A`), which
  both read the same.
- Labels, values and dropdown options are in English, whatever language the conversation is in.
- A row is never deleted. It changes status. A finding outside the slice goes on the sheet of the
  slice that will touch it, or stays open where it was found with a note saying where it goes.

## Sheets, in order

1. **Slices**: the headline figures, then the table of slices.
2. **S0 Setup**: the steps in "Before the first slice", one row each.
3. **S1 ...**, **S2 ...**: one sheet per slice, named `S<n> <the state it moves>` (short:
   `S1 Checkout`, `S3 Accounts`). A slow path is its own slice and has its own sheet.
4. **Contract map**: what the map in "Before the first slice" found.
5. **Rules**: the campaign's rules as agreed with the owner.

## Slices sheet

Row 1 is the title (`once-and-only-once campaign: <repository>`). Rows 3 and 4 hold the headline
figures in columns A to D, label over value; row 5 is one line that says how they are counted.
The table of slices starts under its own title, two rows down.

Each slice counts its own rows, and the headline only sums the table's columns. Adding a slice is
adding a row; no formula is edited. Only items in `Done` count. Lines of code are not a figure.

| | A | B | C | D |
|---|---|---|---|---|
| 3 | Bugs fixed | Copies merged | Overlapping tests merged | Open items |
| 4 | `=SUM(H:H)` | `=SUM(I:I)` | `=SUM(J:J)` | `=SUM(F:F)-SUM(G:G)` |

The table of slices, in this column order so the headline in A to D never sums itself:

| Column | Holds |
|---|---|
| A: # | `S0`, `1`, `2`, … |
| B: Slice (the state it moves) | "Bring a workspace up and put it down", not "the workspace service" |
| C: Status | dropdown: `To review` (gray), `In progress` (blue), `Done` (green) |
| D: Note | what decides the slice: a prerequisite, an adversarial reviewer, code no contract reaches |
| E: Contracts covered | the routes, RPCs, commands or tools the slice reads |
| F: Items | `=COUNTA('S1 …'!A:A)-1` |
| G: Closed | `=COUNTIF('S1 …'!D:D,"Done")+COUNTIF('S1 …'!D:D,"Left")` |
| H: Bugs fixed | `=COUNTIFS('S1 …'!B:B,"code",'S1 …'!C:C,"fix",'S1 …'!D:D,"Done")` |
| I: Copies merged | `=COUNTIFS('S1 …'!B:B,"code",'S1 …'!C:C,"merge",'S1 …'!D:D,"Done")` |
| J: Tests merged | `=COUNTIFS('S1 …'!B:B,"tests",'S1 …'!C:C,"merge",'S1 …'!D:D,"Done")` |

A slice is `Done` when Items equals Closed and its bugs are fixed or filed.

## Slice sheets

One table per sheet, header in row 1, column A frozen, declared as a table.

| Column | Holds |
|---|---|
| A: ID | `1`, `2`, … numbered within the slice, never reused; findings added later take the next number |
| B: Kind | dropdown: `setup`, `code`, `tests` |
| C: Verdict | dropdown: `fix` (red), `merge` (blue), `delete` (orange), `leave` (gray); empty on a setup step |
| D: Status | dropdown: `To do` (gray), `Awaiting decision` (yellow), `Blocked` (orange), `Issue open` (purple), `In progress` (blue), `PR open` (teal), `Done` (green), `Left` (light gray) |
| E: Finding | what is wrong or duplicated, in the user's terms first, then the cause. A decision the owner made goes here with its date. For `leave`, the one sentence that says why |
| F: Evidence (on main) | what shows it before any change: a probe and its output, a test that fails on main (runs ×2), the grep that finds no caller, the copies listed |
| G: Issue | link to the issue, as `[#123](url)`. Bugs get one before the fix |
| H: PR | link to the PR; several when it took several |
| I: Closing evidence | how it was shown done: merge commit and date, fails on main ×2 and passes ×2, mutants killed/total, which probes the kept tests caught, the gate green. For a slow path, the new p50/p90 against the baseline |
| J: Files | `path:line` of each copy or of the code changed |

Kind says where the change lands and Verdict what is done, so a finding whose verdict changes keeps
its ID. A bug is `code` + `fix`; a test gap closed with no bug behind it is `tests` + `fix`.

Rules for the rows:

- `Done` needs Closing evidence. `Left` needs the reason in Finding. `Awaiting decision` names
  the question in Finding.
- A setup step that turns out to be a bug becomes `code` + `fix`, so it counts.

Example rows:

| ID | Kind | Verdict | Status | Finding | Evidence (on main) | Issue | PR | Closing evidence | Files |
|---|---|---|---|---|---|---|---|---|---|
| 1 | code | fix | Done | A cancelled order stays in the list when it has two payments: the list dedupes after filtering, the total over all rows. | Probe on a clean DB, 2 runs: list `["b"]`, total pending 0. | #41 | #43 | Merged (`<sha>`) `<date>`. `orders.db.test`: fails on main ×2, passes ×2. Gate green. | `lib/orders.mjs:67` vs `:203-236` |
| 2 | code | merge | Done | "The order can still be edited" is written 4 times. Moving it into the UPDATE's WHERE also fixes 1. | Copies listed. | #47 | #48 | Merged (`<sha>`). Test fails on main ×2, passes after; mutants 19/19 killed. | `mutations.mjs:57, :104; refunds.mjs:317` |
| 3 | tests | merge | Done | The normalize block is tested twice (8 + 8 tests of one function): one table. | Same cases in both files. | | #52 | Merged (`<sha>`). 18 tests → table of 11; 8 probes, the table fails on each. | `orders.test.mjs:17-69 = carts.test.mjs:17-67` |
| 4 | code | delete | Done | The routes translate an error code nothing throws any more. | grep: no producer in server, clients or tests. | | #50 | Merged (`<sha>`). Suite green ×2. | |
| 5 | code | leave | Left | Two `/customers` routes return the same thing: two contracts the frontend uses one per source, one implementation. | `frontend/api.ts:161` | | | | `customers.mjs:245` |
| 6 | code | merge | To do | Outside the slice: 25 copies of reading an error's code by hand; `getErrorCode` exists. Merge in the slice that touches each file. | grep: 25 matches. | | | | |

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
