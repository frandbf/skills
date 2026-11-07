#!/usr/bin/env node
// Builds the before/after page a PR carries: every shot two captures share, side by side, grouped
// by screen, with each reviewer's pairwise verdict on it from the ledger. A reader of the PR sees
// the change as pictures, and can open one at full size and flip it between the two versions in
// place, which shows a change as movement where two images beside each other hide it.
//
//   node compare.mjs --before ui-hill-climb/rounds/00 --after ui-hill-climb/rounds/07 \
//     --out ui-hill-climb/compare [--ledger ui-hill-climb/ledger.jsonl --round 7] \
//     [--title "Checkout, before and after"] [--note "..."] [--screens runs-table,settings]
//
// Both directories are capture.mjs output (<screen>.<viewport>.<theme>.png). Every shot both have
// is shown - the screen set's unchanged screens are the evidence nothing regressed - unless
// --screens names the screens to keep. Bytes are no test of a change: a timestamp or live data
// differs on every capture. Writes <out>/index.html, <out>/data.json, <out>/{before,after}/*.png
// and <out>/files.json - a static page with no dependency, to publish as a whole (the Artifact
// tool's `files`, or any static host).
import fs from 'node:fs'
import path from 'node:path'
import { parseArgs } from 'node:util'

const { values: a } = parseArgs({
  options: {
    before: { type: 'string' },
    after: { type: 'string' },
    out: { type: 'string' },
    ledger: { type: 'string' },
    round: { type: 'string' },
    title: { type: 'string', default: 'Before and after' },
    note: { type: 'string', default: '' },
    screens: { type: 'string' },
  },
})
for (const k of ['before', 'after', 'out']) {
  if (!a[k]) {
    console.error(`--${k} is required`)
    process.exit(2)
  }
}

const only = a.screens ? new Set(a.screens.split(',').map((s) => s.trim())) : null
// A PNG's width and height are the IHDR chunk's first two words.
const dims = (f) => {
  const b = fs.readFileSync(f)
  return [b.readUInt32BE(16), b.readUInt32BE(20)]
}

const shots = fs
  .readdirSync(a.after)
  .filter((f) => f.endsWith('.png') && fs.existsSync(path.join(a.before, f)))
  .map((f) => f.slice(0, -4))
  .filter((s) => !only || only.has(s.split('.')[0]))
  .sort()
if (shots.length === 0) {
  console.error('the two captures share no shot (of the screens asked for): nothing to compare')
  process.exit(1)
}

// Verdicts from the ledger's pairs for the round, keyed by what the pair named: a whole shot
// (screen.viewport.theme) or a screen, which then stands for each of its shots.
const verdicts = {}
let summary = []
if (a.ledger && a.round !== undefined) {
  const round = Number(a.round)
  const lines = fs
    .readFileSync(a.ledger, 'utf8')
    .split('\n')
    .filter(Boolean)
    .map((l) => JSON.parse(l))
    .filter((r) => r.round === round && Array.isArray(r.pairs) && r.pairs.length > 0)
  for (const r of lines) {
    const wins = { candidate: 0, baseline: 0, tie: 0 }
    for (const p of r.pairs) {
      ;(verdicts[p.screen] ??= []).push({ who: r.reviewer, winner: p.winner, reason: p.reason ?? '' })
      wins[p.winner] = (wins[p.winner] ?? 0) + 1
    }
    summary.push(`${r.reviewer} ${wins.candidate}-${wins.baseline}${wins.tie ? `, ${wins.tie} tied` : ''}`)
  }
}

fs.mkdirSync(path.join(a.out, 'before'), { recursive: true })
fs.mkdirSync(path.join(a.out, 'after'), { recursive: true })
const data = { title: a.title, note: a.note, summary, screens: {}, verdicts }
for (const s of shots) {
  for (const w of ['before', 'after']) {
    fs.copyFileSync(path.join(a[w], `${s}.png`), path.join(a.out, w, `${s}.png`))
  }
  const [screen, viewport, theme] = s.split('.')
  ;(data.screens[screen] ??= []).push({
    shot: s,
    viewport,
    theme,
    before: dims(path.join(a.before, `${s}.png`)),
    after: dims(path.join(a.after, `${s}.png`)),
  })
}
fs.writeFileSync(path.join(a.out, 'data.json'), JSON.stringify(data))

const esc = (t) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
fs.writeFileSync(
  path.join(a.out, 'index.html'),
  page().replace('{{TITLE}}', esc(a.title)).replaceAll('{{H1}}', esc(a.title)),
)
const files = Object.fromEntries(
  ['index.html', 'data.json', ...shots.flatMap((s) => [`before/${s}.png`, `after/${s}.png`])].map((f) => [f, f]),
)
fs.writeFileSync(path.join(a.out, 'files.json'), JSON.stringify(files, null, 1))
console.log(`${shots.length} shots across ${Object.keys(data.screens).length} screens -> ${a.out}/index.html`)
console.log(`publish ${a.out}/index.html with ${a.out}/files.json (minus index.html) as its files`)

// The page: tokens for both themes, a sticky bar to jump between screens and pick a theme, and a
// full-size viewer that flips one shot between versions.
function page() {
  return `<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{{TITLE}}</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
:root {
  --bg: #f7f8fa; --surface: #ffffff; --fg: #16202c; --muted: #5b6878; --line: #d9dee5;
  --accent: #1f5f8b; --good: #1d7a46; --bad: #b3362f; --tie: #6b7280; --scrim: #0c121a;
  --sans: system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0f141a; --surface: #161d25; --fg: #e3e8ee; --muted: #93a0ae; --line: #2a3440;
    --accent: #6fb3e0; --good: #4cc27f; --bad: #f07a72; --tie: #9aa3ad; --scrim: #06090d;
    color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #0f141a; --surface: #161d25; --fg: #e3e8ee; --muted: #93a0ae; --line: #2a3440;
  --accent: #6fb3e0; --good: #4cc27f; --bad: #f07a72; --tie: #9aa3ad; --scrim: #06090d;
  color-scheme: dark;
}
body {
  background: var(--bg); color: var(--fg); font-family: var(--sans); font-size: 15px; line-height: 1.5;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px));
}
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--bg); }
.wrap { max-width: 1400px; margin: 0 auto; padding-block: 32px 64px; }
h1 { font-size: 26px; font-weight: 600; margin: 0 0 6px; text-wrap: balance; }
.note { margin: 0; color: var(--muted); max-width: 75ch; }
.figures { font-family: var(--mono); font-size: 13px; color: var(--muted); margin-top: 12px; }
.bar {
  position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5; background: var(--bg);
  border-bottom: 1px solid var(--line); margin-top: 24px; padding-block: 10px;
  display: flex; flex-wrap: wrap; gap: 8px 20px; align-items: center;
}
.bar nav { display: flex; flex-wrap: wrap; gap: 4px 14px; min-width: 0; flex: 1 1 400px; }
.bar nav a { color: var(--muted); text-decoration: none; font-size: 14px; font-family: var(--mono); }
.bar nav a:hover, .bar nav a:focus-visible { color: var(--accent); }
.seg { display: inline-flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.seg button { font: inherit; font-size: 13px; padding: 4px 12px; border: 0; background: var(--surface); color: var(--muted); cursor: pointer; }
.seg button + button { border-left: 1px solid var(--line); }
.seg button[aria-pressed="true"] { background: var(--fg); color: var(--bg); }
button:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
section { padding-top: 36px; scroll-margin-top: 64px; }
h2 { font-size: 18px; font-weight: 600; margin: 0; font-family: var(--mono); }
.verdicts { display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 10px 0 0; padding: 0; list-style: none; font-size: 13px; }
.verdicts li { display: inline-flex; align-items: center; }
.verdicts details[open] { flex-basis: 100%; }
.verdicts summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 6px; }
.verdicts summary::-webkit-details-marker { display: none; }
.verdicts p { margin: 4px 0 6px 14px; color: var(--muted); max-width: 90ch; }
.mark { width: 8px; height: 8px; flex: none; }
.mark.after { background: var(--good); border-radius: 50%; }
.mark.before { background: var(--bad); }
.mark.tie { border: 2px solid var(--tie); border-radius: 50%; }
.variant { margin-top: 18px; }
h3 { font-family: var(--mono); font-size: 12px; font-weight: 500; color: var(--muted); letter-spacing: 0.04em; text-transform: uppercase; margin: 0 0 8px; }
.pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; }
.pair.narrow { grid-template-columns: repeat(2, minmax(0, 360px)); }
figure { margin: 0; min-width: 0; }
figcaption { font-size: 13px; color: var(--muted); margin-bottom: 6px; font-weight: 600; }
.shot { display: block; width: 100%; padding: 0; border: 1px solid var(--line); background: var(--surface); cursor: zoom-in; border-radius: 4px; overflow: hidden; }
.shot img { display: block; width: 100%; height: auto; max-width: 100%; }
.empty { color: var(--muted); font-size: 13px; }
@media (max-width: 720px) { .pair, .pair.narrow { grid-template-columns: minmax(0, 1fr); } }
/* Opaque: the page behind showed through the viewer's own bar. */
.viewer { position: fixed; inset: 0; z-index: 20; background: var(--scrim); display: flex; flex-direction: column; }
.viewer[hidden] { display: none !important; }
.viewer .top {
  display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; color: #e3e8ee;
  padding: calc(10px + env(safe-area-inset-top, 0px)) max(16px, env(safe-area-inset-right, 0px)) 10px max(16px, env(safe-area-inset-left, 0px));
}
.viewer .name { font-family: var(--mono); font-size: 13px; flex: 1 1 200px; min-width: 0; }
.viewer .seg, .viewer .seg button + button { border-color: #33404e; }
.viewer .seg button { background: #1d2631; color: #b9c3ce; }
.viewer .seg button[aria-pressed="true"] { background: #e3e8ee; color: #0f141a; }
.viewer .close { font: inherit; font-size: 13px; background: none; border: 1px solid #33404e; color: #e3e8ee; border-radius: 6px; padding: 4px 12px; cursor: pointer; }
.viewer .hint { font-size: 12px; color: #93a0ae; }
.viewer .stage { flex: 1; overflow: auto; padding: 0 max(16px, env(safe-area-inset-right, 0px)) calc(16px + env(safe-area-inset-bottom, 0px)) max(16px, env(safe-area-inset-left, 0px)); }
.viewer .stage img { display: block; margin: 0 auto; max-width: none; }
@media (max-width: 720px) { .viewer .stage img { max-width: 100%; } }
</style>
<div class="wrap">
  <header><h1>{{H1}}</h1><p class="note" id="note"></p><p class="figures" id="figures"></p></header>
  <div class="bar">
    <nav id="nav" aria-label="Screens"></nav>
    <div class="seg" role="group" aria-label="Theme of the screenshots" id="themes"></div>
  </div>
  <main id="screens"></main>
</div>
<div class="viewer" id="viewer" hidden role="dialog" aria-modal="true" aria-label="Screenshot at full size">
  <div class="top">
    <span class="name" id="v-name"></span>
    <div class="seg" role="group" aria-label="Version">
      <button type="button" id="v-before" aria-pressed="false">Before</button>
      <button type="button" id="v-after" aria-pressed="true">After</button>
    </div>
    <span class="hint">Space flips · Esc closes</span>
    <button type="button" class="close" id="v-close">Close</button>
  </div>
  <div class="stage" id="v-stage"><img id="v-img" alt=""></div>
</div>
<script>
let data, theme
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag)
  for (const [k, v] of Object.entries(attrs)) k === "text" ? (n.textContent = v) : k === "class" ? (n.className = v) : n.setAttribute(k, v)
  for (const k of kids) if (k) n.append(k)
  return n
}
function verdictList(key) {
  const vs = data.verdicts[key]
  if (!vs) return null
  const ul = el("ul", { class: "verdicts", "aria-label": "Reviewers' verdicts" })
  for (const v of vs) {
    const word = v.winner === "candidate" ? "after" : v.winner === "baseline" ? "before" : "tie"
    ul.append(el("li", {}, el("details", {},
      el("summary", {}, el("span", { class: "mark " + word, "aria-hidden": "true" }), v.who + ": " + (word === "tie" ? "tie" : "prefers " + word)),
      v.reason ? el("p", { text: v.reason }) : null)))
  }
  return ul
}
function shot(which, s) {
  const img = el("img", { src: which + "/" + s.shot + ".png", alt: s.shot + ", " + which, loading: "lazy", width: s[which][0], height: s[which][1] })
  const b = el("button", { type: "button", class: "shot", "aria-label": "Open " + s.shot + ", " + which + ", at full size" }, img)
  b.addEventListener("click", () => openViewer(s.shot, which))
  return b
}
function render() {
  const main = document.getElementById("screens")
  main.replaceChildren()
  for (const [screen, list] of Object.entries(data.screens)) {
    const sec = el("section", { id: screen }, el("h2", { text: screen }))
    const general = verdictList(screen)
    if (general) sec.append(general)
    const mine = list.filter((s) => !theme || s.theme === theme)
    if (mine.length === 0) sec.append(el("p", { class: "empty", text: "Nothing changed here in this theme." }))
    for (const s of mine) {
      const narrow = s.after[0] < 700
      sec.append(el("div", { class: "variant" },
        el("h3", { text: s.viewport + " · " + s.theme }),
        verdictList(s.shot),
        el("div", { class: "pair" + (narrow ? " narrow" : "") },
          el("figure", {}, el("figcaption", { text: "Before" }), shot("before", s)),
          el("figure", {}, el("figcaption", { text: "After" }), shot("after", s)))))
    }
    main.append(sec)
  }
}
function setTheme(t) {
  theme = t
  for (const b of document.querySelectorAll("#themes button")) b.setAttribute("aria-pressed", String(b.dataset.theme === t))
  render()
}
const viewer = document.getElementById("viewer")
const cur = { name: "", which: "after" }
let opener = null
function show(which) {
  cur.which = which
  const img = document.getElementById("v-img")
  img.src = which + "/" + cur.name + ".png"
  img.alt = cur.name + ", " + which
  document.getElementById("v-before").setAttribute("aria-pressed", String(which === "before"))
  document.getElementById("v-after").setAttribute("aria-pressed", String(which === "after"))
}
function openViewer(name, which) {
  opener = document.activeElement
  cur.name = name
  document.getElementById("v-name").textContent = name
  for (const w of ["before", "after"]) new Image().src = w + "/" + name + ".png"
  show(which)
  viewer.hidden = false
  document.getElementById("v-stage").scrollTop = 0
  document.getElementById("v-" + which).focus()
}
function closeViewer() { viewer.hidden = true; opener?.focus?.() }
document.getElementById("v-before").addEventListener("click", () => show("before"))
document.getElementById("v-after").addEventListener("click", () => show("after"))
document.getElementById("v-close").addEventListener("click", closeViewer)
document.addEventListener("keydown", (e) => {
  if (viewer.hidden) return
  if (e.key === "Escape") closeViewer()
  else if (e.key === " " || e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); show(cur.which === "after" ? "before" : "after") }
})
fetch("data.json").then((r) => r.json()).then((d) => {
  data = d
  document.getElementById("note").textContent = d.note
  document.getElementById("figures").textContent = d.summary.length ? "Pairwise, after vs before: " + d.summary.join(" · ") : ""
  const nav = document.getElementById("nav")
  for (const s of Object.keys(d.screens)) nav.append(el("a", { href: "#" + s, text: s }))
  const themes = [...new Set(Object.values(d.screens).flat().map((s) => s.theme))].sort()
  const seg = document.getElementById("themes")
  for (const t of themes) {
    const b = el("button", { type: "button", "aria-pressed": "false", text: t })
    b.dataset.theme = t
    b.addEventListener("click", () => setTheme(t))
    seg.append(b)
  }
  if (themes.length < 2) seg.hidden = true
  setTheme(themes.includes("light") ? "light" : themes[0])
}).catch(() => {
  document.getElementById("screens").replaceChildren(el("p", { class: "empty", text: "The list of screenshots did not load. Reload the page." }))
})
</script>
`
}
