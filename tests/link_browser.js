// Two phones with the pocket server's page, for tests/test_link_page.py.
//
//   node tests/link_browser.js http://127.0.0.1:<port>/ SCENE  -> what the phones saw, as JSON
//
// The page's clock runs fast (Playwright's fake timers), the server's doesn't. Exit 0: done. Exit 3:
// no Playwright or no browser on this machine (the test is then skipped).
let pw;
try { pw = require('playwright'); } catch (e) { process.exit(3); }

const errors = [];
async function phone(browser, url, viewport = { width: 390, height: 664 }, before = () => {}) {
  const ctx = await browser.newContext({ viewport, hasTouch: true, isMobile: true });
  const p = await ctx.newPage();
  await p.addInitScript(before);
  p.on('pageerror', (e) => errors.push(e.message));
  await p.clock.install();
  await p.goto(url);
  return p;
}
const said = (p) => p.locator('#box .sr').textContent({ timeout: 100 }).catch(() => '');
const until = async (p, ok, what, others = []) => {     // let the page's time pass until ok(p) holds
  for (let i = 0; i < 1500; i++) {
    if (await ok(p)) return;
    for (const q of [p, ...others]) await q.clock.runFor(200);
    await new Promise((r) => setTimeout(r, 8));
  }
  throw new Error('never happened: ' + what + ' (the page says: ' + await said(p) + ')');
};
const key = (p, name) => p.getByRole('button', { name, exact: false }).first();
const ready = (name) => async (p) => (await key(p, name).count()) > 0 && key(p, name).isEnabled();
const says = (text) => async (p) => (await said(p)).includes(text);
async function pick(p, names) {
  await until(p, async () => (await p.locator('.mon').count()) > 0, 'the critters to pick from');
  for (const n of names) await key(p, n + ',').tap();
}
const names = (p) => p.locator('.plate .nm .sr').allTextContents();
const over = async (p) => /You win!|wins\.|left standing/.test(await said(p));
// the line: every request goes through on(what it asks for, how to pass it on, how to lose it)
const line = (p, on) => p.route('**/*', (r) => {
  if (r.request().method() !== 'POST') return r.continue();
  return on(JSON.parse(r.request().postData()).op, () => r.continue(), () => r.abort());
});
const later = async (p, n = 20) => { for (let i = 0; i < n; i++) { await p.clock.runFor(200); await new Promise((r) => setTimeout(r, 8)); } };
const twice = (p, name) => p.evaluate((n) => {          // a finger that trembles: both taps are for the same key
  const k = [...document.querySelectorAll('button')].filter((x) => x.querySelector('.sr').textContent === n).pop();
  k.click();
  k.click();
}, name);

const SCENES = {
  // two phones find each other and fight it out
  async match(b, url) {
    const a = await phone(b, url), z = await phone(b, url);
    await pick(a, ['Burrowl', 'Gilla', 'Tinker']);
    const dimmed = await key(a, 'Yipper,').isDisabled();
    await key(a, 'Fight someone').tap();
    await until(a, says('Waiting for another player'), 'waiting');
    await pick(z, ['Plodshell']);
    await key(z, 'Fight someone').tap();
    let turns = 0, swaps = 0;
    const phones = [a, z];
    for (let i = 0; i < 6000 && !((await over(a)) && (await over(z))); i++) {
      for (const p of phones) {
        await p.clock.runFor(200);
        if (await says('Who goes out next')(p)) {
          const k = p.locator('.bench:not(:disabled)').first();
          if (await k.count()) { await k.tap(); swaps++; }
        } else if (await says('Orders for')(p)) {
          if (p === a && turns % 3 === 1 && await ready('Aim: Legs')(p)) await key(p, 'Aim: Legs').tap();
          const k = p.locator('.row').nth(1).locator('button:not(:disabled)');
          const n = await k.count();
          if (n) { await k.nth(turns % n).tap(); turns++; }
        }
      }
      await new Promise((r) => setTimeout(r, 8));
    }
    return { dimmed, turns, swaps, ends: [await said(a), await said(z)], keys: await a.locator('#deck button .sr').allTextContents() };
  },

  // a page that is loaded again goes back to its match, and one that waits keeps its picks
  async reload(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Yipper', 'Rattler']);
    await key(a, 'Practice').tap();
    await until(a, says('Orders for'), 'orders');
    await a.locator('.row').nth(1).locator('button').first().tap();
    await until(a, async (p) => !(await says('Orders for')(p)), 'the turn');
    await until(a, async (p) => (await says('Orders for')(p)) || (await says('Who goes')(p)) || (await over(p)), 'next orders');
    const was = [await names(a), await a.locator('.num .sr').textContent()];
    await a.reload();
    await until(a, async (p) => (await says('Orders for')(p)) || (await says('Who goes')(p)), 'the match again');
    const is = [await names(a), await a.locator('.num .sr').textContent()];
    await key(a, 'Give up').tap();
    await key(a, 'Give up').tap();
    await until(a, says('Pick up to three'), 'the critters');
    return { was, is, picked: await a.locator('.mon[aria-pressed=true] > .sr').allTextContents() };
  },

  // the keys stay the same ones while nothing happens: a slow tap is not lost to a poll
  async steady(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Hornback']);
    await key(a, 'Practice').tap();
    await until(a, says('Orders for'), 'orders');
    await a.evaluate(() => { window.first = document.querySelectorAll('#deck button')[4]; });
    for (let i = 0; i < 40; i++) { await a.clock.runFor(200); await new Promise((r) => setTimeout(r, 8)); }
    const same = await a.evaluate(() => window.first.isConnected);
    // every status that the game knows shows beside the name, instead of the level
    const ails = await a.evaluate(() => Object.keys(G.st).map((k) => { seat[0].st = k; plate(0); return document.querySelector('#plate0 .lv .sr').textContent; }));
    await key(a, 'Aim: Head').tap();
    const why = await said(a);
    await key(a, 'Give up').tap();
    for (let i = 0; i < 20; i++) { await a.clock.runFor(200); await new Promise((r) => setTimeout(r, 8)); }
    const asked = await ready('Fight on')(a);
    await key(a, 'Fight on').tap();
    return { same, ails, why, asked, back: await ready('Aim: Body')(a) };
  },

  // a server that is gone, and one that is back but knows nothing of the match
  async lost(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Glazard']);
    await key(a, 'Practice').tap();
    await until(a, says('Orders for'), 'orders');
    await a.route('**/*', (r) => r.abort());
    await until(a, says("doesn't answer"), 'the page to notice');
    await a.unroute('**/*');
    await until(a, says('Orders for'), 'the match again');
    await a.route('**/*', (r) => r.fulfill({ json: { err: 'gone' } }));
    await until(a, says('gone'), 'the end of it');
    return { end: await said(a) };
  },
  // the server heard the join, but its answer is lost: the second try must not meet the first
  async twice(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Glazard']);
    let heard = 0;
    await a.route('**/*', async (r) => { await r.fetch(); heard++; await r.abort(); });
    await key(a, 'Fight someone').tap();
    await until(a, says("doesn't answer"), 'the page to notice');
    await a.unroute('**/*');
    await until(a, async (p) => (await says('Waiting for another player')(p)) || (await says('Orders for')(p)), 'an answer');
    return { heard, said: await said(a) };
  },

  // a move tapped while the page is asking what's new
  async tap(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Plodshell']);
    await key(a, 'Practice').tap();
    await until(a, says('Orders for'), 'orders');
    let go = null;
    const ops = [];
    await line(a, async (op, pass) => {
      ops.push(op);
      if (op === 'poll' && !go) await new Promise((ok) => { go = ok; });
      return pass();
    });
    await until(a, async () => go, 'a look at the news');
    await a.locator('.row').nth(1).locator('button').first().tap();
    go();
    await until(a, async () => ops.includes('act'), 'the move on its way');
    return { ops };
  },

  // Back while the server takes its time, and keys that are tapped twice
  async back(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Glazard']);
    let bad = true, go = null, left = 0;
    await line(a, async (op, pass, lose) => {
      if (bad) return lose();
      if (op === 'join' && !go) await new Promise((ok) => { go = ok; });
      if (op === 'leave') left++;
      return pass();
    });
    await key(a, 'Fight someone').tap();
    await until(a, says("doesn't answer"), 'the page to notice');
    bad = false;
    await until(a, async () => go, 'the second try');
    await key(a, 'Back').tap();
    const at = await said(a);
    go();
    await until(a, async () => left, 'the goodbye');
    await later(a);
    const then = await said(a);
    await key(a, 'Fight someone').tap();
    await until(a, says('Waiting for another player'), 'waiting');
    await twice(a, 'Practice');
    await until(a, says('Orders for'), 'orders');
    await key(a, 'Give up').tap();
    await twice(a, 'Give up');
    await later(a);
    return { at, then, end: await said(a) };
  },

  // a page that is loaded again while the line is bad
  async slept(b, url) {
    const a = await phone(b, url);
    await pick(a, ['Yipper']);
    await key(a, 'Practice').tap();
    await until(a, says('Orders for'), 'orders');
    let lost = 0;
    await line(a, (op, pass, lose) => (op === 'poll' && lost < 2 ? (lost++, lose()) : pass()));
    await a.reload();
    await until(a, async (p) => (await says('Orders for')(p)) || (await says('Pick up to')(p)), 'something');
    return { lost, said: await said(a) };
  },

  // a browser from before 2020: no replaceChildren, and no gaps in a flexbox
  async old(b, url) {
    const a = await phone(b, url, undefined, () => { delete Element.prototype.replaceChildren; });
    await a.addStyleTag({ content: '.t{gap:0!important}' });
    await pick(a, ['Glazard']);
    await key(a, 'Practice').tap();
    await until(a, says('Orders for'), 'orders');
    const [one, two] = await a.evaluate(() => [...document.querySelectorAll('#box .t svg')].map((w) => {
      const r = w.getBoundingClientRect();
      return [r.left, r.right];
    }));
    return { gap: two[0] - one[1] };
  },

  // the smallest phone, and one held sideways
  async small(b, url) {
    const out = [];
    for (const [width, height] of [[320, 568], [664, 320]]) {
      const a = await phone(b, url, { width, height });
      const wide = () => a.evaluate(() => document.documentElement.scrollWidth);
      await until(a, ready('You are'), 'the name');
      const name = await key(a, 'You are').boundingBox(), go = await key(a, 'Practice').boundingBox();
      await pick(a, ['Hornback', 'Plodshell', 'Burrowl']);
      const first = await wide();
      await key(a, 'Practice').tap();
      await until(a, says('Orders for'), 'orders');
      const mine = await a.locator('#plate0').boundingBox(), foe = await a.locator('#pic1').boundingBox();
      const move = await a.locator('.row').nth(1).locator('button').last().boundingBox();
      out.push({ width, height, named: go.y - name.y - name.height, wide: Math.max(first, await wide()), apart: mine.y - foe.y - foe.height, moves: move.y + move.height });
    }
    return out;
  },
};

(async () => {
  const [url, scene] = process.argv.slice(2);
  let b;
  try { b = await pw.chromium.launch(); } catch (e) { process.exit(3); }
  let out;
  try { out = await SCENES[scene](b, url); } catch (e) { errors.push(String(e.message || e)); }
  console.log(JSON.stringify({ saw: out, errors }));
  await b.close();
})();
