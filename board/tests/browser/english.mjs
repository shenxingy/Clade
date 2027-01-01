// The page in English: no text of the page itself is left in another language, no name is left unfilled, and an
// answer and two notes go through. What the cards and lanes say is made-up content and stays as it was filed.
//   PLAYWRIGHT_CORE=... node board/tests/browser/english.mjs SCRATCH [PORT]
import path from 'node:path';

process.env.BOARD_LANGUAGE = 'en';
const { bench } = await import('./bench.mjs');
const { counted, ok, look, shots, url, open, PHONE, finish } = await bench('english.mjs', 18872);

const HAN = /[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]/;
try {
  for (const [width, how] of [[390, PHONE], [1440, {}]]) {
    const page = await open(how);
    await page.waitForSelector('[data-card] [data-choice]');
    /** Every text and label of the page that is neither English nor filed by somebody. */
    const odd = async () => page.evaluate(async (han) => {
      const filed = JSON.stringify(await (await fetch('/api/state')).json()).replace(/\\n/g, ' ').replace(/\\"/g, '"');
      const said = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) if (!walk.currentNode.parentElement.closest('script, noscript')) said.push(walk.currentNode.data);
      for (const n of document.querySelectorAll('[aria-label], [placeholder], [title]')) for (const a of ['aria-label', 'placeholder', 'title']) if (n.hasAttribute(a)) said.push(n.getAttribute(a));
      const run = new RegExp(`(?:${han}|[，。：、；！？])+`, 'g');
      return said.filter((s) => /undefined|NaN|\[object|\{\w+\}/.test(s) || (s.match(run) || []).some((r) => !filed.includes(r.trim()))).slice(0, 5);
    }, HAN.source);
    for (const view of ['', 'notes', 'doing', 'next']) {
      await page.goto(`${url}#/${view}`);
      await look();
      const left = await odd();
      ok(`${width}/${view || 'need'}: every word of the page is English`, !left.length, JSON.stringify(left));
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      ok(`${width}/${view || 'need'}: nothing is wider than the screen`, wide <= 0, `${wide} px`);
      await page.screenshot({ path: path.join(shots, `english-${width}-${view || 'need'}.png`), fullPage: true });
    }
    await page.goto(url);
    await look();
    const id = await page.locator('[data-card]:has([data-choice])').first().getAttribute('data-card'), card = page.locator(`[data-card="${id}"]`).first();
    // The name of a part ends with a space in English: with nothing behind it, it is still no word of his.
    const box = card.locator('textarea'), send = card.getByRole('button', { name: /^(Send only this|Ask this first)$/ }), ask = card.locator('[data-ask]');
    const first = await ask.nth(0).getAttribute('data-ask'), second = await ask.nth(1).getAttribute('data-ask');
    await ask.nth(0).click();
    ok(`${width}: the name of a part alone can not be sent`, await box.inputValue() === `About “${first}”: ` && await send.isDisabled(), JSON.stringify([await box.inputValue(), await send.isDisabled()]));
    await page.waitForTimeout(1000); // the card takes no press for a second after such a button
    await ask.nth(1).click();
    ok(`${width}: the next name takes the place of the empty one`, await box.inputValue() === `About “${second}”: ` && await send.isDisabled(), JSON.stringify(await box.inputValue()));
    await page.keyboard.type('why?');
    ok(`${width}: with his words behind it, it can be sent`, await box.inputValue() === `About “${second}”: why?` && await send.isEnabled(), JSON.stringify(await box.inputValue()));
    await box.fill('');
    await page.waitForTimeout(1000);
    await card.locator('[data-choice]').first().click();
    await page.waitForFunction(() => /Saved at \d\d:\d\d/.test(document.body.innerText), null, { timeout: 8000 });
    ok(`${width}: an answer is saved and says so`, true);
    const left = await odd();
    ok(`${width}: every word is English after an answer`, !left.length, JSON.stringify(left));
    await page.screenshot({ path: path.join(shots, `english-${width}-saved.png`), fullPage: true });
    await page.goto(`${url}#/notes`);
    await page.locator('#notes a[href="/notes/new"]').click();
    await page.fill('#note-new', 'order new labels\ncall the printer');
    await page.locator('.pile [data-act="apart"]').click(); // two lines are one note until he says otherwise
    ok(`${width}: the board says how many notes it becomes`, /becomes 2 notes/.test(await page.innerText('.pile .count')), await page.innerText('.pile'));
    await page.getByRole('button', { name: 'Leave it here' }).click();
    await page.waitForFunction(() => /Saved at \d\d:\d\d, 2 notes/.test(document.body.innerText), null, { timeout: 8000 });
    ok(`${width}: two notes are saved`, true);
    await page.context().close();
  }
  ok('no script error', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
