// What becomes of a click when the line is bad, or when he answers on two screens. The rules:
// nothing is called saved before it is on the disk, nothing he wrote disappears, a later
// answer never loses to an older click, and the page always shows the answer that stands.
//   PLAYWRIGHT_CORE=... node board/tests/browser/clicks.mjs SCRATCH [PORT]
import { writeFileSync } from 'node:fs';
import path from 'node:path';
import { bench } from './bench.mjs';

const { ok, sleep, look, read, board, answers, seed, open, cardIn, pick, run, counted, PHONE, finish } = await bench('clicks.mjs', 18841);

const words = JSON.parse(seed('a'));
let n = 0;
/** One new question, of its own for each story. */
const ask = (more = {}) => {
  const card = { ...words, id: `s${n += 1}`, title: `示例：第 ${n} 个故事`, ...more }, file = path.join(run, `${card.id}.json`);
  writeFileSync(file, JSON.stringify(card));
  board('card', 'add', file);
  return card.id;
};
/** Something changes that has nothing to do with the question. */
const stir = () => {
  const file = path.join(run, 'direction.json');
  writeFileSync(file, JSON.stringify({ id: 'stir', title: `示例：动静 ${n += 1}`, why: '只是为了有新内容。', state: 'choosing' }));
  board('direction', 'add', file);
};
const disk = (id) => answers().filter((a) => a.card === id).map((a) => a.choice || a.text).join();

/** A page whose saves can be made to fail: ok | abort | lost (saved, only the reply is lost) | a number (the reply takes so many ms). */
const screen = async (o) => {
  const page = await open(o);
  page.how = 'ok';
  page.sent = [];
  await page.route('**/api/say', async (r) => {
    page.sent.push(r.request().postDataJSON());
    if (page.how === 'abort') return r.abort();
    if (page.how === 'lost') { await r.fetch(); return r.abort(); }
    if (page.how > 0) { const response = await r.fetch(); await sleep(page.how); return r.fulfill({ response }); }
    return r.continue();
  });
  page.deaf = async (yes) => (yes ? page.route('**/api/state', (r) => r.abort()) : page.unroute('**/api/state'));
  page.card = (id) => page.locator(`[data-card="${id}"]`);
  page.line = (id) => page.locator(`#cards .saved[data-card="${id}"]`);
  page.has = (id, text) => page.waitForFunction(([i, t]) => [...document.querySelectorAll(`[data-card="${i}"]`)].some((e) => e.textContent.includes(t)), [id, text]);
  page.asks = async (id) => { await read(page); await cardIn(page, id).waitFor(); await look(); };
  return page;
};

/** A line leaves only when he does not see it: he looks at another part, and comes back. */
const goes = async (page, id) => {
  await page.locator('#tabs a', { hasText: '正在做' }).click();
  await page.waitForFunction((i) => !document.querySelector(`#cards [data-card="${i}"]`) && document.querySelector(`#decided [data-card="${i}"]`), id, { timeout: 15000 });
  await page.locator('#tabs a').nth(0).click();
};

try {
  const a = await screen();

  // ─── Yes, no, and yes again; the last one never arrives ───
  let id = ask();
  await a.asks(id);
  await pick(a, id, 'yes').click();
  await a.line(id).waitFor();
  await look();
  await a.line(id).locator('[data-act="change"]').click();
  await look();
  await pick(a, id, 'no').click();
  await a.has(id, '· 不同意');
  await look();
  await a.line(id).locator('[data-act="change"]').click();
  await look();
  a.how = 'abort';
  await pick(a, id, 'yes').click();
  await a.card(id).locator('.retry').waitFor();
  stir();
  await read(a);
  await sleep(400);
  ok('back to the first option: the lost click stays in sight', await a.card(id).locator('.retry').count() === 1 && disk(id) === 'yes,no', disk(id));
  a.how = 'ok';
  await look();
  await a.card(id).locator('.retry').click();
  await a.has(id, '· 同意');
  ok('and the next try saves it', disk(id) === 'yes,no,yes', disk(id));

  // ─── A mail address comes back masked ───
  id = ask();
  await a.asks(id);
  await cardIn(a, id).locator('textarea').fill('先发给 somebody@example.com 看一眼');
  await cardIn(a, id).getByRole('button', { name: '只留这句话' }).click();
  await a.has(id, '先发给 [邮箱] 看一眼');
  ok('an address in a comment: saved, and the box is free again', await cardIn(a, id).locator('textarea').inputValue() === '' && await pick(a, id, 'yes').isEnabled());
  a.how = 'lost';
  await cardIn(a, id).locator('textarea').fill('让 somebody@example.com 去办');
  await look();
  await pick(a, id, 'yes').click();
  await a.line(id).waitFor();
  ok('an address in an answer whose reply is lost: found again as his own', (await a.line(id).textContent()).includes('· 同意 · 「让 [邮箱] 去办」') && !(await a.line(id).textContent()).includes('在别处'), await a.line(id).textContent());
  a.how = 'ok';

  // ─── He writes on while the page is not sure ───
  id = ask();
  await a.asks(id);
  await a.deaf(true);
  a.how = 'lost';
  await cardIn(a, id).locator('textarea').fill('先问合作方');
  await pick(a, id, 'yes').click();
  await a.card(id).locator('.retry').waitFor();
  const all = '先问合作方。另外价格不能超过 500 美元';
  await cardIn(a, id).locator('textarea').fill(all);
  ok('with other words than were sent, no promise about twice', /点「再试一次」，会连你现在写的一起记/.test(await cardIn(a, id).locator('.notice').textContent()));
  await a.deaf(false);
  await read(a);
  await a.line(id).waitFor();
  ok('words added after a lost answer stand open under its line', (await a.line(id).textContent()).includes('「先问合作方」') && await a.line(id).locator('textarea').inputValue() === all);
  a.how = 'ok';
  await look();
  await a.line(id).getByRole('button', { name: '不写了' }).click();
  await goes(a, id);
  ok('and are not forgotten when the box is closed', (await a.card(id).textContent()).includes('有一段话写了还没发'));
  await a.reload();
  await a.waitForSelector('#rest span');
  ok('nor by a reload', (await a.card(id).textContent()).includes('有一段话写了还没发'));
  await look();
  await a.card(id).locator('[data-act="comment"]').click();
  ok('the box opens with them', await a.card(id).locator('textarea').inputValue() === all);
  await a.card(id).locator('textarea').fill('');
  await a.card(id).getByRole('button', { name: '不写了' }).click();

  // ─── The line shows the answer that stands ───
  id = ask();
  await a.asks(id);
  await pick(a, id, 'yes').click();
  await look();
  await a.line(id).locator('[data-act="change"]').click();
  await look();
  a.how = 'lost';
  await a.deaf(true);
  await pick(a, id, 'no').click();
  await a.card(id).locator('.retry').waitFor();
  await a.card(id).getByRole('button', { name: '不改了' }).click();
  ok('"不改了" after an unsure change says that it may stand', /点过「不同意」，没有等到回音/.test(await a.line(id).textContent()), await a.line(id).textContent());
  await a.deaf(false);
  await read(a);
  await a.has(id, '· 不同意');
  ok('a change whose reply was lost: the line names the later answer', disk(id) === 'yes,no' && !(await a.line(id).textContent()).includes('没有等到回音'));
  a.how = 'ok';

  // ─── An old click does not win over an answer given later on another screen ───
  const b = await screen({ ...PHONE });
  id = ask();
  await Promise.all([a.asks(id), b.asks(id)]);
  await pick(a, id, 'yes').click();
  await look();
  await a.line(id).locator('[data-act="change"]').click();
  await look();
  a.how = 'abort';
  await pick(a, id, 'no').click();
  await a.card(id).locator('.retry').waitFor();
  await read(b);
  await b.locator(`#decided [data-card="${id}"] [data-act="change"]`).waitFor();
  await look();
  await b.locator(`#decided [data-card="${id}"] [data-act="change"]`).tap();
  await b.card(id).locator('textarea').fill('我想清楚了');
  await look();
  await b.card(id).locator('[data-choice="later"]').tap();
  await b.has(id, '你选了先放着');
  a.how = 'ok';
  await read(a);
  await a.has(id, '在别处已经答过了');
  const told = await a.card(id).first().textContent();
  ok('answered elsewhere meanwhile: said, with the words, and no way to send the old click again', told.includes('「先放着」') && told.includes('我想清楚了') && /你点的「[^」]+」没有记上/.test(told) && await a.card(id).locator('.retry').count() === 0, told);
  ok('the later answer stands', disk(id) === 'yes,later', disk(id));

  // The same with a page that has not read since: the server refuses, because the try says what it had seen.
  id = ask();
  await Promise.all([a.asks(id), b.asks(id)]);
  await a.deaf(true);
  a.how = 'abort';
  await pick(a, id, 'no').click();
  await a.card(id).locator('.retry').waitFor();
  await pick(b, id, 'later').tap();
  await b.line(id).waitFor();
  a.how = 'ok';
  await look();
  await a.card(id).locator('.retry').click();
  await a.has(id, '在别处已经答过了');
  ok('a retry carries what he had seen at the first click', a.sent.at(-1).seen === 0 && a.sent.at(-1).request_id === a.sent.at(-2).request_id && disk(id) === 'later', disk(id));
  await a.deaf(false);
  await look();
  await a.card(id).getByRole('button', { name: '就用那个答案' }).click();

  // ─── His own lost click is his own, not "elsewhere" ───
  id = ask();
  await a.asks(id);
  await a.deaf(true);
  a.how = 'lost';
  await pick(a, id, 'yes').click();
  await a.card(id).locator('.retry').waitFor();
  a.how = 'ok';
  await look();
  await pick(a, id, 'no').click();
  await a.has(id, '你先前那一下已经记上了');
  ok('his earlier click is told as his', !(await a.card(id).first().textContent()).includes('在别处') && disk(id) === 'yes', disk(id));
  await look();
  await a.card(id).getByRole('button', { name: '改成「不同意」' }).click();
  await a.line(id).waitFor();
  ok('and can be changed from there', disk(id) === 'yes,no', disk(id));
  await a.deaf(false);

  // ─── A click that never left, and a reload ───
  id = ask();
  await a.asks(id);
  a.how = 'abort';
  await pick(a, id, 'yes').click();
  await a.card(id).locator('.retry').waitFor();
  const number = a.sent.at(-1).request_id;
  await a.reload();
  await a.waitForSelector('#rest span');
  ok('after a reload the page still says that it is not sure', (await cardIn(a, id).textContent()).includes('不确定有没有存上：上次没有等到回音'));
  a.how = 'ok';
  await look();
  await a.card(id).locator('.retry').click();
  await a.line(id).waitFor();
  ok('and the retry is the same request', a.sent.at(-1).request_id === number && disk(id) === 'yes');

  // ─── A line leaves above the window, and what he sees stays ───
  const first = ask({ title: '示例：先答的一条' }), above = ask({ title: '示例：上面的一条' });
  id = ask();
  const next = ask({ title: '示例：下面的一条' });
  await a.asks(next);
  await pick(a, first, 'yes').click();
  await a.line(first).waitFor();
  await look();
  await pick(a, id, 'yes').click();
  await a.line(id).waitFor();
  // The first line is above the window, the second one in sight below the question between them.
  await a.evaluate((gone) => { document.activeElement?.blur(); scrollBy(0, document.querySelector(`#cards [data-card="${gone}"]`).getBoundingClientRect().bottom + 20); }, first);
  const before = await pick(a, next, 'no').evaluate((b) => b.getBoundingClientRect().top);
  await a.waitForFunction((gone) => !document.querySelector(`#cards [data-card="${gone}"]`), first, { timeout: 15000 });
  const order = await a.locator('#cards [data-card]').evaluateAll((l, ids) => l.map((n) => n.dataset.card).filter((c) => ids.includes(c)).join(), [above, id, next]);
  ok('a line keeps its place when one above it leaves', order === [above, id, next].join(), order);
  const by = await pick(a, next, 'no').evaluate((b) => b.getBoundingClientRect().top) - before;
  ok('and nothing he sees has moved', Math.abs(by) <= 1, String(by));

  // ─── A thing of his own hand, done in part: one tap, the card stays and says so ───
  const phone = await screen({ ...PHONE });
  const chore = ask({ title: '示例：要亲手做的事', by_hand: true, how: '1. 开手机。\n2. 换卡。', options: [{ id: 'done', label: '都做完了' }, { id: 'stuck', label: '卡住了' }, { id: 'later', label: '晚点做' }], recommended: 'later' });
  const open0 = await phone.textContent('#verdict');
  await phone.asks(chore);
  const waiting = await phone.textContent('#verdict'), toc = phone.locator(`#toc li:has-text("示例：要亲手做的事")`);
  ok('by hand: the part stands right after the button for all of it, and an ordinary question has none', (await cardIn(phone, chore).locator('[data-choice]').evaluateAll((l) => l.map((b) => b.dataset.choice))).join() === 'later,done,part,stuck'
    && await pick(phone, next, 'part').count() === 0 && waiting !== open0, (await cardIn(phone, chore).locator('[data-choice]').evaluateAll((l) => l.map((b) => b.dataset.choice))).join());
  const says = await cardIn(phone, chore).textContent();
  ok('by hand: nothing on the card says that he may click only when all is done', !says.includes('做完再点') && says.includes('只做了一部分，就点「做了一部分」') && says.includes('先写在这里再点按钮'), says.slice(0, 40));
  await look();
  await pick(phone, chore, 'part').tap(); // without a word
  await phone.has(chore, '这一条留着');
  await phone.waitForFunction((i) => !document.querySelector(`#cards [data-card="${i}"] [data-choice="part"]`).disabled, chore);
  // WebKit on a phone calls the second tap of a double tap a first one, so the count of the clicks does not tell it.
  await pick(phone, chore, 'part').evaluate((b) => b.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, detail: 1 })));
  await sleep(300);
  ok('by hand, a part, tapped twice: saved once, and it stands on the card without a word too', disk(chore) === 'part' && (await cardIn(phone, chore).locator('.said').allTextContents()).join().startsWith('做了一部分'), `${disk(chore)} | ${(await cardIn(phone, chore).locator('.said').allTextContents()).join(' / ')}`);
  await cardIn(phone, chore).locator('textarea').fill('还剩换卡');
  await look();
  await pick(phone, chore, 'part').tap();
  await phone.waitForFunction((i) => document.querySelectorAll(`#cards [data-card="${i}"] .said`).length === 2, chore);
  const after = await cardIn(phone, chore).textContent();
  ok('by hand, a part with words: saved and shown as saved, the card and the count stay', disk(chore) === 'part,part' && /✓ 已记下 \d\d:\d\d。这一条留着/.test(after) && after.includes('还剩换卡') && await phone.textContent('#verdict') === waiting
    && await cardIn(phone, chore).locator('textarea').inputValue() === '' && await pick(phone, chore, 'done').isEnabled(), `${disk(chore)} | ${after.slice(-160)}`);
  ok('by hand, a part: the title on top says it', (await toc.textContent()).includes('做了一部分'), await toc.textContent());
  await cardIn(phone, chore).locator('textarea').fill('还剩寄回旧卡');
  phone.how = 'lost';
  await phone.deaf(true);
  await look();
  await pick(phone, chore, 'part').tap();
  await phone.card(chore).locator('.retry').waitFor();
  await phone.deaf(false);
  await read(phone);
  await phone.waitForFunction((i) => document.querySelectorAll(`#cards [data-card="${i}"] .said`).length === 3, chore);
  ok('by hand, a part whose reply was lost: found by the next reading, once', disk(chore) === 'part,part,part' && await phone.card(chore).locator('.retry').count() === 0, disk(chore));
  phone.how = 'ok';
  await look();
  await pick(phone, chore, 'done').tap();
  await phone.line(chore).waitFor();
  ok('by hand, all of it: answered, and it leaves like any other', disk(chore) === 'part,part,part,done', disk(chore));
  await phone.context().close();

  // ─── Two tabs of one browser ───
  const c = await screen({ context: a.context() });
  const long = '很长的一段想法，还没有发';
  await cardIn(c, next).waitFor();
  await look();
  c.how = 1500;
  await pick(c, next, 'yes').click();
  await cardIn(a, next).locator('textarea').fill(long); // while the answer is still on its way
  await c.line(next).waitFor();
  c.how = 'ok';
  ok('words written in one tab while the other saves stand open there too', disk(next) === 'yes' && await c.line(next).locator('textarea').inputValue() === long, disk(next));
  await a.reload();
  await a.waitForSelector('#rest span');
  await look();
  await a.card(next).locator('[data-act="comment"]').click();
  ok('an answer in one tab leaves the words of the other', await a.card(next).locator('textarea').inputValue() === long);

  // ─── What he wrote with an answer he changed later ───
  id = ask();
  await a.asks(id);
  await cardIn(a, id).locator('textarea').fill('可以，但是先问法务');
  await pick(a, id, 'yes').click();
  await look();
  await a.line(id).locator('[data-act="change"]').click();
  await look();
  await pick(a, id, 'later').click();
  await a.has(id, '· 先放着');
  await goes(a, id);
  const row = a.locator(`#decided [data-card="${id}"]`);
  await row.waitFor();
  ok('the words of a changed answer stay in sight', /先前选的：同意/.test(await row.textContent()) && (await row.textContent()).includes('可以，但是先问法务'), await row.textContent());

  // ─── Something only he can do ───
  const hand = JSON.parse(seed('hand'));
  ask(hand);
  await a.asks(hand.id);
  const text = await cardIn(a, hand.id).textContent();
  ok('what only he can do is marked, with its steps, and the button is no recommendation', ['要你亲手做', '怎么做', '1. 打开设置。', '做完会怎样', '先照上面做，全做完了再选。'].every((t) => text.includes(t)) && !text.includes('推荐') && !text.includes('会怎样同意'), text);

  ok('no script error', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
