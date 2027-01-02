// Drives tools/map_painter.html in a headless browser for tests/test_painter.py.
//
//   node tests/painter_browser.js file:///.../tools/map_painter.html < scenes.json > seen.json
//
// scenes.json is {"scene name": [step, ...]}. Every scene gets a fresh page with nothing stored.
// A step is a list: what to do (one of STEPS below), then its arguments. The answer holds, for
// every scene, what each step saw and what the page complained about:
//   {"scene name": {"saw": [...], "errors": [...]}}
// Exit 0: done. Exit 3: no Playwright or no browser on this machine (the test is then skipped).
let pw;
try { pw = require('playwright'); } catch (e) { process.exit(3); }

// The middle of the cell (x, y) of the map, in the window. The page says how many cells the
// canvas holds (data-w, data-h); the rest is where the canvas is.
async function at(page, x, y) {
  return page.evaluate(([x, y]) => {
    const c = document.getElementById('map');
    let r = c.getBoundingClientRect();
    const cw = r.width / +c.dataset.w, ch = r.height / +c.dataset.h;
    window.scrollTo(0, Math.max(0, window.scrollY + r.top + (y + 0.5) * ch - window.innerHeight / 2));
    r = c.getBoundingClientRect();
    return { x: r.left + (x + 0.5) * cw, y: r.top + (y + 0.5) * ch };
  }, [x, y]);
}

const STEPS = {
  async click(page, sel) { await page.click(sel); },
  async fill(page, sel, text) { await page.fill(sel, text); },           // type into a field or a text box
  async choose(page, sel, value) { await page.selectOption(sel, value); },
  async file(page, sel, path) { await page.setInputFiles(sel, path); },
  async value(page, sel) { return page.inputValue(sel); },
  async text(page, sel) { return (await page.textContent(sel)).trim(); },
  async attr(page, sel, name) { return page.getAttribute(sel, name); },
  async count(page, sel) { return page.locator(sel).count(); },
  async options(page, sel) { return page.locator(sel + ' option').allTextContents(); },
  async selected(page, sel) {                                             // the text selected in a text box
    return page.$eval(sel, (t) => t.value.slice(t.selectionStart, t.selectionEnd));
  },
  async cell(page, x, y, button) {        // a click on a cell; button: "right" or "middle" for those
    const p = await at(page, x, y);
    await page.mouse.click(p.x, p.y, { button: button || 'left' });
  },
  async hover(page, x, y) { const p = await at(page, x, y); await page.mouse.move(p.x, p.y); },
  async drag(page, x0, y0, x1, y1) {
    const a = await at(page, x0, y0);
    await page.mouse.move(a.x, a.y);
    await page.mouse.down();
    const b = await at(page, x1, y1);
    await page.mouse.move(b.x, b.y, { steps: 12 });
    await page.mouse.up();
  },
  async pixel(page, x, y, dx, dy) {       // the colour the map shows at pixel (dx, dy) of a cell's 16x16
    return page.evaluate(([x, y, dx, dy]) => {
      const c = document.getElementById('map');
      const k = c.width / +c.dataset.w / 16;
      const d = c.getContext('2d').getImageData(Math.floor((x * 16 + dx + 0.5) * k),
        Math.floor((y * 16 + dy + 0.5) * k), 1, 1).data;
      return '#' + [d[0], d[1], d[2]].map((v) => v.toString(16).padStart(2, '0')).join('');
    }, [x, y, dx, dy]);
  },
  async keys(page, k) { await page.keyboard.press(k); },
  async type(page, text) { await page.keyboard.type(text); },
  async download(page, sel) {             // press a button that saves a file: -> [its name, its text]
    const [d] = await Promise.all([page.waitForEvent('download'), page.click(sel)]);
    return [d.suggestedFilename(), require('fs').readFileSync(await d.path(), 'latin1')];
  },
  async clipboard(page) { return page.evaluate(() => navigator.clipboard.readText()); },
  async reload(page) { await page.reload(); },
};

(async () => {
  let scenes = '';
  for await (const chunk of process.stdin) scenes += chunk;
  scenes = JSON.parse(scenes);
  let browser;
  try { browser = await pw.chromium.launch(); } catch (e) { process.exit(3); }
  const out = {};
  for (const name of Object.keys(scenes)) {
    const context = await browser.newContext({ viewport: { width: 1500, height: 1100 },
      permissions: ['clipboard-read', 'clipboard-write'] });
    const page = await context.newPage();
    page.setDefaultTimeout(4000);                 // a control that isn't there fails its scene fast
    const errors = [];
    page.on('pageerror', (e) => errors.push(String(e)));
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('dialog', (d) => { errors.push('dialog: ' + d.message()); d.dismiss(); });
    const saw = [];
    try {
      await page.goto(process.argv[2]);
      for (const [what, ...args] of scenes[name]) {
        if (!STEPS[what]) throw new Error('no step ' + what);
        const v = await STEPS[what](page, ...args);
        saw.push(v === undefined ? null : v);
      }
    } catch (e) {
      errors.push('step ' + saw.length + ' ' + JSON.stringify(scenes[name][saw.length] || null) + ': ' +
        String(e).split('\n')[0]);
    }
    out[name] = { saw, errors };
    await context.close();
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
