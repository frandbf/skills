#!/usr/bin/env node
// Captures the screen set of a running web app and measures the defects a screenshot cannot argue
// about: horizontal overflow, clipped elements, text overflowing its box, console errors, and
// (with --axe) accessibility violations.
//
// Run from the target repository, so Playwright resolves from its node_modules:
//   node capture.mjs --base-url http://localhost:3000 --screens ui-hill-climb/screens.json \
//     --out ui-hill-climb/rounds/03 [--axe] [--only id,id]
//
// screens.json:
// {
//   "viewports": {"desktop": [1440, 900], "narrow": [1024, 768], "mobile": [390, 844]},
//   "themes": ["light", "dark"],                  // emulated prefers-color-scheme
//   "storageState": "ui-hill-climb/auth.json",    // optional: a logged-in session
//   "screens": [
//     {"id": "runs-table", "path": "/runs", "viewports": ["desktop", "mobile"],
//      "steps": [{"click": "text=Filters"}, {"fill": ["#q", "failed"]}, {"press": "Enter"},
//                {"waitFor": "[data-row]"}, {"wait": 300}],
//      "fullPage": true}
//   ]
// }
// Steps: click, fill [selector, value], press, hover, waitFor (selector), wait (ms), eval (JS).
// A screen without "viewports"/"themes" gets every one defined at the top.
//
// Writes <out>/<id>.<viewport>.<theme>.png and <out>/report.json. Exit 1 when any shot failed to
// render; defects are data in the report, not a failure.

import { createRequire } from 'node:module';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { parseArgs } from 'node:util';

const { values: args } = parseArgs({
  options: {
    'base-url': { type: 'string' },
    screens: { type: 'string' },
    out: { type: 'string' },
    axe: { type: 'boolean', default: false },
    only: { type: 'string' },
  },
});
for (const k of ['base-url', 'screens', 'out']) {
  if (!args[k]) {
    console.error(`missing --${k}`);
    process.exit(2);
  }
}

const require = createRequire(path.join(process.cwd(), 'noop.js'));
function load(names) {
  for (const n of names) {
    try {
      return require(n);
    } catch {}
  }
  return null;
}
const pw = load(['playwright', '@playwright/test']);
if (!pw) {
  console.error('Playwright not found from the current directory: install it in the target repo (npm i -D playwright && npx playwright install chromium).');
  process.exit(2);
}
const AxeBuilder = args.axe ? load(['@axe-core/playwright'])?.default : null;
if (args.axe && !AxeBuilder) console.error('--axe: @axe-core/playwright not found, skipping accessibility checks');

const cfg = JSON.parse(await readFile(args.screens, 'utf8'));
const only = args.only ? new Set(args.only.split(',')) : null;
await mkdir(args.out, { recursive: true });

// Runs in the page: what overflows the viewport, its container, or its own box.
function measure() {
  const vw = document.documentElement.clientWidth;
  const label = (el) => {
    const id = el.id ? `#${el.id}` : '';
    const cls = typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
    return `${el.tagName.toLowerCase()}${id}${cls}`;
  };
  const out = { pageOverflowX: document.documentElement.scrollWidth - vw, offscreen: [], clipped: [], textOverflow: [] };
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    if (r.right > vw + 1 && cs.position !== 'fixed') {
      // Inside a horizontally scrollable ancestor is intended (wide tables).
      let p = el.parentElement, scrolls = false;
      while (p && p !== document.body) {
        const ox = getComputedStyle(p).overflowX;
        if (ox === 'auto' || ox === 'scroll') { scrolls = true; break; }
        p = p.parentElement;
      }
      if (!scrolls) out.offscreen.push({ el: label(el), right: Math.round(r.right), vw });
    }
    const hidesX = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
    const ellipsis = cs.textOverflow === 'ellipsis';
    if (hidesX && !ellipsis && el.scrollWidth > el.clientWidth + 1 && el.children.length === 0 && el.textContent.trim()) {
      out.clipped.push({ el: label(el), text: el.textContent.trim().slice(0, 60) });
    }
    if (!hidesX && el.children.length === 0 && el.textContent.trim() && el.scrollWidth > el.clientWidth + 1 && cs.display !== 'inline') {
      out.textOverflow.push({ el: label(el), text: el.textContent.trim().slice(0, 60) });
    }
  }
  for (const k of ['offscreen', 'clipped', 'textOverflow']) out[k] = out[k].slice(0, 25);
  return out;
}

async function runStep(page, step) {
  if (step.click) await page.click(step.click);
  else if (step.fill) await page.fill(step.fill[0], step.fill[1]);
  else if (step.press) await page.keyboard.press(step.press);
  else if (step.hover) await page.hover(step.hover);
  else if (step.waitFor) await page.waitForSelector(step.waitFor);
  else if (step.wait) await page.waitForTimeout(step.wait);
  else if (step.eval) await page.evaluate(step.eval);
  else throw new Error(`unknown step ${JSON.stringify(step)}`);
}

const browser = await pw.chromium.launch();
const report = { baseUrl: args['base-url'], capturedAt: new Date().toISOString(), shots: [] };
let failed = 0;

for (const screen of cfg.screens) {
  if (only && !only.has(screen.id)) continue;
  for (const vpName of screen.viewports ?? Object.keys(cfg.viewports)) {
    const [width, height] = cfg.viewports[vpName];
    for (const theme of screen.themes ?? cfg.themes ?? ['light']) {
      const file = `${screen.id}.${vpName}.${theme}.png`;
      const shot = { screen: screen.id, viewport: vpName, theme, file, consoleErrors: [] };
      const ctx = await browser.newContext({
        viewport: { width, height },
        colorScheme: theme === 'dark' ? 'dark' : 'light',
        reducedMotion: 'reduce',
        storageState: cfg.storageState,
      });
      const page = await ctx.newPage();
      page.on('console', (m) => m.type() === 'error' && shot.consoleErrors.push(m.text().slice(0, 200)));
      page.on('pageerror', (e) => shot.consoleErrors.push(String(e).slice(0, 200)));
      try {
        await page.goto(new URL(screen.path, args['base-url']).href, { waitUntil: 'networkidle' });
        for (const step of screen.steps ?? []) await runStep(page, step);
        await page.evaluate(() => document.fonts.ready);
        Object.assign(shot, await page.evaluate(measure));
        await page.screenshot({ path: path.join(args.out, file), fullPage: screen.fullPage ?? true, animations: 'disabled' });
        if (AxeBuilder) {
          const res = await new AxeBuilder({ page }).analyze();
          shot.axe = res.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }));
        }
      } catch (e) {
        shot.error = String(e).slice(0, 500);
        failed++;
      }
      await ctx.close();
      report.shots.push(shot);
      const defects = (shot.pageOverflowX > 0 ? 1 : 0) + (shot.offscreen?.length ?? 0) + (shot.clipped?.length ?? 0) + (shot.textOverflow?.length ?? 0);
      console.log(`${shot.error ? 'FAIL' : 'ok  '} ${file}${defects ? `  defects=${defects}` : ''}${shot.consoleErrors.length ? `  console=${shot.consoleErrors.length}` : ''}${shot.axe?.length ? `  axe=${shot.axe.length}` : ''}`);
    }
  }
}

await browser.close();
await writeFile(path.join(args.out, 'report.json'), JSON.stringify(report, null, 2));
process.exit(failed ? 1 : 0);
