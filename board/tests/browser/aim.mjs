// He aims at 不同意 of one question; just then something else on the page changes by itself, and he
// presses where that button was. What is saved is exactly that answer, or nothing at all. Every way the
// page can change, three places of the button, three moments, phone and desktop: 126 cases, PARTS shares them.
//   PLAYWRIGHT_CORE=... [ENGINE=webkit] [PART=0 PARTS=6] [WIDE=0|1] node board/tests/browser/aim.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';
const { ok, sleep, look, ask, put, withdraw, board, read, pick, story, cardIn, answers, PHONE, finish } = await stories('aim.mjs', 18901);
const S = { what: '短', if_yes: '短', if_nothing: '短', recommend: '短', sources: [], more: [] }, LONG = '这里多了很多字。'.repeat(14);
const all = () => answers().filter((a) => a.choice).map((a) => `${a.card}:${a.choice}`);
const changes = {
  'the one above grows': (l) => put({ ...l[1], what: LONG }),
  'the one above grows by a line': (l) => put({ ...l[1], what: '示例：'.repeat(12) }),
  'the one above is withdrawn': (l) => withdraw(l[1].id),
  'a new one comes just above': () => ask({ ...S, due: '2027-01-12' }),
  'a new one comes on top': () => ask({ ...S, due: '2027-01-02' }),
  'a lane takes the answer he gave above': (l) => board('take', l[1].id, '--answer', String(answers().find((a) => a.card === l[1].id).id), '--lane', 'demo'),
  'his own words change': (l) => put({ ...l[2], what: LONG }),
};
const plan = [];
for (const wide of process.env.WIDE ? [process.env.WIDE === '1'] : [false, true]) for (const at of wide ? [250, 500, 780] : [130, 330, 540]) for (const name of Object.keys(changes)) for (const wait of [0, 450, 800]) plan.push({ wide, at, name, wait });
const part = Number(process.env.PART ?? -1); const due = plan.filter((_, i) => part < 0 || i % Number(process.env.PARTS || 6) === part);
let hits = 0, taps = 0, moved = 0;
for (const { wide, at, name, wait } of due) await story(`${wide ? 'Mac' : 'phone'}, button at ${at}, ${name}, tap ${wait} ms after`, async (own) => {
  const l = ['2027-01-10', '2027-01-11', '2027-01-13', '2027-01-14', '2027-01-15'].map((due) => ask({ ...S, due })), mine = l[2], a = await own(wide ? { viewport: { width: 1440, height: 900 } } : { ...PHONE });
  const press = (p) => (wide ? a.mouse.click(p.x, p.y) : a.touchscreen.tap(p.x, p.y));
  await cardIn(a, l[4].id).waitFor(); await look();
  if (name.startsWith('a lane takes')) { await pick(a, l[1].id, 'later').click(); await a.line(l[1].id).waitFor(); await look(); }
  const aim = pick(a, mine.id, 'no'); await aim.evaluate((b, y) => scrollBy(0, b.getBoundingClientRect().top - y), at); await look();
  const p = await a.spot(aim), before = all().length, stood = await a.evaluate(() => scrollY);
  await a.evaluate(() => { window.seen = new Promise((y) => { const t = setTimeout(() => y(false), 3500); new MutationObserver((_, o) => { o.disconnect(); clearTimeout(t); y(true); }).observe(document.getElementById('cards'), { childList: true, subtree: true, characterData: true }); }); }); // it watches before the change
  change: { changes[name](l); await read(a); }
  const seen = await a.evaluate(() => window.seen); if (wait) await sleep(wait);
  const under = await a.evaluate(([x, y]) => { const b = document.elementFromPoint(x, y)?.closest('button'); return b ? `${b.closest('[data-card]')?.dataset.card}:${b.dataset.choice || b.dataset.act}` : 'no button'; }, [p.x, p.y]);
  await press(p); taps += 1; await sleep(700);
  const got = all().slice(before), wrong = got.filter((g) => g !== `${mine.id}:no`), same = under === `${mine.id}:no`; hits += wrong.length; if (!same) moved += 1;
  ok(`${wide ? 'Mac' : 'phone'}, button at ${at}, ${name}, tap ${wait} ms after`, !wrong.length && seen, `under his finger ${under}, saved ${got.join() || 'nothing'}, change seen ${seen}, page stood at ${Math.round(stood)}`);
  if (!same) console.log(`     something else under his finger: ${under}, saved ${got.join() || 'nothing'}`);
});
console.log(`${taps} taps, ${moved} times something else was under his finger, ${hits} saved something else`); ok('every case was pressed', taps > 0 && taps === due.length, `${taps} of ${due.length}`);
await finish();
