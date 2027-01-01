// What he looks at stays where it is and stays true: a saved line leaves only when he can not see
// it, new words are read before a press counts, a line shows the answer that is on the disk, and
// what he types, clicks or is told is never lost without a word. The page moving: moves.mjs.
//   PLAYWRIGHT_CORE=... node board/tests/browser/still.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';

const { ok, sleep, look, board, answers, put, ask, withdraw, read, disk, elsewhere, cardIn, pick, story, counted, PHONE, finish } = await stories('still.mjs', 18861);

/** Follow the top of a button in the window, 60 times a second; `moved` is the farthest it went. */
const follow = (page, button) => button.evaluate((b) => {
  const from = b.getBoundingClientRect().top;
  window.farthest = 0;
  const step = () => { window.farthest = Math.max(window.farthest, Math.abs(b.getBoundingClientRect().top - from)); window.frame = requestAnimationFrame(step); };
  cancelAnimationFrame(window.frame);
  step();
}).then(() => async () => Math.round(await page.evaluate(() => { cancelAnimationFrame(window.frame); return window.farthest; })));
/** Mark the words of `what` with the mouse, as somebody does who copies them. */
const mark = (what) => what.evaluate((n) => { const r = document.createRange(); r.selectNodeContents(n); getSelection().removeAllRanges(); getSelection().addRange(r); });

try {
  // ─── The line of a saved answer ───
  for (const [where, how] of [['phone', { ...PHONE }], ['desktop', {}]]) {
    await story(`a saved line, ${where}`, async (own) => {
      const first = ask({ group: '今天' }), second = ask({ group: '今天' }), third = ask({ group: '今天' }), a = await own(how), yes = pick(a, second.id, 'yes');
      await pick(a, first.id, 'yes').click();
      await a.line(first.id).waitFor();
      await a.mouse.move(5, 5);
      // The line is still in sight, and he reads the next question for longer than it stays.
      await a.line(first.id).evaluate((n) => scrollBy(0, n.getBoundingClientRect().top - 40));
      await look();
      let moved = await follow(a, yes);
      await sleep(9000);
      ok(`a saved line, ${where}: what he reads below it does not jump`, await moved() <= 1 && await a.line(first.id).isVisible(), `moved ${await a.evaluate(() => window.farthest)}`);
      // He goes on; now the line is above the window.
      // Looked at in the same step: out of sight the line may leave at once.
      const above = await yes.evaluate((b, i) => {
        scrollBy(0, b.getBoundingClientRect().top - 160);
        return document.querySelector(`#cards .saved[data-card="${i}"]`).getBoundingClientRect().bottom <= 0;
      }, first.id);
      moved = await follow(a, yes);
      await a.waitForFunction((i) => !document.querySelector(`#cards [data-card="${i}"]`), first.id);
      await sleep(200);
      ok(`a saved line, ${where}: out of sight it leaves, and nothing in sight moves`, above && await moved() <= 1 && await a.locator(`#decided [data-card="${first.id}"]`).count() === 1, `above ${above}, moved ${await a.evaluate(() => window.farthest)}`);
      await pick(a, second.id, 'no').click();
      await a.line(second.id).waitFor();
      ok(`a saved line, ${where}: the others keep their order`, (await a.locator('#cards [data-card]').evaluateAll((l) => l.map((n) => n.dataset.card))).join() === [second.id, third.id].join() && disk(second.id) === 'no');
    });
  }
  await story('a saved line, and he looks at another part', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'yes').click();
    await a.line(id).waitFor();
    await a.locator('#tabs a', { hasText: '正在做' }).click();
    await a.waitForFunction((i) => !document.querySelector(`#cards [data-card="${i}"]`), id, { timeout: 10000 });
    ok('a saved line leaves while he looks at another part', disk(id) === 'yes');
  });

  await story('a saved line while the page rolls', async (own) => {
    const first = ask(), next = ask(), a = await own({ ...PHONE });
    await pick(a, first.id, 'yes').tap();
    await a.line(first.id).waitFor();
    await cardIn(a, next.id).evaluate((n) => scrollBy(0, n.getBoundingClientRect().top + 60));
    await a.evaluate(() => { window.roll = setInterval(() => scrollBy(0, window.turn = -(window.turn || 2)), 60); });
    await sleep(9500);
    const there = await a.line(first.id).count();
    await a.evaluate(() => clearInterval(window.roll));
    await a.waitForFunction((i) => !document.querySelector(`#cards [data-card="${i}"]`), first.id);
    ok('a saved line does not leave while the page rolls, and leaves when it rests', there === 1, String(there));
  });
  await story('a saved line that somebody works on', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'yes').click();
    await a.line(id).waitFor();
    board('take', id, '--answer', String(answers().find((x) => x.card === id).id), '--lane', 'demo');
    await read(a);
    await a.has(id, '有人在做了');
    await look();
    ok('a saved line that somebody works on takes words and no change', await a.line(id).locator('[data-act="change"]').count() === 0);
    await a.line(id).locator('[data-act="comment"]').click();
    await a.line(id).locator('textarea').fill('再补一句');
    await a.line(id).getByRole('button', { name: '记下这句话' }).click();
    await a.has(id, '补的那句话也记下了');
    ok('and says when they are saved', disk(id) === 'yes | :再补一句', disk(id));
  });
  await story('a part, and a second one later', async (own) => {
    const { id } = ask({ by_hand: true }), a = await own({ ...PHONE });
    await pick(a, id, 'part').tap();
    await a.has(id, '这一条留着');
    await sleep(8200);
    await pick(a, id, 'part').tap();
    await sleep(500);
    ok('a part, and a second one later: both count, and the mark is still in sight', disk(id) === 'part | part' && (await cardIn(a, id).locator('.status').textContent()).includes('✓ 已记下'), disk(id));
  });

  // ─── A lane changes the words under his eyes ───
  for (const wait of [60, 1500]) {
    await story(`new words, tapped after ${wait} ms`, async (own) => {
      const card = ask({ title: '示例：删掉旧的测试文件吗？', what: '只删测试文件，正式的一个都不动。' }), { id } = card, a = await own({ ...PHONE });
      await pick(a, id, 'yes').scrollIntoViewIfNeeded();
      await look();
      const aim = await a.spot(pick(a, id, 'yes'));
      put({ ...card, title: '示例：删掉旧的正式文件吗？', what: '删掉正式文件，再也找不回来了哦。' });
      await read(a);
      await a.has(id, '再也找不回来');
      const told = await cardIn(a, id).textContent();
      await sleep(wait);
      await a.touchscreen.tap(aim.x, aim.y);
      await sleep(400);
      ok(`new words, tapped after ${wait} ms: not saved for words he has not read, and both are said`, disk(id) === '' && /文字 \d\d:\d\d 改过，看一遍再点/.test(told) && (await a.locator('#toast').innerText()).includes('没有记：这个问题的文字刚改过'), `disk ${disk(id)}; before: ${told.slice(-60)}; after: ${await a.locator('#toast').innerText()}`);
      if (disk(id)) return;
      await sleep(3100);
      await pick(a, id, 'no').tap();
      await a.line(id).waitFor();
      ok(`new words, tapped after ${wait} ms: read, and the next tap counts`, disk(id) === 'no', disk(id));
    });
  }
  await story('new words a while ago', async (own) => {
    const card = ask(), { id } = card, a = await own();
    put({ ...card, title: '示例：换过一次的问题' });
    await read(a);
    await a.has(id, '示例：换过一次的问题');
    await sleep(3200);
    await pick(a, id, 'yes').click();
    await a.line(id).waitFor();
    ok('new words, three seconds later: one click is enough', disk(id) === 'yes', disk(id));
  });
  for (const [name, meanwhile, says] of [
    ['answered elsewhere', (id) => elsewhere(id, 'later'), '「先放着」'],
    ['withdrawn', async (id) => withdraw(id), '刚被撤回'],
    ['taken', async (id) => board('take', id, '--answer', await elsewhere(id, 'later'), '--lane', 'demo'), '有人照着在做'],
  ]) {
    await story(`new words, then ${name}`, async (own) => {
      const card = ask(), { id } = card, a = await own();
      await a.deaf(true);
      put({ ...card, title: '示例：到底换不换？' });
      await pick(a, id, 'yes').click();
      await a.has(id, '没有记：这个问题的文字');
      await look(); // the reading that fails is over
      await a.deaf(false);
      await read(a);
      await a.has(id, '到底换不换');
      await meanwhile(id);
      await read(a);
      await look();
      const said = await a.card(id).first().textContent();
      ok(`new words, then ${name}: the newer refusal is said`, said.includes(says) && await cardIn(a, id).locator('[data-choice="no"]:not([hidden])').filter({ hasText: /^不同意/ }).isVisible().catch(() => false) === false, said.slice(-200));
    });
  }

  // ─── A line shows what is on the disk ───
  await story('words marked in a line', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'yes').click();
    await a.line(id).waitFor();
    await look();
    await mark(a.line(id).locator('.line'));
    await a.line(id).locator('[data-act="change"]').evaluate((b) => b.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 1 })));
    await a.line(id).locator('[data-choice="no"]').waitFor();
    await look();
    await a.line(id).locator('[data-choice="no"]').evaluate((b) => b.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 1 })));
    for (let i = 0; i < 20 && disk(id) !== 'yes | no'; i += 1) await sleep(100);
    await sleep(300);
    const line = await a.line(id).locator('.line').textContent();
    ok('words marked in a line: it still shows the newest answer', disk(id) === 'yes | no' && line.includes('不同意'), `disk ${disk(id)}, line ${line}`);
    await a.reload();
    const row = a.row(id);
    await row.waitFor();
    await mark(row.locator('.pick'));
    await elsewhere(id, 'later');
    await read(a);
    await sleep(700);
    ok('words marked in a decided row: the same', (await row.locator('.pick').textContent()).includes('先放着'), await row.locator('.pick').textContent());
  });

  // ─── His words ───
  for (const [where, how] of [['phone', { ...PHONE }], ['desktop', {}]]) {
    await story(`typing while the order changes, ${where}`, async (own) => {
      const c1 = ask({ due: '2027-01-05' }), c2 = ask({ due: '2027-01-06' }), c3 = ask({ due: '2027-01-07' }), a = await own(how), box = cardIn(a, c3.id).locator('textarea');
      await box.click();
      await a.keyboard.type('先问一下');
      put({ ...c1, due: '2027-01-30' });
      put({ ...c2, due: '2027-01-29' });
      await read(a);
      await a.waitForFunction((i) => document.querySelector('#cards [data-card]').dataset.card === i, c3.id);
      await a.keyboard.type('合作方再定');
      ok(`typing while the order changes, ${where}: every key arrives`, await box.inputValue() === '先问一下合作方再定' && (await a.locator('#cards [data-card]').evaluateAll((l) => l.map((n) => n.dataset.card))).join() === [c3.id, c2.id, c1.id].join(), await box.inputValue());
    });
  }
  await story('two tabs', async (own) => {
    const { id } = ask(), a = await own(), b = await own({ context: a.context() }), box = cardIn(b, id).locator('textarea');
    await cardIn(a, id).locator('textarea').fill('在另一页写了很久的一段话');
    await a.close();
    await b.bringToFront();
    await sleep(300);
    const there = await box.inputValue();
    await box.click();
    await b.keyboard.press('End');
    await b.keyboard.type('好');
    ok('two tabs: the words written in one stand in the other, and one key does not replace them', there === '在另一页写了很久的一段话' && await b.evaluate((i) => localStorage.getItem(`board.draft.${i}`), id) === '在另一页写了很久的一段话好', `${there} -> ${await box.inputValue()}`);
  });
  await story('an emptied box', async (own) => {
    const card = ask({ title: '示例：写到一半就撤回' }), a = await own();
    await cardIn(a, card.id).locator('textarea').fill('要改的一句');
    withdraw(card.id);
    await a.reload();
    const box = a.row(card.id).locator('textarea');
    await box.waitFor();
    await box.fill('');
    const other = ask(); // so that the reading brings something new
    await read(a);
    await cardIn(a, other.id).waitFor();
    ok('an emptied box under a question that is gone stays while it is open', await box.count() === 1);
  });

  // ─── A press that did not count ───
  await story('a press that the page ignored', async (own) => {
    const above = ask({ title: '示例：上面的一条' }), { id } = ask(), a = await own();
    // Nothing is scrolled, so the question below has to move when the one above is taken back.
    await a.evaluate((i) => {
      const button = () => document.querySelector(`#cards [data-card="${i}"] [data-choice="no"]`), press = (detail) => button().dispatchEvent(new MouseEvent('click', { bubbles: true, detail })), top = button().getBoundingClientRect().top;
      const timer = setInterval(() => {
        if (Math.abs(button().getBoundingClientRect().top - top) < 5) return;
        clearInterval(timer);
        press(1);
        setTimeout(() => { window.said = document.querySelector('#toast').innerText; }, 60);
      }, 5);
    }, id);
    withdraw(above.id);
    await read(a);
    await a.waitForFunction(() => window.said !== undefined);
    ok('a press that the page ignored is said to him', (await a.evaluate(() => window.said)).includes('没有记'), await a.evaluate(() => window.said));
  });
  await story('pressed again at once', async (own) => {
    const above = ask({ title: '示例：上面的一条' }), { id } = ask(), a = await own();
    // Nothing is scrolled, so the question below has to move when the one above is taken back.
    await a.evaluate((i) => {
      const button = () => document.querySelector(`#cards [data-card="${i}"] [data-choice="no"]`), press = (detail) => button()?.dispatchEvent(new MouseEvent('click', { bubbles: true, detail })), top = button().getBoundingClientRect().top;
      const timer = setInterval(() => {
        if (Math.abs(button().getBoundingClientRect().top - top) < 5) return;
        clearInterval(timer);
        press(1);
        setTimeout(() => press(2), 450);
      }, 5);
    }, id);
    withdraw(above.id);
    await read(a);
    await a.line(id).waitFor();
    ok('pressed again at once, after an ignored press: it counts', disk(id) === 'no', disk(id));
  });
  await story('new words, a comment, then an option', async (own) => {
    const card = ask(), a = await own({ ...PHONE });
    await cardIn(a, card.id).locator('textarea').fill('先问合作方');
    put({ ...card, what: '示例：这里的文字全换了。' });
    await read(a);
    await a.has(card.id, '全换了');
    await sleep(700);
    await cardIn(a, card.id).getByRole('button', { name: '只留这句话' }).tap();
    await a.has(card.id, '先问合作方');
    await sleep(500);
    await pick(a, card.id, 'yes').tap();
    await sleep(500);
    ok('new words, a comment, then an option: the comment does not open the options early', disk(card.id) === ':先问合作方', disk(card.id));
  });
  // A page that stays open for days has to get the repaired version too, but not under his hands.
  const newer = async (a) => {
    a.loads = 0;
    a.on('load', () => { a.loads += 1; });
    await a.route('**/api/state', async (r) => {
      const headers = { ...r.request().headers() };
      delete headers['if-none-match'];
      const got = await r.fetch({ headers });
      await r.fulfill({ response: got, json: { ...(await got.json()), page: 'another version' } });
    });
  };
  const later = (a, minutes) => a.evaluate((m) => { const real = Date.now.bind(Date); Date.now = () => real() + m * 60000; }, minutes);
  await story('a new version, he is away', async (own) => {
    const many = [1, 2, 3, 4, 5].map(() => ask()), a = await own({ ...PHONE });
    await pick(a, many[3].id, 'yes').scrollIntoViewIfNeeded();
    await a.touchscreen.tap(5, 300);
    await look(); // his own scrolling is reported a moment later
    const was = await a.spot(pick(a, many[3].id, 'yes'));
    await newer(a);
    await later(a, 11);
    await Promise.all([a.waitForEvent('load'), read(a)]);
    await pick(a, many[3].id, 'yes').waitFor();
    await sleep(700);
    const now = await a.spot(pick(a, many[3].id, 'yes'));
    ok('a new version, he is away: the page loads it, and he finds the place where he was', Math.abs(now.y - was.y) < 4, `${was.y} ${now.y}`);
    await later(a, 11);
    await read(a);
    await sleep(700);
    ok('a new version, he is away: once, not again and again', a.loads === 1, String(a.loads));
  });
  await story('a new version, the page moved itself', async (own) => {
    const above = ask(), here = ask(), a = await own({ ...PHONE });
    await pick(a, here.id, 'yes').scrollIntoViewIfNeeded();
    await look();
    await later(a, 11);
    const y = await a.evaluate(() => scrollY);
    put({ ...above, what: '示例：上面这一条的文字变长了。'.repeat(12) });
    await read(a);
    await a.waitForFunction((was) => scrollY > was, y);
    await look();
    await newer(a);
    const back = a.waitForEvent('load').then(() => true, () => false);
    await read(a);
    ok('a new version, the page moved itself: that is no sign that he is here', await back);
  });
  await story('a new version, he is here', async (own) => {
    const card = ask(), a = await own();
    await newer(a);
    await later(a, 11);
    await a.mouse.click(5, 300);
    await read(a);
    await sleep(700);
    ok('a new version, he is here: nothing is loaded under his hands', a.loads === 0, String(a.loads));
    await a.card(card.id).locator('textarea').fill('先问合作');
    await a.card(card.id).locator('textarea').press('End');
    await later(a, 30);
    await read(a);
    await sleep(700);
    ok('a new version, he is here: nor while his sentence is half written', a.loads === 0 && await a.evaluate(() => document.activeElement.value) === '先问合作', String(a.loads));
    a.how = 'abort';
    await pick(a, card.id, 'yes').click();
    await a.has(card.id, '没');
    await a.evaluate(() => document.activeElement.blur());
    await later(a, 60);
    await read(a);
    await sleep(700);
    ok('a new version, he is here: nor while a click has not arrived', a.loads === 0, String(a.loads));
  });
  await story('the same version', async (own) => {
    ask();
    const a = await own();
    a.loads = 0;
    a.on('load', () => { a.loads += 1; });
    await later(a, 60);
    await read(a);
    await sleep(700);
    ok('the same version: a page that is left alone stays', a.loads === 0, String(a.loads));
  });
  await story('a slow double click', async (own) => {
    const first = ask(), next = ask(), a = await own();
    await pick(a, first.id, 'yes').click();
    await a.line(first.id).waitFor();
    await look(); // longer than the page takes a moved button for a wrong one
    await pick(a, next.id, 'no').scrollIntoViewIfNeeded();
    const at = await a.spot(pick(a, next.id, 'no'));
    await a.mouse.move(at.x, at.y);
    await a.mouse.down({ clickCount: 2 });
    await a.mouse.up({ clickCount: 2 });
    await sleep(500);
    ok('a slow double click: its second half is no answer to the question that came under the mouse', disk(next.id) === '' && disk(first.id) === 'yes', disk(next.id));
    await a.mouse.click(at.x, at.y);
    await a.line(next.id).waitFor();
    ok('a slow double click: and the next click counts', disk(next.id) === 'no', disk(next.id));
  });
  await story('改 under a moving finger', async (own) => {
    const above = ask({ title: '示例：上面的一条' }), one = ask(), two = ask(), a = await own({ ...PHONE });
    for (const c of [one, two]) { await pick(a, c.id, 'yes').tap(); await a.line(c.id).waitFor(); await look(); }
    await a.evaluate((i) => {
      scrollTo(0, 0);
      const button = () => document.querySelector(`#cards [data-card="${i}"] [data-act="change"]`), top = button().getBoundingClientRect().top;
      const timer = setInterval(() => {
        if (Math.abs(button().getBoundingClientRect().top - top) < 5) return;
        clearInterval(timer);
        button().dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 1 }));
        window.pressed = true;
      }, 5);
    }, two.id);
    withdraw(above.id);
    await read(a);
    await a.waitForFunction(() => window.pressed);
    await sleep(100);
    ok('改 that has just moved under his finger does not open', await a.locator('#cards .slot .panel').count() === 0);
  });

  // ─── A click that never arrived, found when he comes back ───
  await story('a lost no, answered elsewhere', async (own) => {
    const { id } = ask(), a = await own();
    a.how = 'abort';
    await pick(a, id, 'no').click();
    await a.card(id).locator('.retry').waitFor();
    await a.close();
    await elsewhere(id, 'yes');
    const b = await own({ context: a.context() }), row = b.row(id);
    await row.waitFor();
    ok('a lost no, answered elsewhere: the row says that his click does not count', disk(id) === 'yes' && (await row.textContent()).includes('你点过「不同意」') && (await row.textContent()).includes('没有记上'), await row.textContent());
  });
  await story('a lost no, withdrawn', async (own) => {
    const card = ask({ title: '示例：没来得及答的一条' }), { id } = card, a = await own();
    a.how = 'abort';
    await pick(a, id, 'no').click();
    await a.card(id).locator('.retry').waitFor();
    await a.close();
    withdraw(id);
    const b = await own({ context: a.context() }), row = b.row(id);
    await b.reload();
    await b.waitForSelector('#rest span');
    const said = await row.count() ? await row.textContent() : 'no row';
    ok('a lost no, withdrawn: the page says what became of it', said.includes(card.title) && said.includes('你点过「不同意」') && said.includes('撤回'), said);
    if (!await row.count()) return;
    await look();
    await row.getByRole('button', { name: '知道了' }).click();
    await b.reload();
    await b.waitForSelector('#rest span');
    ok('a lost no, withdrawn: and once is enough', await row.count() === 0);
  });

  // ─── A comment that did not get through ───
  await story('a failed comment, emptied', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE }), box = cardIn(a, id).locator('textarea');
    a.how = 'abort';
    await box.fill('这句话不要了');
    await cardIn(a, id).getByRole('button', { name: '只留这句话' }).tap();
    await a.card(id).locator('.retry').waitFor();
    a.how = 'ok';
    await box.fill('');
    await look();
    await a.card(id).locator('.retry').tap();
    await sleep(300);
    ok('a failed comment, emptied: the button does what it says', await a.card(id).locator('.retry').count() === 0 && await pick(a, id, 'yes').isEnabled(), await cardIn(a, id).locator('.status').textContent());
    await a.reload();
    await a.waitForSelector('#rest span');
    ok('a failed comment, emptied: and it does not come back', await a.card(id).locator('.retry').count() === 0 && disk(id) === '');
  });
  await story('a failed comment under a refusal', async (own) => {
    const { id } = ask(), a = await own();
    await cardIn(a, id).locator('textarea').fill('还想说的一句');
    board('take', id, '--answer', await elsewhere(id, 'yes'), '--lane', 'demo');
    await read(a);
    await a.has(id, '有人照着在做');
    await look();
    a.how = 'abort';
    await cardIn(a, id).getByRole('button', { name: '只留这句话' }).click();
    await a.card(id).locator('.retry').waitFor();
    ok('a failed comment under a refusal: both are said', (await cardIn(a, id).textContent()).includes('有人照着在做'), await cardIn(a, id).locator('.status').textContent());
  });
  await story('a comment on an old row', async (own) => {
    const a = await own({ ...PHONE }), id = 'd11';
    await a.locator('#decided-more').tap();
    await look();
    await a.row(id).locator('[data-act="comment"]').tap();
    await a.row(id).locator('textarea').fill('给老问题补一句');
    await a.locator('#decided-more').tap();
    await look();
    await a.row(id).getByRole('button', { name: '记下这句话' }).tap();
    for (let i = 0; i < 20 && !disk(id); i += 1) await sleep(100);
    await sleep(500);
    ok('a comment on a row older than the newest eight: it stays and says 已记下', disk(id) === ':给老问题补一句' && await a.row(id).count() === 1 && (await a.row(id).textContent()).includes('✓ 已记下'), `${disk(id)}, ${await a.row(id).count()} rows`);
  });

  // ─── The keyboard, and the groups ───
  await story('改, Tab, Enter', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'yes').click();
    await a.line(id).locator('[data-act="change"]').focus();
    await look();
    await a.keyboard.press('Enter');
    await a.line(id).locator('[data-now]').waitFor();
    await a.keyboard.press('Tab');
    await sleep(100);
    await a.keyboard.press('Enter');
    await sleep(600);
    ok('改, Tab, Enter: a quick hand is not ignored', disk(id) === 'yes | no', disk(id));
  });
  await story('a line and its group', async (own) => {
    const c = [ask({ group: '今天' }), ask({ group: '今天' }), ask({ group: '今天' })], late = ask({ group: '可以等的' }), a = await own();
    await pick(a, c[1].id, 'yes').click();
    await a.line(c[1].id).waitFor();
    put({ ...c[0], group: '可以等的' }); // the question that stood above the line goes to another group
    await read(a);
    await a.waitForFunction(([x, y]) => { const l = [...document.querySelectorAll('#cards [data-card]')].map((n) => n.dataset.card); return l.indexOf(x) > l.indexOf(y); }, [c[0].id, c[2].id]);
    const heads = await a.locator('#cards .group h3').allTextContents();
    ok('a line stays in its own group, and each group stands once', heads.length === 2 && new Set(heads.map((t) => t.split(' ')[0])).size === 2, `${heads.join(' / ')}; ${late.id}`);
  });

  ok('no script error', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
