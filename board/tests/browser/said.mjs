// What the page tells him when a press did not count, or when a question is no longer what it was:
// true, in his sight, and in the words of what he pressed.
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core [ENGINE=webkit] [ONLY='part of a name'] node board/tests/browser/said.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';
const { ok, sleep, look, board, cardIn, pick, counted, PHONE, finish, ask, put, withdraw, read, disk, elsewhere, story } = await stories('said.mjs', 18891);
const note = (a) => a.evaluate(() => { const n = document.getElementById('toast'); return n && !n.hidden ? n.innerText : ''; });
/** Whether the note is whole in the window, how far it stands from the buttons, and what it hides of a question.
    问这一段 stands in a line of the text: it is hidden with that line, or not. */
const covered = (a, id) => a.evaluate((i) => {
  const n = document.getElementById('toast').getBoundingClientRect(), all = (s) => [...document.querySelectorAll(`#cards [data-card="${i}"] :is(${s})`)];
  const hidden = (s) => all(s).filter((e) => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top < n.bottom && r.bottom > n.top && r.left < n.right && r.right > n.left; }).map((e) => e.value || e.textContent);
  const o = all('.options')[0].getBoundingClientRect();
  return { whole: n.height > 0 && n.top >= 0 && n.bottom <= innerHeight && n.left >= 0 && n.right <= innerWidth, gap: Math.round(Math.max(n.top - o.bottom, o.top - n.bottom)), words: hidden('h3, .due, dt, dd'), buttons: hidden('button:not(.ask)'), edge: Math.round(innerHeight - o.bottom) };
}, id);
const byThem = (o) => o.whole && o.gap >= 0 && o.gap < 40 && o.buttons.length === 0;
/** Something changes that has nothing to do with his questions, so that the next reading is a new one. */
const stir = () => ask({ due: '2027-12-31', title: '示例：排在最后的一条' });

try {
  // ─── His words came from another tab ───
  await story('words from another tab', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE }), b = await own({ context: a.context() });
    await cardIn(b, id).locator('textarea').fill('在另一页写的话');
    await a.waitForFunction((i) => document.querySelector(`#cards [data-card="${i}"] textarea`).value === '在另一页写的话', id);
    await a.bringToFront();
    await sleep(700);
    await pick(a, id, 'yes').tap();
    await sleep(500);
    ok('words from another tab: not sent along before he has seen them, and he is told which', disk(id) === '' && (await note(a)).includes('「在另一页写的话」'), `disk ${disk(id)}, note ${await note(a)}`);
    const over = await covered(a, id);
    ok('words from another tab: the note stands by the buttons and hides nothing of the question', byThem(over) && over.words.length === 0, JSON.stringify(over));
    await pick(a, id, 'yes').tap();
    await a.line(id).waitFor();
    ok('words from another tab: the next press sends both', disk(id) === 'yes:在另一页写的话', disk(id));
  });

  // ─── The answer that stands is another one, or the question is gone ───
  for (const [name, meanwhile, says] of [
    ['somebody works on another answer', async (id) => board('take', id, '--answer', await elsewhere(id, 'later'), '--lane', 'demo'), ['「先放着」', '不能改了']],
    ['it was withdrawn', async (id) => withdraw(id), ['刚被撤回']],
    ['another answer stands', (id) => elsewhere(id, 'later'), ['「先放着」']],
  ]) {
    await story(`pressed, but ${name}`, async (own) => {
      const { id } = ask(), a = await own();
      await a.deaf(true);
      await meanwhile(id);
      await pick(a, id, 'yes').click();
      await cardIn(a, id).locator('.notice').waitFor();
      const told = await cardIn(a, id).locator('.status').innerText();
      ok(`pressed, but ${name}: says which press was not saved, and why`, told.includes('你点的「同意」没有记上') && says.every((t) => told.includes(t)), told);
      ok(`pressed, but ${name}: no word about words he did not write`, !told.includes('你写的话'), told);
      if (says[0] === '刚被撤回') ok('a question that is gone asks for no words', !await cardIn(a, id).locator('textarea').isVisible() && !await cardIn(a, id).locator('.panel label').isVisible());
    });
  }
  await story('a lost comment, and somebody works on it', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE });
    await cardIn(a, id).locator('textarea').fill('还想说的一句');
    board('take', id, '--answer', await elsewhere(id, 'yes'), '--lane', 'demo');
    await read(a);
    await a.has(id, '有人照着在做');
    await look();
    a.how = 'abort';
    await cardIn(a, id).getByRole('button', { name: '只留这句话' }).tap();
    await a.card(id).locator('.retry').waitFor();
    const told = await cardIn(a, id).locator('.status').innerText();
    ok('a lost comment, and somebody works on it: the newest thing stands first', told.indexOf('不确定有没有存上') >= 0 && told.indexOf('不确定有没有存上') < told.indexOf('有人照着在做'), told);
    ok('a lost comment, and somebody works on it: nothing there takes his words away', await cardIn(a, id).getByRole('button', { name: '知道了' }).count() === 0);
  });

  // ─── In his sight ───
  for (const y of [300, 450, 560]) {
    await story(`a click that is lost, button at ${y}`, async (own) => {
      const { id } = ask(), a = await own({ ...PHONE }), yes = pick(a, id, 'yes');
      ask();
      ask();
      await cardIn(a, id).waitFor();
      await yes.evaluate((b, to) => scrollBy(0, b.getBoundingClientRect().top - to), y);
      await look();
      a.how = 'abort';
      await yes.tap();
      await a.card(id).locator('.retry').waitFor();
      const seen = await a.evaluate((i) => {
        const all = [document.getElementById('toast'), ...document.querySelectorAll(`[data-card="${i}"] .status .bad`)];
        return all.filter((n) => n && !n.hidden && n.innerText.includes('有没有存上')).some((n) => { const r = n.getBoundingClientRect(); return r.height > 0 && [r.top + 4, r.bottom - 4].every((y) => n.contains(document.elementFromPoint(r.left + 24, y))); });
      }, id);
      ok(`a click that is lost, button at ${y}: he reads it without scrolling`, seen);
    });
  }
  await story('the note leaves the buttons free', async (own) => {
    const card = ask(), { id } = card, a = await own({ ...PHONE });
    await pick(a, id, 'yes').scrollIntoViewIfNeeded();
    await look();
    put({ ...card, title: '示例：换过的问题' });
    await read(a);
    await a.has(id, '示例：换过的问题');
    await sleep(200);
    await pick(a, id, 'yes').tap();
    const over = await a.evaluate((i) => {
      const n = document.getElementById('toast').getBoundingClientRect();
      return { shown: n.height > 0, inside: n.top >= 0 && n.bottom <= innerHeight && n.left >= 0 && n.right <= innerWidth, covers: [...document.querySelectorAll(`#cards [data-card="${i}"] .options button`)].filter((b) => { const r = b.getBoundingClientRect(); return r.top < n.bottom && r.bottom > n.top; }).length };
    }, id);
    ok('the note leaves the buttons free, and is whole in the window', over.shown && over.inside && over.covers === 0, JSON.stringify(over));
  });
  for (const [where, size, low] of [['phone', { ...PHONE }], ['desktop', { viewport: { width: 1440, height: 900 } }], ['desktop, buttons at the lower edge', { viewport: { width: 1440, height: 900 } }, true]]) {
    await story(`read it again, ${where}`, async (own) => {
      ask({ due: '2026-01-01', title: '示例：排在前面的一条' });
      ask({ due: '2026-01-02', title: '示例：也排在前面的一条' });
      const card = ask(), { id } = card, a = await own(size), yes = pick(a, id, 'yes');
      ask();
      await read(a);
      await yes.evaluate((b, down) => { const r = b.parentElement.getBoundingClientRect(); scrollBy(0, down ? r.bottom - innerHeight + 4 : r.top - innerHeight * 0.55); }, low);
      await look();
      put({ ...card, title: '示例：换过的问题' });
      await read(a);
      await a.has(id, '示例：换过的问题');
      await sleep(200);
      await yes.click();
      const over = await covered(a, id);
      if (low) ok(`read it again, ${where}: the note stands by the buttons and hides none`, over.edge < 60 && byThem(over), JSON.stringify(over));
      else ok(`read it again, ${where}: the note stands by the buttons and hides nothing of the question`, over.edge > 90 && byThem(over) && over.words.length === 0, JSON.stringify(over));
    });
  }
  await story('many words from another tab', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE }), b = await own({ context: a.context() }), long = '在另一页写了很久的一段话，'.repeat(20);
    await cardIn(b, id).locator('textarea').fill(long);
    await a.waitForFunction(([i, t]) => document.querySelector(`#cards [data-card="${i}"] textarea`).value === t, [id, long]);
    await a.bringToFront();
    await pick(a, id, 'yes').evaluate((n) => scrollBy(0, n.getBoundingClientRect().top - innerHeight * 0.4));
    await look();
    await pick(a, id, 'yes').tap();
    const over = await covered(a, id), told = await note(a);
    ok('many words from another tab: the note quotes how they begin, by the buttons, and hides nothing of the question', disk(id) === '' && byThem(over) && over.words.length === 0 && told.includes('「在另一页写了很久的一段话，') && told.includes('…」'), JSON.stringify(over));
  });
  await story('typing under the note', async (own) => {
    const card = ask(), { id } = card, a = await own({ viewport: { width: 1440, height: 900 } }), area = cardIn(a, id).locator('textarea');
    await look();
    put({ ...card, title: '示例：换过的问题' });
    await read(a);
    await a.has(id, '示例：换过的问题');
    await sleep(200);
    await pick(a, id, 'yes').click();
    const there = await note(a);
    await area.focus();
    await a.keyboard.type('我');
    ok('typing under the note: it goes with his first word', there.includes('没有记') && await note(a) === '' && await area.inputValue() === '我', `before "${there}", after "${await note(a)}"`);
  });
  await story('taken back, nothing is urgent any more', async (own) => {
    const { id } = ask({ due: '2026-01-01' }), a = await own({ ...PHONE });
    await pick(a, id, 'yes').scrollIntoViewIfNeeded();
    await look();
    await a.sat();
    withdraw(id);
    await read(a);
    await a.has(id, '刚被撤回');
    const seen = await a.evaluate((i) => { const c = document.querySelector(`#cards [data-card="${i}"]`); return { due: getComputedStyle(c.querySelector('.due')).textDecorationLine, red: c.querySelectorAll('.bad').length, says: c.querySelector('.status').innerText }; }, id);
    ok('taken back, nothing is urgent any more: no alarm, and the date is struck out', seen.due === 'line-through' && seen.red === 0 && !seen.says.includes('!'), JSON.stringify(seen));
  });
  await story('one name for lanes that wait', async (own) => {
    const a = await own({ viewport: { width: 1440, height: 900 } });
    const [top, side] = [await a.locator('#rest').innerText(), await a.locator('.side .title.asks').innerText()];
    const [, n, name] = /(\d+) 条(停[^，。]+)/.exec(top) || [];
    ok('one name for lanes that wait: beside the questions as in the sentence on top', !!name && side.replace(/\s+/g, ' ').includes(`${name} ${n}`), `${top} / ${side}`);
  });
  await story('the title list', async (own) => {
    const long = '示例：一个很长的题目，要在手机上也能读到最后一个字，不能在中间断掉，所以它可以占三行，后面还有几个字';
    const { id } = ask({ title: long });
    ask();
    const a = await own({ ...PHONE }), title = a.locator('#toc a').filter({ hasText: long });
    const seen = await title.evaluate((n) => { const w = n.querySelector('span'); return { line: getComputedStyle(w).textDecorationLine, cut: w.scrollHeight - w.clientHeight }; });
    ok('the title list: a title looks like a link and is whole', seen.line === 'underline' && seen.cut <= 1, JSON.stringify(seen));
    const rows = (page) => page.evaluate(() => [...document.querySelectorAll('#toc a')].map((n) => getComputedStyle(n).borderBottomWidth).join());
    const wide = await own({ viewport: { width: 1440, height: 900 } });
    ok('the title list: the underline is the only line at a title, on the phone and on a wide page', await rows(a) === '0px,0px' && await rows(wide) === '0px,0px', `${await rows(a)} and ${await rows(wide)}`);
    a.how = 'abort';
    await pick(a, id, 'yes').scrollIntoViewIfNeeded();
    await look();
    await pick(a, id, 'yes').tap();
    await a.card(id).locator('.retry').waitFor();
    const names = await cardIn(a, id).locator('.status').evaluate((n) => [...n.querySelectorAll('.whole')].map((w) => `${w.textContent} ${w.getClientRects().length}`));
    ok('a button named in a sentence is not broken in two', names.length > 0 && names.every((r) => r.endsWith(" 1")) && names.some((r) => r.startsWith("「再试一次」")), names.join());
  });
  await story('a lost click in the list of titles', async (own) => {
    const { id } = ask(), a = await own();
    ask();
    await read(a);
    await look();
    a.how = 'abort';
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.retry').waitFor();
    await a.reload();
    await a.waitForSelector('#toc li');
    ok('a lost click in the list of titles: marked there, and the other one is not', (await a.locator('#toc li').allTextContents()).map((t) => t.includes('没有等到回音')).join() === 'true,false', (await a.locator('#toc li').allTextContents()).join(' | '));
  });

  // ─── A question that is asked again, and one that is gone ───
  await story('withdrawn, and asked again', async (own) => {
    const card = ask(), { id } = card, a = await own();
    await cardIn(a, id).locator('textarea').fill('先说一句');
    await look();
    await cardIn(a, id).getByRole('button', { name: '只留这句话' }).click();
    await a.has(id, '✓ 已记下');
    await look();
    a.how = 'abort';
    await pick(a, id, 'no').click();
    await a.card(id).locator('.retry').waitFor();
    withdraw(id);
    await a.reload();
    await a.row(id).locator('[data-act="comment"]').click();
    put(card);
    await read(a);
    await cardIn(a, id).waitFor();
    ok('withdrawn, and asked again: it is an open question like any other', await pick(a, id, 'yes').isVisible() && !(await cardIn(a, id).textContent()).includes('刚被撤回'), await cardIn(a, id).locator('.panel').innerText());
  });
  await story('two open boxes under questions that are gone', async (own) => {
    const ids = [ask().id, ask().id], a = await own(), order = () => a.locator('#decided > li:has(textarea)').evaluateAll((l) => l.map((n) => n.dataset.card).join());
    for (const id of ids) await cardIn(a, id).locator('textarea').fill(`写给 ${id} 的话`);
    for (const id of ids) withdraw(id);
    await a.reload();
    await a.row(ids[1]).locator('textarea').waitFor();
    const seen = [await order()];
    for (let i = 0; i < 3; i += 1) { const { id } = stir(); await read(a); await cardIn(a, id).waitFor(); seen.push(await order()); }
    ok('two open boxes under questions that are gone keep their order', new Set(seen).size === 1 && seen[0].split(',').length === 2, seen.join(' | '));
  });
  await story('知道了, and the row stays', async (own) => {
    const { id } = ask(), a = await own();
    await cardIn(a, id).locator('textarea').fill('先说一句');
    await look();
    await cardIn(a, id).getByRole('button', { name: '只留这句话' }).click();
    await a.has(id, '✓ 已记下');
    await look();
    a.how = 'abort';
    await pick(a, id, 'no').click();
    await a.card(id).locator('.retry').waitFor();
    withdraw(id);
    await a.reload();
    await a.row(id).locator('.notice').waitFor();
    await look();
    await a.row(id).getByRole('button', { name: '知道了' }).click();
    await sleep(300);
    ok('知道了: the row with his comment stays, the sentence goes', await a.row(id).count() === 1 && await a.row(id).locator('.notice').count() === 0, `${await a.row(id).count()} rows`);
  });

  ok('no script error', counted.problems.length === 0, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
