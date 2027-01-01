// 问这一段: he asks about one part of a question. The part's name stands in the comment box, he writes behind it, and
// the lane is told both. A part that he named and wrote nothing about is never sent.
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core [ENGINE=webkit] [ONLY='part of a name'] node board/tests/browser/ask.mjs SCRATCH [PORT]
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { stories } from './stories.mjs';
const { ok, sleep, look, reach, board, cardIn, pick, run, counted, PHONE, finish, ask, put, withdraw, read, disk, elsewhere, story } = await stories('ask.mjs', 18893);
const DESK = { viewport: { width: 1440, height: 900 } };
const FULL = { how: '示例：先看报告，再选。', more: [{ title: '花盆要花多少', text: '示例：一个 3 元。' }, { title: '标签上「喜阴」是什么意思', text: '示例：一段说明。' }] };
const part = (a, id, name) => cardIn(a, id).locator(`[data-ask="${name}"]`);
const box = (a, id) => cardIn(a, id).locator('textarea');
const alone = (a, id) => cardIn(a, id).getByRole('button', { name: /^(只留这句话|先问这一句)$/ });
const hint = (a, id) => cardIn(a, id).locator('.panel .hint').innerText();
const note = (a) => a.evaluate(() => { const n = document.getElementById('toast'); return n && !n.hidden ? n.innerText : ''; });
const told = (id) => readFileSync(path.join(run, 'shared/log.md'), 'utf8').split('\n').filter((l) => l.includes(` ${id}:`) || l.includes(` ${id}, `));
/** Pressed and written: the answers take no press for a second after 问这一段, for a phone brings its keyboard then. */
const ready = async () => { await sleep(1000); await look(); };
/** He goes to a part and presses its button: with a finger, with the mouse. */
const press = async (a, id, name, how = 'click') => { await part(a, id, name).scrollIntoViewIfNeeded(); await look(); await part(a, id, name)[how](); };

try {
  for (const [where, size, how] of [['phone', { ...PHONE }, 'tap'], ['desktop', DESK, 'click']]) {
    await story(`ask about a part, ${where}`, async (own) => {
      const { id } = ask(FULL), a = await own(size);
      ask();
      await press(a, id, '这是什么', how);
      const at = await box(a, id).evaluate((t) => {
        const r = t.getBoundingClientRect(), bar = document.getElementById('tabs').getBoundingClientRect(), low = bar.top > innerHeight / 2 ? bar.top : innerHeight;
        return { text: t.value, mine: document.activeElement === t, caret: t.selectionStart === t.value.length && t.selectionEnd === t.value.length, seen: r.height > 0 && r.top >= 0 && r.bottom <= low, shown: t.scrollHeight - t.clientHeight };
      });
      ok(`ask about a part, ${where}: its name stands in the box and he can write`, at.text === '问「这是什么」：' && at.mine && at.caret, JSON.stringify(at));
      ok(`ask about a part, ${where}: the box is in sight, above the tabs`, at.seen && at.shown <= 1, JSON.stringify(at));
      ok(`ask about a part, ${where}: nothing is sent, and there is nothing to send yet`, disk(id) === '' && await alone(a, id).isDisabled());
      const stood = await a.spot(alone(a, id));
      await a.keyboard.type('这盆花放哪儿好');
      ok(`ask about a part, ${where}: the button to send it is in sight`, await alone(a, id).evaluate((b) => { const r = b.getBoundingClientRect(), bar = document.getElementById('tabs').getBoundingClientRect(); return r.height > 0 && r.bottom <= (bar.top > innerHeight / 2 ? bar.top : innerHeight); }) && Math.abs((await a.spot(alone(a, id))).top - stood.top) <= 1);
      await ready();
      await alone(a, id)[how]();
      await a.has(id, '已记下');
      ok(`ask about a part, ${where}: saved with the name of the part, and the question stays open`, disk(id) === ':问「这是什么」：这盆花放哪儿好' && await pick(a, id, 'yes').isVisible(), disk(id));
      ok(`ask about a part, ${where}: the box is empty again, his words stand above it`, await box(a, id).inputValue() === '' && (await cardIn(a, id).locator('.said').innerText()).includes('问「这是什么」：这盆花放哪儿好'));
      const line = told(id);
      ok(`ask about a part, ${where}: the lane reads which part`, line.length === 1 && line[0].includes(`COMMENTED ${id}: "问「这是什么」：这盆花放哪儿好"`), line.join(' / '));
    });
  }
  for (const [where, size] of [['phone', { ...PHONE }], ['desktop', DESK]]) {
    await story(`what sends a question, ${where}`, async (own) => {
      const { id } = ask(FULL), a = await own(size), state = async () => `${await alone(a, id).innerText()} | ${await hint(a, id)}`;
      await press(a, id, '我的建议');
      const first = await state(), stood = await alone(a, id).boundingBox();
      await a.keyboard.type('要花多少');
      const then = await state(), stands = await alone(a, id).boundingBox();
      ok(`what sends a question, ${where}: one button, before and after he writes, and no word about the answers above`, first === '先问这一句 | 写在后面，再点这里。' && then === '先问这一句 | 点这里发出去，不用先选。', `${first} / ${then}`);
      ok(`what sends a question, ${where}: it stays where it was`, ['x', 'y', 'width'].every((k) => Math.abs(stood[k] - stands[k]) <= 1), JSON.stringify([stood, stands]));
      await box(a, id).fill('我同意');
      ok(`what sends a question, ${where}: his own words alone go with an answer`, await state() === '只留这句话 | 点上面的选项，这句话会一起记下。', await state());
      await press(a, id, '我的建议');
      ok(`what sends a question, ${where}: he had written before, and has asked nothing yet`, await state() === '只留这句话 | 写在后面，再点这里。' && await box(a, id).inputValue() === '我同意\n问「我的建议」：', await state());
      await box(a, id).pressSequentially('要');
      ok(`what sends a question, ${where}: he had written before, and now asks`, await state() === '先问这一句 | 点这里发出去，不用先选。', await state());
    });
  }
  await story('what a screen reader says', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    const name = await part(a, id, '我的建议').getAttribute('aria-label');
    await press(a, id, '我的建议');
    const told = await box(a, id).evaluate((t) => document.getElementById(t.getAttribute('aria-describedby'))?.textContent);
    ok('what a screen reader says: the words on the button, then the part', name === '问这一段：「我的建议」', name);
    ok('what a screen reader says: in the box, how his question goes out', told === '写在后面，再点这里。', told);
  });
  await story('every heading has the button', async (own) => {
    const { id } = ask(FULL), a = await own({ ...PHONE });
    for (const s of await cardIn(a, id).locator('details.long > summary').all()) await s.tap();
    const seen = await a.evaluate((i) => {
      const c = document.querySelector(`#cards [data-card="${i}"]`);
      return { heads: [...c.querySelectorAll('dt, details.long > summary')].map((n) => n.firstChild.textContent), asks: [...c.querySelectorAll('[data-ask]')].map((b) => b.dataset.ask), words: [...new Set([...c.querySelectorAll('[data-ask]')].map((b) => b.textContent))], names: new Set([...c.querySelectorAll('[data-ask]')].map((b) => b.getAttribute('aria-label'))).size };
    }, id);
    ok('every heading has the button, and it names its own', seen.heads.length === 7 && seen.heads.join() === seen.asks.join() && seen.words.join() === '问这一段' && seen.names === 7, JSON.stringify(seen));
    await press(a, id, '标签上「喜阴」是什么意思', 'tap');
    ok('a part whose name has quotes in it', await box(a, id).inputValue() === '问「标签上『喜阴』是什么意思」：', await box(a, id).inputValue());
  });
  await story('the button in a fold, desktop', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), fold = cardIn(a, id).locator('details.long').first();
    await fold.locator('summary').click();
    const edge = (n) => { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect().right; }, b = await fold.locator('.ask').evaluate(edge), t = await part(a, id, '这是什么').evaluate(edge);
    ok('the button in a fold, desktop: it stands at the right edge, as beside every heading', Math.abs(b - t) <= 1, `${b} / ${t}`);
  });
  for (const [where, size] of [['phone', { ...PHONE }], ['desktop', DESK]]) {
    await story(`a finger finds it, ${where}`, async (own) => {
      const sources = [{ label: 'TASK-1', url: 'https://example.com/task-1' }], ids = [ask({ ...FULL, sources }).id, ask({ sources, recommend: '示例：一行。', what: `示例：${'这几行写到最右边。'.repeat(9)}` }).id], a = await own(size);
      await a.evaluate(`window.reach = ${reach}`);
      const bad = await a.evaluate((ids) => ids.flatMap((i) => {
        const card = document.querySelector(`#cards [data-card="${i}"]`), out = [];
        for (const d of card.querySelectorAll('details')) d.open = true;
        const all = [...card.querySelectorAll('[data-ask]')];
        if (all.length !== card.querySelectorAll('dt, details.long').length) out.push(`${all.length} buttons`);
        for (const b of all) { const high = window.reach(b); if (high < (innerWidth < 720 ? 43.5 : 24)) out.push(`${b.dataset.ask}: ${high}`); }
        for (const n of [...card.querySelectorAll('a, summary, textarea, button:not([data-ask])')].filter((x) => x.getClientRects().length)) {
          n.scrollIntoView({ block: 'center' });
          const r = n.getBoundingClientRect();
          for (const x of [r.left + 4, r.left + r.width / 2, r.right - 4]) for (const y of [r.top + 2, r.bottom - 2]) if (document.elementFromPoint(x, y)?.closest('[data-ask]')) out.push(`covers ${n.textContent || n.localName}`);
        }
        // Nor the letters that he may want to mark: a line of text is 26 px high, and its letters stand 6 px inside.
        for (const n of card.querySelectorAll('dt, dd, .long > p')) {
          n.scrollIntoView({ block: 'center' });
          const words = document.createRange();
          words.selectNodeContents(n.firstChild);
          for (const r of words.getClientRects()) for (const x of [r.left + 2, r.left + r.width / 2, r.right - 2]) for (const y of [r.top + 3, r.bottom - 3]) if (document.elementFromPoint(x, y)?.closest('[data-ask]')) out.push(`covers the words ${n.firstChild.textContent.slice(0, 12)}`);
        }
        return out;
      }), ids);
      ok(`a finger finds it, ${where}: high enough, and it covers nothing else that he presses or marks`, bad.length === 0, [...new Set(bad)].join());
    });
  }

  // ─── A name alone is no word of his ───
  await story('a name and nothing behind it', async (own) => {
    const { id } = ask(FULL), a = await own({ ...PHONE });
    await press(a, id, '我的建议', 'tap');
    await ready();
    await pick(a, id, 'yes').tap();
    await a.line(id).waitFor();
    ok('a name and nothing behind it: his answer is saved without it', disk(id) === 'yes', disk(id));
  });
  await story('another part instead', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), text = () => box(a, id).inputValue();
    await press(a, id, '这是什么');
    await press(a, id, '我的建议');
    ok('another part instead: only the one he wants now stands there', await text() === '问「我的建议」：', await text());
    await press(a, id, '我的建议');
    ok('the same part twice: it stands there once', await text() === '问「我的建议」：', await text());
    await box(a, id).evaluate((t) => t.setSelectionRange(0, 0));
    await press(a, id, '我的建议');
    await a.keyboard.type('多少');
    ok('the same part twice: he writes behind it, wherever he was in the box', await text() === '问「我的建议」：多少', await text());
  });
  await story('two parts at once', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await box(a, id).fill('先说一句。');
    await press(a, id, '这是什么');
    await a.keyboard.type('这盆花放哪儿好');
    await press(a, id, '不说话会怎样');
    await press(a, id, '我的建议');
    await a.keyboard.type('要花多少');
    await ready();
    await alone(a, id).click();
    await a.has(id, '已记下');
    ok('two parts at once: each with its own words, and no empty one', disk(id) === ':先说一句。\n问「这是什么」：这盆花放哪儿好\n问「我的建议」：要花多少', disk(id));
    ok('two parts at once: one line for the lane', told(id).length === 1 && told(id)[0].includes('"先说一句。 问「这是什么」：这盆花放哪儿好 问「我的建议」：要花多少"'), told(id).join(' / '));
  });
  await story('his words on the next line', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await press(a, id, '这是什么');
    await a.keyboard.press('Enter');
    await a.keyboard.type('写在下一行');
    await ready();
    await pick(a, id, 'later').click();
    await a.line(id).waitFor();
    ok('his words on the next line: they keep the name of the part', disk(id) === 'later:问「这是什么」：\n写在下一行', disk(id));
  });
  for (const [what, text, saved] of [
    ['a space before it', ' 问「我的建议」：', ''],
    ['on the line of his own words', '先说一句。问「我的建议」： ', '先说一句。'],
    ['two of them', '问「这是什么」：\n问「我的建议」：', ''],
    ['words behind the second only', '先说一句。\n问「这是什么」：\n问「我的建议」：要花多少', '先说一句。\n问「我的建议」：要花多少'],
    ['a name that is no heading here', '问「价格」：\n问「时间」：', '问「价格」：\n问「时间」：'],
  ]) {
    await story(`put there by hand: ${what}`, async (own) => {
      const { id } = ask(FULL), a = await own(DESK);
      await box(a, id).fill(text);
      await look();
      await pick(a, id, 'yes').click();
      await a.line(id).waitFor();
      ok(`put there by hand: ${what}`, disk(id) === (saved ? `yes:${saved}` : 'yes'), disk(id));
    });
  }
  for (const [what, more] of [['other words', { more: [{ title: '花盆和泥土要花多少', text: '示例：一个 3 元。' }] }], ['another label', { options: [{ id: 'yes', label: '就这么办' }, { id: 'no', label: '不同意' }], recommended: 'yes' }]]) {
    await story(`the heading gets ${what}`, async (own) => {
      const card = ask(FULL), { id } = card, a = await own(DESK), name = more.more ? '花盆要花多少' : '点「同意」会怎样';
      if (more.more) await cardIn(a, id).locator('details.long > summary').first().click();
      await press(a, id, name);
      put({ ...card, ...more });
      await read(a);
      await a.waitForFunction(([i, n]) => !document.querySelector(`#cards [data-card="${i}"] [data-ask="${n}"]`), [id, name]);
      ok(`the heading gets ${what}: the old name is still no word of his`, await alone(a, id).isDisabled());
      await sleep(3100); // the words are new to him
      await pick(a, id, 'yes').click();
      await a.line(id).waitFor();
      ok(`the heading gets ${what}: and it is not saved`, disk(id) === 'yes', disk(id));
    });
  }
  await story('done by hand, a part of it', async (own) => {
    const { id } = ask({ ...FULL, by_hand: true }), a = await own(DESK);
    await press(a, id, '怎么做');
    await ready();
    await pick(a, id, 'part').click();
    await a.has(id, '已记下');
    ok('done by hand, a part of it: the name alone is not what is left', disk(id) === 'part' && /he did not say what is left|nothing was said about what is left/.test(told(id)[0]), `${disk(id)} ${told(id).join()}`);
    ok('done by hand, a part of it: the name goes with the answer', await box(a, id).inputValue() === '', await box(a, id).inputValue());
  });

  // ─── The keyboard, the double tap, words that change ───
  await story('Enter on the button', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await part(a, id, '这是什么').focus();
    await a.keyboard.press('Enter');
    await a.keyboard.type('一');
    ok('Enter on the button: it adds no line of its own', await box(a, id).inputValue() === '问「这是什么」：一', JSON.stringify(await box(a, id).inputValue()));
  });
  await story('Cmd+Enter in the comment of a question', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), send = () => box(a, id).press('Control+Enter');
    await box(a, id).focus();
    await send();
    await press(a, id, '这是什么');
    await send();
    await sleep(300);
    ok('Cmd+Enter in the comment of a question: nothing written, or only the name of a part, is not sent', !a.sent.length && disk(id) === '', JSON.stringify(a.sent));
    await a.keyboard.type('一');
    await box(a, id).press('Enter');
    await a.keyboard.type('二');
    await send();
    await a.has(id, '已记下');
    ok('Cmd+Enter in the comment of a question: his words go out, no answer is chosen, the question stays', disk(id) === ':问「这是什么」：一\n二' && !a.sent[0].choice && a.sent.length === 1 && await pick(a, id, 'yes').isVisible(), JSON.stringify([disk(id), a.sent]));
  });
  await story('Enter held down on the button', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await part(a, id, '这是什么').focus();
    for (let i = 0; i < 4; i += 1) await a.keyboard.down('Enter');
    await a.keyboard.up('Enter');
    await a.keyboard.type('一');
    ok('Enter held down on the button: one press, and no empty lines', await box(a, id).inputValue() === '问「这是什么」：一', JSON.stringify(await box(a, id).inputValue()));
  });
  /** Counts in the page the time from one press to the next: a slow machine is no fault of the page. */
  const clocked = (a) => a.evaluate(() => { window.presses = []; addEventListener('pointerdown', (e) => { presses.push(performance.now()); window.hit = e.target.closest?.('[data-choice]')?.dataset.choice; }, true); visualViewport.addEventListener('resize', () => { window.resized = performance.now(); }); });
  for (const wait of [100, 500, 850]) {
    await story(`the keyboard lifts an answer under his finger, ${wait} ms`, async (own) => {
      const { id } = ask();
      ask();
      const a = await own({ ...PHONE }), b = part(a, id, '我的建议');
      await b.scrollIntoViewIfNeeded();
      await ready();
      await clocked(a);
      const at = await a.spot(b);
      await a.touchscreen.tap(at.x, at.y);
      // What an iPhone does by itself a moment later: the page moves until his box stands above the keyboard.
      // Only at the end of the wait, because WebKit first brings the caret back into sight (after about 35 ms).
      const under = await a.evaluate(async ({ i, x, y, wait }) => {
        const yes = document.querySelector(`#cards [data-card="${i}"] [data-choice="yes"]`), mid = () => { const r = yes.getBoundingClientRect(); return r.top + r.height / 2; };
        await new Promise((done) => { const go = () => (performance.now() - presses[0] >= wait ? done() : setTimeout(go, 5)); go(); });
        scrollBy(0, mid() - y);
        return document.elementFromPoint(x, y)?.closest('[data-choice]')?.dataset.choice;
      }, { i: id, x: at.x, y: at.y, wait });
      if (!under) throw new Error('no answer came under his finger');
      await a.touchscreen.tap(at.x, at.y);
      const { apart, hit } = await a.evaluate(() => ({ apart: Math.round(presses[1] - presses[0]), hit: window.hit }));
      if (hit !== 'yes') throw new Error(`the second press fell on ${hit}, not on the answer`);
      if (apart >= 1000) throw new Error(`the machine was too slow for this check: ${apart} ms`);
      await sleep(700);
      ok(`the keyboard lifts an answer under his finger, ${wait} ms: none is saved`, disk(id) === '' && await box(a, id).inputValue() === '问「我的建议」：', `${under} after ${apart} ms: ${disk(id)} ${await box(a, id).inputValue()}`);
    });
  }
  await story('the keyboard goes away', async (own) => {
    const { id } = ask(FULL), a = await own({ ...PHONE }), yes = pick(a, id, 'yes');
    await press(a, id, '我的建议', 'tap');
    await a.keyboard.type('要花多少');
    await a.setViewportSize({ width: 390, height: 400 });
    await yes.scrollIntoViewIfNeeded();
    await ready();
    await clocked(a);
    await a.setViewportSize({ width: 390, height: 710 });
    await a.waitForFunction(() => window.resized);
    const at = await a.spot(yes);
    await a.touchscreen.tap(at.x, at.y);
    const apart = await a.evaluate(() => Math.round(presses[0] - resized)), says = await note(a), none = disk(id);
    if (apart >= 600) throw new Error(`the machine was too slow for this check: ${apart} ms`);
    await sleep(500);
    await yes.tap();
    await a.line(id).waitFor();
    ok('the keyboard goes away: what stands elsewhere now takes no press, he is told, and the next one counts', says.includes('没有记') && none === '' && disk(id) === 'yes:问「我的建议」：要花多少', `${apart} ms, note "${says}", then "${none}", now ${disk(id)}`);
  });
  await story('he thinks again, with the mouse', async (own) => {
    const { id } = ask(), a = await own(DESK), yes = pick(a, id, 'yes');
    await box(a, id).evaluate((n) => n.closest('.card').scrollIntoView({ block: 'center' }));
    await look();
    const was = await a.spot(yes), from = await a.spot(part(a, id, '我的建议'));
    await a.mouse.click(from.x, from.y);
    const moved = Math.abs((await a.spot(yes)).top - was.top);
    if (moved > 4) throw new Error(`the answer moved by ${moved} px`);
    await a.mouse.click(was.x, was.y);
    await a.line(id).waitFor();
    ok('he thinks again, with the mouse: nothing has moved, and his click counts at once', disk(id) === 'yes', disk(id));
  });
  await story('a finger, and no keyboard comes', async (own) => {
    const { id } = ask(), a = await own({ ...DESK, hasTouch: true }), yes = pick(a, id, 'yes');
    await box(a, id).evaluate((n) => n.closest('.card').scrollIntoView({ block: 'center' }));
    await look();
    const was = await a.spot(yes), from = await a.spot(part(a, id, '我的建议'));
    await clocked(a);
    await a.touchscreen.tap(from.x, from.y);
    await a.touchscreen.tap(was.x, was.y);
    const { apart, hit } = await a.evaluate(() => ({ apart: Math.round(presses[1] - presses[0]), hit: window.hit })), says = await note(a), moved = Math.abs((await a.spot(yes)).top - was.top);
    if (hit !== 'yes' || moved > 4) throw new Error(`the second press fell on ${hit}, the answer moved by ${moved} px`);
    if (apart >= 1000) throw new Error(`the machine was too slow for this check: ${apart} ms`);
    ok('a finger, and no keyboard comes: he is not told that the page has moved', disk(id) === '' && says.includes('键盘') && says.includes('没有记') && !says.includes('刚动过'), says);
    await sleep(500);
    await a.touchscreen.tap(was.x, was.y);
    await a.line(id).waitFor();
    ok('a finger, and no keyboard comes: his next press counts', disk(id) === 'yes', disk(id));
  });
  await story('a part below it got other words', async (own) => {
    const card = ask(FULL), { id } = card, a = await own(DESK), first = part(a, id, '我的建议');
    await ready();
    const top = (await a.spot(first)).top;
    put({ ...card, if_yes: '示例：换过的一段。\n它有四行。\n第三行。\n第四行。' });
    await read(a);
    await a.has(id, '换过的一段');
    await sleep(150);
    const stood = Math.abs((await a.spot(first)).top - top) <= 4, low = part(a, id, '不说话会怎样');
    await low.click();
    const refused = await note(a), none = await box(a, id).inputValue();
    await first.click();
    ok('a part below it got other words: the button that moved takes no press, the one that stood does', stood && refused.includes('没有记') && none === '' && await box(a, id).inputValue() === '问「我的建议」：', `stood ${stood}, note ${refused}, box "${none}" then "${await box(a, id).inputValue()}"`);
  });

  // ─── Reload, another tab, a lost reply ───
  await story('an answer is still on its way', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await look();
    a.how = 1500;
    await pick(a, id, 'yes').click();
    await part(a, id, '我的建议').click();
    const says = await note(a);
    await a.line(id).waitFor();
    ok('an answer is still on its way: he is told that, and not to press again', says.includes('你选的还在保存') && !says.includes('再点') && disk(id) === 'yes', says);
  });
  await story('an answer did not arrive', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await look();
    a.how = 'abort';
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.retry').waitFor();
    await press(a, id, '我的建议');
    const hint = async () => [await cardIn(a, id).locator('.hint').innerText(), await alone(a, id).isVisible()];
    const [says, there] = await hint();
    ok('an answer did not arrive: no word about a button that is not there', !says.includes('点这里') || there, says);
  });
  await story('his words did not arrive, and he takes them out', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await press(a, id, '这是什么');
    await a.keyboard.type('这盆花');
    await ready();
    a.how = 'abort';
    await alone(a, id).click();
    await a.card(id).locator('.retry').waitFor();
    await box(a, id).fill('问「这是什么」：');
    const says = await cardIn(a, id).locator('.status').innerText();
    ok('his words did not arrive, and he takes them out: the page says that none of his stand there, not that the box is empty', says.includes('没有你写的话') && !says.includes('没有字'), says);
  });
  await story('the last words are still on their way', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await press(a, id, '这是什么');
    await a.keyboard.type('第一问');
    await ready();
    a.how = 1500;
    await alone(a, id).click();
    await part(a, id, '我的建议').click();
    const says = await note(a), then = await box(a, id).inputValue();
    await a.has(id, '已记下');
    ok('the last words are still on their way: he is told, and nothing is mixed into them', says.includes('还在保存') && then === '问「这是什么」：第一问' && disk(id) === ':问「这是什么」：第一问', `note "${says}", box "${then}", disk ${disk(id)}`);
    await press(a, id, '我的建议');
    ok('the last words are still on their way: afterwards the press counts', await box(a, id).inputValue() === '问「我的建议」：');
  });
  for (const [where, size] of [['phone', { ...PHONE }], ['desktop', DESK]]) {
    await story(`a long text in the box, ${where}`, async (own) => {
      const { id } = ask(FULL), a = await own(size);
      await box(a, id).fill(Array.from({ length: 50 }, (_, i) => `第 ${i + 1} 行`).join('\n'));
      await press(a, id, '这是什么');
      const low = await a.evaluate((i) => { const at = (q) => document.querySelector(`#cards [data-card="${i}"] ${q}`).getBoundingClientRect().bottom, bar = document.getElementById('tabs').getBoundingClientRect().top; return { text: at('textarea'), send: at('.send'), end: bar > innerHeight / 2 ? bar : innerHeight }; }, id);
      ok(`a long text in the box, ${where}: the line he writes in and the button are in sight`, low.text > 60 && low.send <= low.end, JSON.stringify(low));
    });
  }
  await story('reload and another tab', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() });
    await a.bringToFront();
    await press(a, id, '这是什么');
    await sleep(200);
    ok('another tab: a name alone does not come over', await box(b, id).inputValue() === '');
    await a.reload();
    await cardIn(a, id).waitFor();
    ok('reload: a name alone is gone', await box(a, id).inputValue() === '', await box(a, id).inputValue());
    await press(a, id, '这是什么');
    await a.keyboard.type('还在吗');
    await a.reload();
    await cardIn(a, id).waitFor();
    ok('reload: his words are there, with the name of the part', await box(a, id).inputValue() === '问「这是什么」：还在吗' && await box(b, id).inputValue() === '问「这是什么」：还在吗', await box(a, id).inputValue());
  });
  await story('his own words in two tabs', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() });
    await a.bringToFront();
    await box(a, id).fill('先说一句。');
    await b.bringToFront();
    await b.waitForFunction((i) => document.querySelector(`#cards [data-card="${i}"] textarea`).value === '先说一句。', id);
    await sleep(3100); // his words have come into this box by themselves, and what stands under it has moved
    await press(b, id, '这是什么');
    await sleep(200);
    const two = [await box(a, id).inputValue(), await box(b, id).inputValue()];
    ok('his own words in two tabs: the name alone stays where he pressed', two[0] === '先说一句。' && two[1] === '先说一句。\n问「这是什么」：', JSON.stringify(two));
    await a.bringToFront();
    await ready();
    await pick(a, id, 'yes').click();
    await a.line(id).waitFor();
    ok('his own words in two tabs: his click on the first one counts at once', disk(id) === 'yes:先说一句。', disk(id));
  });
  await story('words from the other tab, then a part', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() });
    await b.bringToFront();
    await box(b, id).fill('那一页的话');
    await a.bringToFront();
    await a.waitForFunction((i) => document.querySelector(`#cards [data-card="${i}"] textarea`).value === '那一页的话', id);
    await press(a, id, '这是什么');
    await ready();
    await pick(a, id, 'yes').click();
    const says = await note(a), none = disk(id);
    ok('words from the other tab, then a part: he is still told before they are sent', says.includes('你在另一页写了「那一页的话」') && none === '', `${says} / ${none}`);
  });
  for (const mine of ['', '甲']) {
    await story(`the other tab, while this one saves${mine && ' his words'}`, async (own) => {
      const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() });
      await a.bringToFront();
      if (mine) await box(a, id).fill(mine);
      await look();
      await a.unrouteAll({ behavior: 'ignoreErrors' });
      await a.route('**/api/say', async (r) => { await sleep(1500); await r.abort().catch(() => {}); });
      await pick(a, id, 'yes').click();
      await b.bringToFront();
      await box(b, id).fill(`${mine}先等等`);
      await a.bringToFront();
      await a.card(id).locator('.retry').waitFor();
      await press(a, id, '这是什么');
      await sleep(200);
      const [there, here] = [await box(b, id).inputValue(), await box(a, id).inputValue()];
      ok(`the other tab, while this one saves${mine && ' his words'}: a press here erases nothing`, there === `${mine}先等等` && here === `${mine}先等等\n问「这是什么」：`, `${there} / ${here}`);
    });
  }
  /** The reply to what tab `a` sends comes a second and a half late. */
  const late = async (a) => { await a.unrouteAll({ behavior: 'ignoreErrors' }); await a.route('**/api/say', async (r) => { await sleep(1500); await r.continue().catch(() => {}); }); };
  await story('he asks in the other tab, while this one saves', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() }), kept = () => b.evaluate((i) => localStorage.getItem(`board.draft.${i}`), id);
    await a.bringToFront();
    await box(a, id).fill('甲');
    await late(a);
    await look();
    await alone(a, id).click();
    await b.bringToFront();
    await press(b, id, '我的建议');
    const before = await box(b, id).inputValue();
    await a.has(id, '已记下');
    await sleep(300);
    ok('he asks in the other tab, while this one saves: what is saved goes, the part he asked for stays', before === '甲\n问「我的建议」：' && await box(b, id).inputValue() === '问「我的建议」：' && !await kept(), `${before} / ${await box(b, id).inputValue()} / ${await kept()} / ${await cardIn(a, id).locator('.panel').innerText()}`);
    await b.keyboard.type('要花多少');
    await sleep(3000); // his box has lost a line without his doing, and the button below it has moved
    await look();
    await alone(b, id).click();
    await b.has(id, '已记下');
    ok('he asks in the other tab, while this one saves: the lane reads which part', disk(id) === ':甲 | :问「我的建议」：要花多少', disk(id));
  });
  await story('he goes on in the other tab, and this one saves', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() });
    await a.bringToFront();
    await box(a, id).fill('甲');
    await late(a);
    await look();
    await alone(a, id).click();
    await b.bringToFront();
    await box(b, id).fill('甲先等等');
    await a.bringToFront();
    await a.has(id, '已记下');
    const here = await box(a, id).inputValue();
    await ready();
    await pick(a, id, 'yes').click();
    const says = await note(a);
    ok('he goes on in the other tab, and this one saves: he is told before those words go with an answer', here === '甲先等等' && says.includes('你在另一页写了「甲先等等」') && disk(id) === ':甲', `${here} / ${says} / ${disk(id)}`);
  });
  await story('the reply is lost, and a reading finds it', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await box(a, id).fill('这盆花');
    await look();
    a.how = 'lost';
    await a.deaf(true);
    await alone(a, id).click();
    await a.card(id).locator('.retry').waitFor();
    await press(a, id, '我的建议');
    await a.deaf(false);
    await read(a);
    await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .retry`), id);
    await a.keyboard.type('要花多少');
    ok('the reply is lost, and a reading finds it: the part he asks for keeps its name', disk(id) === ':这盆花' && await box(a, id).inputValue() === '问「我的建议」：要花多少', `${disk(id)} / ${await box(a, id).inputValue()}`);
  });
  await story('words from the other tab are sent, and the reply is lost', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), b = await own({ context: a.context() });
    await b.bringToFront();
    await box(b, id).fill('甲');
    await a.bringToFront();
    await a.waitForFunction((i) => document.querySelector(`#cards [data-card="${i}"] textarea`).value === '甲', id);
    await look();
    a.how = 'lost';
    await a.deaf(true);
    await alone(a, id).click();
    await a.card(id).locator('.retry').waitFor();
    await press(a, id, '我的建议');
    await a.deaf(false);
    await read(a);
    await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .retry`), id);
    await sleep(3100); // the reading has moved the buttons
    await pick(a, id, 'yes').click();
    await sleep(500);
    ok('words from the other tab are sent, and the reply is lost: they are gone from the box, and nothing holds up his answer', disk(id) === ':甲 | yes', `${disk(id)} ${await note(a)}`);
  });
  await story('the reply to his answer is lost, and a reading finds it', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await look();
    a.how = 'lost';
    await a.deaf(true);
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.retry').waitFor();
    a.how = 'ok';
    await press(a, id, '我的建议');
    await a.deaf(false);
    await read(a);
    await a.line(id).waitFor();
    await a.keyboard.type('要花多少');
    const text = await a.evaluate(() => document.activeElement.value);
    ok('the reply to his answer is lost, and a reading finds it: he can write on where he was', disk(id) === 'yes' && text === '问「我的建议」：要花多少', `${disk(id)} / ${text}`);
  });
  await story('the reply is lost, and he asks for the same part again', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await box(a, id).fill('先说一句。');
    await press(a, id, '我的建议');
    await ready();
    a.how = 'lost';
    await a.deaf(true);
    await alone(a, id).click();
    await a.card(id).locator('.retry').waitFor();
    await press(a, id, '我的建议');
    await a.deaf(false);
    await read(a);
    await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .retry`), id);
    ok('the reply is lost, and he asks for the same part again: its name stays', disk(id) === ':先说一句。' && await box(a, id).inputValue() === '问「我的建议」：', `${disk(id)} / ${await box(a, id).inputValue()}`);
  });
  await story('the reply is lost', async (own) => {
    const { id } = ask(FULL), a = await own({ ...PHONE });
    await press(a, id, '这是什么', 'tap');
    await a.keyboard.type('这盆花');
    await ready();
    a.how = 'lost';
    await a.deaf(true);
    await alone(a, id).tap();
    await a.card(id).locator('.retry').waitFor();
    a.how = 'ok';
    await part(a, id, '我的建议').scrollIntoViewIfNeeded();
    await ready();
    await part(a, id, '我的建议').tap(); // a name alone changes nothing about the try
    await ready();
    await a.card(id).locator('.retry').tap();
    await a.has(id, '已记下');
    ok('the reply is lost: sent again it is still one comment', disk(id) === ':问「这是什么」：这盆花', disk(id));
    ok('the reply is lost: what was sent stands in the box no more', await box(a, id).inputValue() === '' && !await alone(a, id).isVisible(), await box(a, id).inputValue());
  });

  // ─── When there is nobody to ask, or nobody who may ask ───
  await story('taken back', async (own) => {
    const { id } = ask(FULL), a = await own(DESK), first = part(a, id, '这是什么');
    await pick(a, id, 'yes').scrollIntoViewIfNeeded();
    await ready();
    const before = await first.isVisible();
    await a.sat();
    withdraw(id);
    await read(a);
    await a.has(id, '刚被撤回');
    ok('taken back: the buttons to ask are gone', before && !await first.isVisible());
  });
  await story('taken back, a part is named', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await press(a, id, '这是什么');
    await a.locator('h1').click(); // he has left the box
    await pick(a, id, 'yes').scrollIntoViewIfNeeded();
    await a.sat();
    withdraw(id);
    await read(a);
    await a.has(id, '刚被撤回');
    ok('taken back, a part is named: no box, and nothing that asks him to write', !await box(a, id).isVisible() && !await alone(a, id).isVisible() && !/写在后面|你写的话还在/.test(await cardIn(a, id).innerText()), await cardIn(a, id).innerText());
  });
  await story('taken back, and he has read it', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await box(a, id).fill('先说一句。');
    await press(a, id, '点「同意」会怎样');
    await a.sat();
    withdraw(id);
    await read(a);
    await a.has(id, '刚被撤回');
    await ready();
    await cardIn(a, id).getByRole('button', { name: '知道了' }).click();
    const row = a.row(id);
    await row.locator('textarea').waitFor();
    await sleep(3100);
    await row.getByRole('button', { name: '记下这句话' }).click();
    await sleep(700);
    ok('taken back, and he has read it: his words are sent without the empty name', disk(id) === ':先说一句。', disk(id));
  });
  await story('somebody works on it', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    await box(a, id).fill('还有');
    board('take', id, '--answer', await elsewhere(id, 'yes'), '--lane', 'demo');
    await read(a);
    await a.has(id, '有人照着在做');
    await press(a, id, '这是什么');
    await a.keyboard.type('什么时候好');
    await ready();
    await alone(a, id).click();
    await a.waitForFunction(() => true);
    await sleep(500);
    ok('somebody works on it: he can still ask', disk(id).endsWith(':还有\n问「这是什么」：什么时候好'), disk(id));
  });
  await story('a reader who is not Kim', async (own) => {
    const { id } = ask(FULL), a = await own({ ...DESK, login: 'lee' });
    ok('a reader who is not Kim has no such button', await cardIn(a, id).locator('dt').count() === 5 && await cardIn(a, id).locator('[data-ask]').count() === 0);
  });
  await story('copied words', async (own) => {
    const { id } = ask(FULL), a = await own(DESK);
    const copied = await a.evaluate((i) => { const d = document.querySelector(`#cards [data-card="${i}"] .body dl`); getSelection().selectAllChildren(d); return getSelection().toString(); }, id);
    ok('copied words hold no button', copied.includes('这是什么') && !copied.includes('问这一段') && await part(a, id, '这是什么').count() === 1, copied.slice(0, 80));
  });
  ok('no error on the page', counted.problems.length === 0, counted.problems.join(' / '));
  await finish();
} catch (e) { await finish(e); }
