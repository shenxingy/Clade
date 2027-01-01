// The page moves, a question is taken back, a key is held, a reply comes late: how a careful
// reader made the page save, lose or hide something that he did not mean. The rules: only the
// button he aimed at counts, a refusal stays in sight, his words are never out of reach, and
// the page does not jump under his eyes. More on lost replies and two screens: clicks.mjs.
//   PLAYWRIGHT_CORE=... node board/tests/browser/moves.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';

const { ok, sleep, look, board, answers, put, ask, withdraw, read, disk, elsewhere, cardIn, pick, story, counted, PHONE, finish } = await stories('moves.mjs', 18851);

try {
  // ─── An old question that has no options ───
  await story('an old question without options', async (own) => {
    const next = ask(), a = await own({ ...PHONE }), id = 'old-words';
    await look();
    await a.row(id).locator('[data-act="comment"]').tap();
    await a.row(id).locator('textarea').fill('补一句给老问题');
    await a.row(id).getByRole('button', { name: '记下这句话' }).tap();
    await a.has(id, '✓ 已记下');
    ok('an old question without options takes a comment', disk(id) === ':补一句给老问题', disk(id));
    await a.locator('#tabs a', { hasText: '正在做' }).tap();
    await a.waitForSelector('.view[data-view="doing"]:not([hidden])');
    await a.locator('#tabs a').nth(0).tap();
    await look();
    await pick(a, next.id, 'no').tap();
    await a.line(next.id).waitFor();
    ok('and after it the tabs still turn, and a new question can be answered', disk(next.id) === 'no', disk(next.id));
  });

  // ─── A refusal stays when he sends his words alone ───
  for (const [name, meanwhile, says, offers] of [
    ['withdrawn', async (id) => withdraw(id), '撤回', []],
    ['taken', async (id) => board('take', id, '--answer', await elsewhere(id, 'yes'), '--lane', 'demo'), '有人', []],
    ['answered elsewhere', (id) => elsewhere(id, 'no'), '「不同意」', ['改成「同意」', '改成「先放着」']],
  ]) {
    await story(`${name}, then his words alone`, async (own) => {
      const { id } = ask(), a = await own({ ...PHONE }), before = name === 'withdrawn' ? '' : name === 'taken' ? 'yes | ' : 'no | ';
      await cardIn(a, id).locator('textarea').fill('这句话我想留下');
      await meanwhile(id);
      await read(a);
      await cardIn(a, id).locator('.notice').waitFor();
      await look();
      await cardIn(a, id).getByRole('button', { name: '只留这句话' }).tap();
      await a.waitForFunction((i) => [...document.querySelectorAll(`[data-card="${i}"] blockquote`)].some((q) => q.textContent === '这句话我想留下'), id);
      await look();
      await read(a);
      await look();
      const live = await a.card(id).locator('[data-choice]:visible:enabled').allTextContents();
      ok(`${name}, then his words alone: they are saved, and the refusal still stands`,
        disk(id) === `${before}:这句话我想留下` && (await a.card(id).first().textContent()).includes(says) && live.join() === offers.join(), `disk ${disk(id)}, live ${live.join()}`);
      if (!offers.length) return;
      ok(`${name}: the standing answer can be kept`, await a.card(id).getByRole('button', { name: '就用那个答案' }).isVisible());
      await a.card(id).getByRole('button', { name: offers[0] }).tap();
      await a.line(id).waitFor();
      ok(`${name}: and replaced by the button that says so`, disk(id) === 'no | :这句话我想留下 | yes', disk(id));
    });
  }

  // ─── The page moves a button away under his finger ───
  const COMMENT = 'a comment that was just saved', BANNER = 'the banner on top';
  // `news` is what the page shows from then on; by it the moment is known.
  for (const [name, news, move] of [
    [COMMENT, '先问合作方', async (a, card) => {
      await cardIn(a, card.id).getByRole('button', { name: '只留这句话' }).tap();
    }],
    ['longer words', '写到第二行去了', async (a, card) => {
      put({ ...card, what: '三个都能做。另外还有一句刚补上的话，说的是做完以后要等一天才看得到，写到第二行去了，再补几个字，第三行。' });
      await read(a);
    }],
    ['another recommendation', '示例：换了推荐', async (a, card) => {
      put({ ...card, title: '示例：换了推荐', recommended: 'no' });
      await read(a);
    }],
    [BANNER, '连不上了', async (a) => { await a.deaf(true); await read(a); }],
  ]) {
    await story(`moved by ${name}`, async (own) => {
      const card = ask(), a = await own({ ...PHONE, height: 844 }), no = pick(a, card.id, 'no');
      if (name === COMMENT) { await cardIn(a, card.id).locator('textarea').fill(news); await a.evaluate(() => document.activeElement.blur()); }
      if (name !== BANNER) await no.scrollIntoViewIfNeeded(); // the banner moves things only while the page is at its top
      const aim = await a.spot(no);
      await a.evaluate(() => document.addEventListener('click', (e) => { window.tap = { at: performance.now(), on: e.target.closest('[data-choice]')?.dataset.choice }; }, true));
      const moment = a.waitForFunction(([i, t]) => { const b = document.querySelector(`#cards [data-card="${i}"] [data-choice="no"]`); return !b.disabled && document.body.innerText.includes(t) && performance.now(); }, [card.id, news]);
      await Promise.all([moment, move(a, card)]);
      const since = await (await moment).jsonValue(), now = await a.spot(no);
      await a.touchscreen.tap(aim.x, aim.y);
      await sleep(600);
      const tap = await a.evaluate(() => window.tap), said = answers().filter((x) => x.card === card.id && x.choice).map((x) => x.choice).join();
      const moved = Math.abs(now.y - aim.y) + Math.abs(now.x - aim.x) > 3;
      // A button that was held in its place was hit as he meant it.
      ok(`moved by ${name}: a tap at the old place does not count`, moved ? said === '' && !!tap.on && tap.on !== 'no' : ['', 'no'].includes(said),
        `saved ${said || 'nothing'}; moved ${Math.round(now.y - aim.y)} px, hit ${tap.on} after ${Math.round(tap.at - since)} ms`);
      if (said) return;
      if (/words|recommendation/.test(name)) await sleep(3100); // time to read them
      await no.tap();
      await a.line(card.id).waitFor();
      ok(`moved by ${name}: a moment later the button works`, /(^|\| )no$/.test(disk(card.id)), disk(card.id));
    });
  }

  // ─── His words under a question that was taken back while the page was away ───
  /** The question stands among the decided ones, his words in an open box, and one tap saves them. */
  const reachable = async (what, a, card, text) => {
    const row = a.row(card.id), box = row.locator('textarea');
    await row.waitFor();
    const shown = await box.count() === 1;
    ok(`${what}: its title and his words are there, in an open box`, shown && (await row.textContent()).includes(card.title) && await box.inputValue() === text, `${shown ? 'open' : 'no box'}: ${await row.textContent()}`);
    if (!shown) return;
    await look();
    await row.getByRole('button', { name: '记下这句话' }).click();
    for (let i = 0; i < 20 && !disk(card.id); i += 1) await sleep(100);
    ok(`${what}: and one tap saves them`, disk(card.id) === `:${text}`, disk(card.id));
  };
  await story('withdrawn while the page was shut', async (own) => {
    const card = ask({ title: '示例：写到一半的一条' }), a = await own();
    await cardIn(a, card.id).locator('textarea').fill('写了很久的一段话');
    await a.close();
    withdraw(card.id);
    await reachable('withdrawn while the page was shut', await own({ context: a.context() }), card, '写了很久的一段话');
  });
  await story('withdrawn, and he says 知道了', async (own) => {
    const card = ask({ title: '示例：开着的时候被撤回' }), a = await own({ ...PHONE });
    await cardIn(a, card.id).locator('textarea').fill('还想说的一句');
    withdraw(card.id);
    await read(a);
    await a.has(card.id, '刚被撤回');
    await look();
    await cardIn(a, card.id).getByRole('button', { name: '知道了' }).tap();
    await reachable('withdrawn, and he says 知道了', a, card, '还想说的一句');
  });
  await story('a draft under an old answer', async (own) => {
    const a = await own();
    await a.locator('#decided-more').click();
    await look();
    await a.row('d11').locator('[data-act="comment"]').click();
    await a.row('d11').locator('textarea').fill('给老问题写的一句');
    await a.reload();
    await a.waitForSelector('#rest span');
    const row = a.row('d11');
    ok('a draft under an answer older than the newest eight is in sight after a reload', await row.count() === 1 && await row.isVisible() && (await row.textContent()).includes('有一段话写了还没发'), `${await row.count()} rows`);
  });

  // ─── The words change while he has some of them marked ───
  await story('words marked with the mouse', async (own) => {
    const card = ask({ title: '示例：删掉旧的测试文件吗？', what: '只删测试文件，正式的一个都不动。' }), { id } = card, a = await own();
    await cardIn(a, id).locator('dd').first().scrollIntoViewIfNeeded();
    const dd = await cardIn(a, id).locator('dd').first().boundingBox();
    await a.mouse.move(dd.x + 4, dd.y + 12);
    await a.mouse.down();
    await a.mouse.move(dd.x + 120, dd.y + 12, { steps: 4 });
    await a.mouse.up();
    put({ ...card, title: '示例：删掉旧的正式文件吗？', what: '正式的文件会全部删掉，不能恢复。' });
    await read(a);
    await sleep(900);
    const shown = await cardIn(a, id).locator('h3').textContent();
    await pick(a, id, 'yes').click();
    await sleep(500);
    ok('words marked with the mouse: a click under the old words is not saved for the new ones', shown === card.title && disk(id) === '', `shown ${shown}, disk ${disk(id)}`);
    await a.has(id, '没有记：这个问题的文字');
    await a.has(id, '正式的文件会全部删掉');
    ok('words marked with the mouse: he is told, and sees the new words', await cardIn(a, id).locator('h3').textContent() === '示例：删掉旧的正式文件吗？');
    await sleep(3100); // time to read them
    await pick(a, id, 'yes').click();
    await a.line(id).waitFor();
    ok('words marked with the mouse: the next click counts', disk(id) === 'yes', disk(id));
  });

  // ─── A slow line, and he has read on ───
  await story('a slow reply while he reads on', async (own) => {
    const ids = [1, 2, 3, 4].map((i) => ask({ title: `示例：往下读的第 ${i} 条` }).id), a = await own({ ...PHONE });
    const later = a.locator(`#cards [data-card="${ids[3]}"]`);
    a.how = 2000;
    await pick(a, ids[0], 'yes').tap();
    await sleep(300);
    await later.evaluate((e) => e.scrollIntoView({ block: 'start' }));
    await sleep(200);
    let was = (await a.spot(later)).top;
    await a.line(ids[0]).waitFor();
    await sleep(300);
    let moved = (await a.spot(later)).top - was;
    ok('a slow reply: what he reads by then stays where it is', Math.abs(moved) <= 5 && disk(ids[0]) === 'yes', `moved ${Math.round(moved)} px`);
    // The same, but he is in another part when it comes.
    await pick(a, ids[1], 'yes').tap();
    await a.locator('#tabs a', { hasText: '正在做' }).tap();
    await a.waitForSelector('.view[data-view="doing"]:not([hidden])');
    await a.evaluate(() => scrollTo(0, 600));
    was = await a.evaluate(() => scrollY);
    await a.waitForFunction((i) => document.querySelector(`#cards .saved[data-card="${i}"]`), ids[1]);
    await sleep(300);
    moved = await a.evaluate(() => scrollY) - was;
    ok('a slow reply: another part does not jump either', was > 300 && Math.abs(moved) <= 5, `from ${Math.round(was)} by ${Math.round(moved)} px`);
  });

  // ─── The keyboard alone ───
  await story('Enter, three times', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'no').focus();
    let opened = 0;
    for (let i = 0; i < 3; i += 1) { await a.keyboard.press('Enter'); await sleep(250); opened += await a.line(id).locator('[data-choice]').count(); }
    await sleep(400);
    ok('Enter three times on 不同意 is one answer, no', disk(id) === 'no', disk(id));
    ok('and does not open 改, to which the page had taken the keyboard', opened === 0);
  });
  await story('Enter, held', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'no').focus();
    let opened = 0;
    for (const ms of [500, ...Array(20).fill(35)]) { await a.keyboard.down('Enter'); await sleep(ms); opened += await a.line(id).locator('[data-choice]').count(); }
    await a.keyboard.up('Enter');
    await sleep(400);
    ok('Enter held on 不同意 is one answer, no', disk(id) === 'no', disk(id));
    ok('and one press: 改 is not opened by it', opened === 0);
  });
  await story('改 by keyboard', async (own) => {
    const { id } = ask(), a = await own();
    await pick(a, id, 'no').click();
    await a.line(id).locator('[data-act="change"]').focus();
    await look();
    await a.keyboard.press('Enter');
    await a.line(id).locator('[data-choice]').first().waitFor();
    ok('改 by keyboard: the focus is on the answer that stands', await a.evaluate(() => document.activeElement?.dataset.choice) === 'no', await a.evaluate(() => document.activeElement?.textContent.slice(0, 40)));
    await pick(a, id, 'no').focus();
    await look();
    await a.keyboard.press('Enter');
    await sleep(500);
    ok('改 by keyboard: the answer that stands, pressed again without a word, saves nothing and closes the box',
      disk(id) === 'no' && await a.card(id).locator('[data-choice]').count() === 0, `disk ${disk(id)}`);
  });

  // ─── His click was saved, its reply was lost, and a later answer stands ───
  await story('his lost click, then an answer elsewhere', async (own) => {
    const { id } = ask(), a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await cardIn(a, id).locator('textarea').fill('我的理由');
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.retry').waitFor();
    await elsewhere(id, 'later');
    await a.deaf(false);
    await read(a);
    await a.has(id, '「先放着」');
    const told = await a.card(id).first().textContent(), box = a.card(id).locator('textarea');
    ok('his lost click, then an answer elsewhere: told that the first one is kept too', told.includes('你先前那一下也记着') && !told.includes('没有记上'), told.slice(-150));
    ok('his lost click, then an answer elsewhere: his words are not left to be sent twice', (await box.count() === 0 || await box.first().inputValue() === '') && disk(id) === 'yes:我的理由 | later', disk(id));
  });

  // ─── Taken back, and asked again ───
  await story('asked again', async (own) => {
    const card = ask(), { id } = card, a = await own({ ...PHONE });
    await cardIn(a, id).locator('textarea').fill('我的话');
    withdraw(id);
    await read(a);
    await a.has(id, '刚被撤回');
    put({ ...card, title: '示例：撤回以后又问' });
    await read(a);
    await a.has(id, '示例：撤回以后又问');
    const live = await cardIn(a, id).locator('[data-choice]:visible:enabled').allTextContents();
    ok('asked again: the note is gone, the options are there, his words too', await cardIn(a, id).locator('.notice').count() === 0 && live.length === 3 && await cardIn(a, id).locator('textarea').inputValue() === '我的话',
      `${live.join()}; ${await cardIn(a, id).locator('.status').textContent()}`);
    await look();
    await sleep(3000); // time to read the new title
    await pick(a, id, 'yes').tap();
    await a.line(id).waitFor();
    ok('asked again: and it can be answered', disk(id) === 'yes:我的话', disk(id));
  });

  // ─── He types on while the page finds his lost answer ───
  await story('typing on', async (own) => {
    const { id } = ask(), a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await cardIn(a, id).locator('textarea').fill('先问合作方');
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.retry').waitFor();
    await cardIn(a, id).locator('textarea').focus();
    await a.keyboard.press('End');
    await a.keyboard.type('，还有价格');
    for (let i = 0; i < 2; i += 1) await a.keyboard.press('ArrowLeft');
    await a.deaf(false);
    await read(a);
    await a.line(id).waitFor();
    await a.keyboard.type('最高');
    ok('typing on while his lost answer is found: the next keys arrive at the same place', await a.line(id).locator('textarea').inputValue() === '先问合作方，还有最高价格', await a.line(id).locator('textarea').inputValue());
  });

  // ─── One odd row, and one odd part ───
  await story('one odd row', async (own) => {
    const { id } = ask(), a = await own(), known = counted.problems.length;
    await a.route('**/api/state', async (r) => {
      const got = await r.fetch();
      if (got.status() !== 200) return r.fulfill({ response: got });
      const state = await got.json();
      state.decided[0].comments = 5;
      state.lanes.body = { lanes: 5 };
      return r.fulfill({ response: got, json: state });
    });
    await a.reload();
    await a.waitForSelector('#tabs a');
    await cardIn(a, id).waitFor();
    ok('one odd row: the page says that something is missing, and shows the rest', (await a.textContent('#offline')).includes('有一处内容没能显示出来') && await a.locator('#decided > li').count() > 3 && await a.locator('.way').count() > 0, await a.textContent('#offline'));
    await look();
    await pick(a, id, 'no').click();
    await a.line(id).waitFor();
    ok('one odd row: and a click is saved and shown', disk(id) === 'no', disk(id));
    ok('one odd row: the fault stands in the console', counted.problems.length > known);
    // Its last reports of the fault that was meant may still be under way: they come before the page is closed.
    await a.unrouteAll({ behavior: 'ignoreErrors' });
    await a.close();
    counted.problems.length = known;
  });

  ok('no script error', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
