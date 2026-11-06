# The council

Three read-only reviewers judge the same images with the same rubric, without seeing each other.
This file is what each one is given, how to call each host, and how the answers are recorded.

## Preparing a round

1. Build `ui-hill-climb/rounds/NN/council/` with copies of the images the reviewers will see,
   renamed to opaque ids (`s01-a.png`, `s01-b.png`, …). Keep the mapping in
   `ui-hill-climb/rounds/NN/council-key.json`, which reviewers never get.
2. For each screen, a pair: the baseline (round 00) and the candidate, sides chosen at random per
   screen and per reviewer.
3. A control: round 00's images of 3–4 screens, under fresh ids, to be scored absolutely. Their
   true change is zero.
4. The reference images, named by product (`ref-<product>-<screen>.png`). References are not
   blind: they are the bar.

Images per reviewer call: keep under ~20. With a large screen set, split the screens into batches
and send every batch to every reviewer.

## Rubric

Each category 1–10, where 10 is the best reference product in the set, not perfection:

1. `hierarchy` — what matters most is seen first, on every screen.
2. `typography` — scale, weights, line length, legibility of data and identifiers.
3. `spacing` — a consistent scale, alignment to a grid, no orphaned gaps.
4. `color` — semantic roles, contrast, restraint; status colors mean one thing.
5. `consistency` — the same thing looks and behaves the same everywhere.
6. `density` — information per screen fit for the audience; neither cramped nor padded.
7. `usability` — navigation, discoverability, affordances, state feedback.
8. `polish` — edges, states, icons, details a careful team would fix.
9. `responsive` — narrow and mobile layouts are designed, not merely squeezed.
10. `identity` — feels purpose-built for this product and audience, not a generic template.

## Reviewer prompt

Send the same text to every reviewer, filling the bracketed parts:

```
You are reviewing the UI of a real product. You cannot and must not modify any file.

Product: [one paragraph: what it is, who uses it, the top workflows]
Direction constraints: [the product direction file, if any]

Attached:
- Reference products in the same category (ref-*.png): the bar for a 10.
- Pairs of the same screen in two versions (sNN-a.png, sNN-b.png), in no particular order.
- Single screens (cNN.png) to score on their own.

Tasks:
1. For each pair, say which version is better for this product and audience, or "tie", and the
   single most important reason.
2. For the version you preferred overall, and for each cNN set, score each rubric category 1-10.
   [rubric]
3. List concrete findings: screen id, location on the screen, the problem, and the fix. Prefer
   structural problems over cosmetic ones. No generic advice.

Judge only what is visible. Do not assume either version is newer. Answer with JSON matching the
attached schema and nothing else.
```

Do not include: previous scores, other reviewers' answers, which version is new, the target score,
or the lead agent's opinion. Each of these anchors the reviewer.

## Invoking reviewers

Use whichever of these the host has; prefer different model families.

The structured answer is `review.schema.json` without its `$schema` line: Claude's and
Antigravity's `--json-schema` refuse the draft 2020-12 meta-schema reference. Write it once:

```
grep -v '"\$schema"' "$SKILL_DIR"/references/review.schema.json > ui-hill-climb/review.schema.json
SCHEMA=$(realpath ui-hill-climb/review.schema.json)
```

**Codex CLI** (read-only sandbox, images attached, structured output). The prompt goes on stdin:
`-i` takes every argument after it, and a prompt given as the last argument is read as one more
image.

```
codex exec -s read-only --skip-git-repo-check --ephemeral \
  --output-schema "$SCHEMA" \
  -o ui-hill-climb/rounds/NN/review-codex.json \
  -i council/s01-a.png -i council/s01-b.png ... \
  < ui-hill-climb/rounds/NN/prompt.md
```

**Claude Code CLI** (no write tools, structured output in the result's `structured_output`). Run it
from the council directory, so the images are files it may read:

```
cd ui-hill-climb/rounds/NN/council && claude -p --model sonnet --tools Read \
  --permission-mode default --json-schema "$(cat "$SCHEMA")" --output-format json \
  "$(cat ../prompt.md)
Images: read every one of these files in the current directory: $(ls | tr '\n' ' ')" \
  < /dev/null > ../review-claude.json
```

**Antigravity CLI** (`agy`), for a Gemini model: plan mode and the sandbox, so it edits nothing,
and headless mode denies any command it tries (`denied_actions` in the answer), which is what a
reviewer should get. Name the model (`agy models` lists them) and tell it to look at the images with
its file viewer: asked to read a file without that, it reaches for a command, is denied, and
answers nothing. The answer is in `structured_output`.

```
cd ui-hill-climb/rounds/NN/council && agy -p "$(cat ../prompt.md)
Images: look at each of these files with your file viewing tool, and run no command:
$(for f in *.png; do printf '%s ' "$(pwd)/$f"; done)" \
  --model gemini-3.8-flash-high --mode plan --sandbox \
  --output-format json --json-schema "$SCHEMA" < /dev/null > ../review-gemini.json
```

**A subagent of the current host**, with only read access and a different model than the lead
when the host allows choosing one. Give it the prompt and the image paths; take its JSON back.

Each of these writes its own answer: un-blind and record from `structured_output` where the answer
has one (Claude, Antigravity), else the file itself (Codex).

Run reviewers in parallel; none sees another's output. If a reviewer's answer does not parse
against the schema, retry it once with the parse error, then drop it for the round and say so.

## Recording

After un-blinding with `council-key.json`, append one line per reviewer to
`ui-hill-climb/ledger.jsonl`, matching [review.schema.json](review.schema.json) plus:

```
{"round": 3, "reviewer": "codex/gpt-5.5", "kind": "full",
 "scores": {...candidate...}, "control": {...round 00 images, rescored...},
 "pairs": [{"screen": "runs-table", "winner": "candidate|baseline|tie", "reason": "..."}],
 "findings": [...]}
```

`kind` is `full` for a council round and `single` for a one-reviewer round. Round 0's two baseline
passes are rounds `0` with `scores` being the baseline's; the second pass's `control` equals its
`scores` and gives the first noise measure.
