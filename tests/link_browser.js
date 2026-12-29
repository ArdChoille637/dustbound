// Two phones with the pocket server's page, for tests/test_link_page.py.
//
//   node tests/link_browser.js http://127.0.0.1:<port>/ SCENE  -> what the phones saw, as JSON
//
// The page's clock runs fast (Playwright's fake timers), the server's doesn't. Exit 0: done. Exit 3:
// no Playwright or no browser on this machine (the test is then skipped).
let pw;
try { pw = require('playwright'); } catch (e) { process.exit(3); }

const errors = [];
async function phone(browser, url, stored) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 664 }, hasTouch: true, isMobile: true });
  const p = await ctx.newPage();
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
    await key(a, 'Aim: Head').tap();
    const why = await said(a);
    await key(a, 'Give up').tap();
    for (let i = 0; i < 20; i++) { await a.clock.runFor(200); await new Promise((r) => setTimeout(r, 8)); }
    const asked = await ready('Fight on')(a);
    await key(a, 'Fight on').tap();
    return { same, why, asked, back: await ready('Aim: Body')(a) };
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
