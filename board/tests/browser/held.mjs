// The moments aim.mjs leaves out: the button is already held down when the list changes, the mouse rests
// elsewhere, he comes back to a page that changed meanwhile. No press saves an answer he did not aim at.
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core [ENGINE=webkit] [ONLY='part of a name'] node board/tests/browser/held.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';
const { ok, sleep, look, ask, put, withdraw, read, pick, story, cardIn, answers, finish } = await stories('held.mjs', 18991);
const S = { what: '短', if_yes: '短', if_nothing: '短', recommend: '短', sources: [], more: [] }, LONG = '这里多了很多字。'.repeat(14);
const WIDE = { viewport: { width: 1440, height: 900 } };
const all = () => answers().filter((a) => a.choice).map((a) => `${a.card}:${a.choice}`);
/** Five questions, and the mouse place of 不同意 of the third one, which stands `at` px from the top. */
const start = async (own, at) => {
  const l = ['2027-01-10', '2027-01-11', '2027-01-13', '2027-01-14', '2027-01-15'].map((due) => ask({ ...S, due })), a = await own(WIDE);
  await cardIn(a, l[4].id).waitFor();
  const no = pick(a, l[2].id, 'no');
  await no.evaluate((b, y) => scrollBy(0, b.getBoundingClientRect().top - y), at);
  await look();
  const before = all().length; // the stories share one database
  return { l, a, his: l[2].id, p: await a.spot(no), saved: () => all().slice(before) };
};
const changes = {
  'a new one just above': () => ask({ ...S, due: '2027-01-12' }),
  'the one above grows': (l) => put({ ...l[1], what: LONG }),
  'the one above goes': (l) => withdraw(l[1].id),
  'his own words change': (l) => put({ ...l[2], what: LONG }),
};

try {
  for (const at of [250, 500, 780]) for (const [name, change] of Object.entries(changes)) {
    await story(`held down, ${name}, ${at}`, async (own) => {
      const { l, a, his, p, saved } = await start(own, at);
      await a.mouse.move(p.x, p.y);
      await a.mouse.down();
      change(l);
      await read(a);
      await sleep(500);
      await a.mouse.up();
      await sleep(700);
      ok(`held down, ${name}, ${at}: nothing else is saved`, saved().every((g) => g === `${his}:no`), saved().join());
    });
  }
  for (const [name, change] of Object.entries(changes)) {
    await story(`mouse elsewhere, ${name}`, async (own) => {
      // The mouse rests at the edge, so the page can not know which question he is about to press.
      const { l, a, his, p, saved } = await start(own, 780);
      await a.mouse.move(2, 2);
      change(l);
      await read(a);
      await sleep(500);
      const button = await a.evaluate(([x, y]) => !!document.elementFromPoint(x, y)?.closest('button'), [p.x, p.y]);
      await a.mouse.click(p.x, p.y);
      await sleep(850);
      const said = await a.evaluate(() => { const n = document.getElementById('toast'); return n && !n.hidden ? n.textContent : ''; });
      ok(`mouse elsewhere, ${name}: nothing else is saved, and he is told`, saved().every((g) => g === `${his}:no`) && (saved().length > 0 || !button || !!said), `saved ${saved().join() || 'nothing'}, said "${said}"`);
    });
  }
  await story('he comes back and presses', async (own) => {
    const { l, a, p, saved } = await start(own, 500);
    const away = (yes) => a.evaluate((h) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h }); document.dispatchEvent(new Event('visibilitychange')); }, yes);
    await away(true);
    ask({ ...S, due: '2027-01-12' });
    put({ ...l[2], what: LONG });
    await sleep(300);
    await away(false);
    await sleep(600);
    await a.mouse.click(p.x, p.y);
    await sleep(700);
    ok('he comes back to a list that has changed and presses at once: nothing is saved that he has not read', saved().length === 0, saved().join());
  });
  await finish();
} catch (e) { await finish(e); }
