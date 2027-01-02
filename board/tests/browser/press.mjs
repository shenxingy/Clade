// Which press counts. An answer is saved only for the button he aimed at and for words he had time
// to read; a press that does not count is said in the note next to the buttons, which moves
// nothing; and a press that is meant is never swallowed. Each fault stands beside the case in which
// the same press has to count. The presses are real ones, with the mouse, a finger or a key, and
// they wait for nothing. What the page does to his place: still.mjs and moves.mjs.
//   PLAYWRIGHT_CORE=... node board/tests/browser/press.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';

const { ok, sleep, board, answers, put, ask, withdraw, read, disk, elsewhere, cardIn, pick, story, counted, PHONE, finish } = await stories('press.mjs', 18881);

const TALL = { ...PHONE, height: 1400 }; // two questions and the list on top at once
const HARMLESS = { title: '示例：删掉旧的测试文件吗？', what: '只删测试文件，正式的一个都不动。' };
const HARMFUL = { title: '示例：删掉旧的正式文件吗？', what: '删掉正式文件，再也找不回来了哦。' };
const NOT_COUNTED = /没有记(?!录)/, READ_FIRST = /看一遍再点/;
const READING = 3150; // ms after which new words can be answered, and a button that was moved takes a press
const LINE = '写到这里先停一下，再想一想。';

// ─── A hand ──────────────────────────────────────────────────────────

const listen = (a) => a.evaluate(() => {
  window.hits = [];
  addEventListener('click', (e) => {
    const on = e.target.closest('button, a') || e.target;
    window.hits.push({ at: performance.now(), count: e.detail, card: on.closest('[data-card]')?.dataset.card || '', choice: on.dataset.choice || '', on: on.matches('button, a') ? on.textContent : on.tagName });
  }, true);
});
const tell = (name, fn) => story(name, (own) => fn(async (o = {}) => {
  const a = await own(o);
  a.finger = !!o.hasTouch;
  await listen(a);
  return a;
}));
/** One press on the middle of a thing where it stands now, or at a place. It waits for nothing, and tells what it hit. */
const press = async (a, what, count = 1) => {
  const p = 'x' in what ? what : await a.spot(what), n = await a.evaluate(() => window.hits.length);
  if (a.finger) await a.touchscreen.tap(p.x, p.y);
  else { await a.mouse.move(p.x, p.y); await a.mouse.down({ clickCount: count }); await a.mouse.up({ clickCount: count }); }
  await a.waitForFunction((k) => window.hits.length > k, n, { timeout: 800 }).catch(() => {});
  return a.evaluate((k) => window.hits[k] || { at: performance.now(), count: 0, card: '', choice: '', on: 'nothing' }, n);
};
/** He scrolls until it stands at this part of the window. */
const into = (a, what, part = 0.6) => what.evaluate((n, q) => scrollBy(0, n.getBoundingClientRect().top - innerHeight * q), part);
/** All times are read from the page's own clock. */
const until = (a, t) => a.evaluate((x) => new Promise((done) => { setTimeout(done, Math.max(0, x - performance.now())); }), t);
/** When a question shows this text. */
const shows = async (a, id, text) => (await a.waitForFunction(([i, t]) => [...document.querySelectorAll(`#cards [data-card="${i}"]`)].some((n) => n.textContent.includes(t)) && performance.now(), [id, text])).jsonValue();
/** A question can not be answered any more. */
const gone = (a, id) => a.waitForFunction((i) => ![...document.querySelectorAll(`#cards [data-card="${i}"] [data-choice]`)].some((b) => !b.disabled && b.getClientRects().length), id);
/** When a button leaves the place where it stands now. Awaited before the change, so that it is measured
    before it; what it gives back is asked after the change. */
const leaves = async (a, what) => {
  await what.evaluate((n) => {
    window.left = new Promise((done, no) => {
      const top = n.getBoundingClientRect().top, from = performance.now(), look = () => {
        if (Math.abs(n.getBoundingClientRect().top - top) > 4) done(performance.now());
        else if (performance.now() - from > 3000) no(new Error('the button was not moved'));
        else requestAnimationFrame(look);
      };
      look();
    });
    window.left.catch(() => {}); // it is asked for later
  });
  return () => a.evaluate(() => window.left);
};
/** The buttons of all questions have stood still for so long. */
const rest = (a, ms = 650) => a.evaluate((need) => new Promise((done) => {
  const at = () => [...document.querySelectorAll('#cards [data-choice]')].map((b) => Math.round(b.getBoundingClientRect().top)).join();
  let last = at(), since = performance.now();
  const timer = setInterval(() => {
    if (at() !== last) { last = at(); since = performance.now(); } else if (performance.now() - since >= need) { clearInterval(timer); done(); }
  }, 20);
}), ms);

// ─── What he is told, and what is saved ──────────────────────────────

/** The note over the page, whole in the window. In brackets: where the page says it instead, or that nothing in sight does. */
const note = (a, why) => a.evaluate((re) => {
  const text = (n) => (n?.getClientRects().length && getComputedStyle(n).visibility === 'visible' && Number(getComputedStyle(n).opacity) > 0.5 ? n.innerText.trim() : '');
  const t = document.getElementById('toast'), r = t?.getBoundingClientRect();
  if (text(t) && getComputedStyle(t).position === 'fixed' && r.top >= 0 && r.bottom <= innerHeight) return text(t);
  const all = [...document.querySelectorAll('.page p')].map(text), other = all.find((s) => new RegExp(re).test(s)) || all.find((s) => /没有记(?!录)|看一遍/.test(s));
  return other ? `(no note, but in a question: ${other})` : '(nothing in sight)';
}, why.source);
const says = (said, why) => !said.startsWith('(') && why.test(said);
const told = async (a, why) => {
  for (let i = 0; ; i += 1) { const said = await note(a, why); if (says(said, why) || i > 8) return said; await sleep(50); }
};
/** A press that must not count: it was on that question, nothing new is on the disk, and the note says why. */
const refused = async (what, a, id, hit, since, why, before = '') => {
  const said = await told(a, why);
  await sleep(200);
  const now = disk(id);
  ok(what, now === before && says(said, why) && hit.card === id, `saved ${now || 'nothing'}, by a press on ${hit.card} ${hit.on} after ${Math.round(hit.at - since)} ms; said: ${said}`);
  return now === before;
};
/** What is on the disk for a question, as soon as it is what we wait for. */
const saved = async (id, want) => {
  for (let i = 0; i < 12 && disk(id) !== want; i += 1) await sleep(80);
  return disk(id);
};
const counts = async (what, id, want) => { const now = await saved(id, want); ok(what, now === want, `saved ${now || 'nothing'}`); };

try {
  // ─── Words that he can not have read ───
  await tell('asked again in other words', async (own) => {
    const card = ask(HARMLESS), { id } = card, a = await own({ ...PHONE }), yes = pick(a, id, 'yes');
    withdraw(id);
    await read(a);
    await gone(a, id);
    put({ ...card, ...HARMFUL });
    await read(a);
    const since = await shows(a, id, HARMFUL.title);
    await into(a, yes);
    await until(a, since + 700);
    if (!await refused('asked again in other words: a tap after 0.7 s is not saved, and he is told to read', a, id, await press(a, yes), since, READ_FIRST)) return;
    await until(a, since + READING);
    await press(a, yes);
    await counts('asked again in other words: three seconds after it came the same tap counts', id, 'yes');
  });
  await tell('withdrawn under his finger', async (own) => {
    const long = { what: '这一段写得很长，他在手机上要滚动才能看完。'.repeat(8), if_yes: '分两步走，每一步都能退回去。'.repeat(8), recommend: '先做第一步，第二步等回信再定。'.repeat(5) };
    const all = [{}, long, long, {}].map((more) => ask(more)), { id } = all[1], a = await own({ ...PHONE }), yes = pick(a, id, 'yes');
    await into(a, yes);
    const aim = await a.spot(yes);
    withdraw(id);
    await read(a);
    await gone(a, id);
    await sleep(700);
    const hit = await press(a, aim);
    await sleep(300);
    const now = all.map((c) => `${c.id}: ${disk(c.id) || 'nothing'}`).join(', ');
    ok('withdrawn under his finger: a tap 0.7 s later answers no other question', all.every((c) => !disk(c.id)), `he aimed at ${id}, hit ${hit.card} ${hit.on}; saved ${now}`);
  });
  await tell('a brand-new question', async (own) => {
    const known = ask();
    const a = await own(TALL), one = ask({ title: '示例：刚来的一条' }), two = ask({ title: '示例：一起来的一条' });
    await read(a);
    const since = await shows(a, two.id, '一起来的一条'), yes = pick(a, one.id, 'yes'), no = pick(a, two.id, 'no');
    await into(a, yes, 0.4);
    await until(a, since + 700);
    const first = await press(a, yes);
    if (await refused('a brand-new question: a tap after 0.7 s is not saved, and he is told to read', a, one.id, first, since, READ_FIRST)) {
      await until(a, first.at + 450);
      await refused('a brand-new question: pressing again is no shortcut', a, one.id, await press(a, yes), since, READ_FIRST);
    }
    await into(a, no);
    await until(a, since + 2300);
    await refused('a brand-new question: a tap after 2.3 s is not saved either', a, two.id, await press(a, no), since, READ_FIRST);
    await into(a, pick(a, known.id, 'later'), 0.4);
    await press(a, pick(a, known.id, 'later'));
    await counts('a brand-new question: it does not hold back the one above it, which he knows', known.id, 'later');
  });
  await tell('Enter on new words', async (own) => {
    const card = ask(HARMLESS), known = ask(), a = await own(), late = ask({ title: '示例：刚来的一条' });
    await pick(a, card.id, 'no').focus();
    put({ ...card, ...HARMFUL });
    await read(a);
    const since = await shows(a, late.id, '刚来的一条');
    await until(a, since + 400);
    await a.keyboard.press('Enter');
    await sleep(250);
    ok('Enter on new words: not saved', disk(card.id) === '', `saved ${disk(card.id)}`);
    await pick(a, late.id, 'no').focus();
    await until(a, since + 800);
    await a.keyboard.press('Enter');
    const hit = await a.evaluate(() => window.hits.at(-1));
    await refused('Enter on a brand-new question: not saved, and he is told to read', a, late.id, hit, since, READ_FIRST);
    await pick(a, known.id, 'later').focus();
    await a.keyboard.press('Enter');
    await counts('Enter on a question between them that he knows counts at once', known.id, 'later');
  });
  await tell('改成 under new words', async (own) => {
    const card = ask(HARMLESS), { id } = card, a = await own({ ...PHONE }), change = cardIn(a, id).getByRole('button', { name: '改成「不同意」' });
    await cardIn(a, id).locator('textarea').fill('先问一下');
    put({ ...card, ...HARMFUL });
    await elsewhere(id, 'yes');
    await read(a);
    await change.waitFor();
    const since = await shows(a, id, HARMFUL.title);
    await into(a, change);
    await until(a, since + 700);
    await refused('改成 under new words: a tap after 0.7 s is not saved, and he is told to read', a, id, await press(a, change), since, READ_FIRST, 'yes');
  });
  await tell('new words that move the button', async (own) => {
    const card = ask(HARMLESS), { id } = card, a = await own({ ...PHONE }), yes = pick(a, id, 'yes');
    await into(a, yes, 0.7);
    put({ ...card, ...HARMFUL, what: `${HARMFUL.what}删掉以后，网站要停一天，客户的照片也一起没有了，备份里也没有。` });
    await read(a);
    const since = await shows(a, id, HARMFUL.title);
    await until(a, since + 60);
    const first = await press(a, yes);
    if (!await refused('new words that move the button: a tap at once is told to read them, not only to press again', a, id, first, since, READ_FIRST)) return;
    await until(a, first.at + 500);
    await press(a, yes);
    await sleep(300);
    ok('new words that move the button: the next tap does not save them unread either', disk(id) === '', `saved ${disk(id)}`);
  });

  // ─── A click that never arrived, and other words since ───
  /** What the panel shows of such a click, before he does anything. */
  const lost = async (what, a, id) => {
    const p = await cardIn(a, id).locator('.panel').evaluate((n) => ({
      retry: [...n.querySelectorAll('button')].filter((b) => b.textContent.includes('再试一次') && b.getClientRects().length).length,
      marked: [...n.querySelectorAll('[aria-pressed="true"]')].map((b) => b.textContent).join(), words: n.querySelector('textarea').value, text: n.innerText.replace(/\s+/g, ' ') }));
    ok(`${what}: nothing is marked and no 再试一次 is offered`, !p.retry && !p.marked, `marked ${p.marked || 'nothing'}, 再试一次 ${p.retry}`);
    ok(`${what}: the page says that the words changed and it was not saved`, /(?<!有)没有(存上|记)/.test(p.text) && /改|换|变/.test(p.text), p.text.slice(-90));
    ok(`${what}: what he wrote is in the box`, p.words === '就按说的办', p.words);
  };
  const again = (a, id) => cardIn(a, id).getByRole('button', { name: '再试一次' });
  await tell('a lost click, then other words', async (own) => {
    const card = ask(HARMLESS), { id } = card, a = await own({ ...PHONE });
    a.how = 'abort';
    await press(a, (await into(a, pick(a, id, 'yes')), pick(a, id, 'yes')));
    await again(a, id).waitFor();
    a.how = 'ok';
    await cardIn(a, id).locator('textarea').fill('就按说的办');
    await into(a, again(a, id));
    const aim = await a.spot(again(a, id));
    put({ ...card, ...HARMFUL });
    await read(a);
    const since = await shows(a, id, HARMFUL.title);
    await until(a, since + 700);
    await lost('a lost click, then other words', a, id);
    const hit = await press(a, await again(a, id).count() ? again(a, id) : aim);
    await sleep(300);
    ok('a lost click, then other words: a tap where 再试一次 stood saves nothing', disk(id) === '', `saved ${disk(id)}, by a press on ${hit.on} after ${Math.round(hit.at - since)} ms`);
  });
  await tell('a lost click, other words while the page was shut', async (own) => {
    const card = ask(HARMLESS), { id } = card, a = await own();
    a.how = 'abort';
    await press(a, pick(a, id, 'yes'));
    await again(a, id).waitFor();
    await cardIn(a, id).locator('textarea').fill('就按说的办');
    await a.close();
    put({ ...card, ...HARMFUL, options: [{ id: 'yes', label: '删掉正式文件' }, { id: 'no', label: '不删' }] });
    const b = await own({ context: a.context() });
    await lost('a lost click, other words while the page was shut', b, id);
    if (await again(b, id).count()) {
      await press(b, again(b, id));
      await sleep(300);
      ok('a lost click, other words while the page was shut: it is not saved for the new ones', disk(id) === '', `saved ${disk(id)}, which is now ${answers().find((x) => x.card === id)?.label}`);
    }
    if (disk(id)) return;
    await press(b, pick(b, id, 'no'));
    await counts('a lost click, other words while the page was shut: he chooses again at once', id, 'no:就按说的办');
  });
  await tell('a lost click, the same words', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE });
    await into(a, pick(a, id, 'no'));
    a.how = 'abort';
    await press(a, pick(a, id, 'no'));
    await again(a, id).waitFor();
    a.how = 'ok';
    await a.reload();
    await again(a, id).waitFor();
    await listen(a);
    const marked = await cardIn(a, id).locator('[aria-pressed="true"]').allTextContents();
    await into(a, again(a, id));
    await press(a, again(a, id));
    await counts('a lost click, the same words: 再试一次 saves it with one tap', id, 'no');
    ok('a lost click, the same words: and his choice was marked', marked.join() === '不同意', marked.join());
  });

  // ─── A button that the page has moved ───
  /** The question on top loses its link, and at the top of the page what stands below it can only move up:
      by 52 px, which is one row of buttons. */
  const above = () => ask({ title: '示例：最上面的一条', sources: [{ label: '来源', url: 'https://example.com/source' }] });
  const shorten = async (a, card, what) => {
    const moment = await leaves(a, what);
    put({ ...card, sources: [] });
    await read(a);
    return moment();
  };
  await tell('moved by a reading', async (own) => {
    const top = above(), second = above(), { id } = ask(), a = await own({ ...PHONE, height: 2000 }), yes = pick(a, id, 'yes');
    await until(a, await shorten(a, top, yes) + 100);
    await press(a, yes); // refused; and then the button is moved once more
    const aim = { x: 120, y: (await a.spot(yes)).y }, since = await shorten(a, second, yes);
    await until(a, since + 2300);
    const hit = await press(a, aim);
    if (!await refused('moved by a reading: a tap where 同意 stood, 2.3 s later, does not answer with the button that came there', a, id, hit, since, NOT_COUNTED)) return;
    await until(a, hit.at + 500);
    const next = await press(a, aim);
    await counts('moved by a reading: he was told, and the second tap on the same button counts', id, next.choice);
  });
  await tell('told, and clicked again 0.45 s later', async (own) => {
    // The browser calls this the second half of a double click. The first one did not count, so it is none.
    const top = above(), { id } = ask(), a = await own({ viewport: { width: 1440, height: 1800 } }), no = pick(a, id, 'no'), since = await shorten(a, top, no);
    await until(a, since + 100);
    const hit = await press(a, no);
    if (!await refused('told, and clicked again 0.45 s later: the first click is refused', a, id, hit, since, NOT_COUNTED)) return;
    await until(a, hit.at + 440);
    await press(a, no, 2);
    await counts('told, and clicked again 0.45 s later: that one counts', id, 'no');
  });
  await tell('再试一次 that has just moved', async (own) => {
    const top = above(), { id } = ask(), a = await own({ ...PHONE, height: 2000 });
    a.how = 'abort';
    await press(a, pick(a, id, 'yes'));
    await again(a, id).waitFor();
    await rest(a);
    a.how = 'ok';
    const since = await shorten(a, top, again(a, id));
    await until(a, since + 100);
    const hit = await press(a, again(a, id));
    if (!await refused('再试一次 that has just moved: he may have aimed at another button, so it sends nothing', a, id, hit, since, NOT_COUNTED)) return;
    await until(a, hit.at + 500);
    await press(a, again(a, id));
    await counts('再试一次 that has just moved: the second tap sends it', id, 'yes');
  });
  await tell('the note', async (own) => {
    const places = (a) => a.evaluate(() => [...document.querySelectorAll('.page :is(h1, h2, h3, button, textarea, a, dd)')].filter((n) => n.getClientRects().length).map((n) => n.getBoundingClientRect().top));
    const apart = (x, y) => (x.length === y.length ? Math.round(Math.max(...x.map((v, i) => Math.abs(v - y[i])))) : `${x.length} things, then ${y.length}`);
    const top = above(), card = ask(HARMLESS), { id } = card, a = await own(TALL), yes = pick(a, id, 'yes');
    ask();
    const since = await shorten(a, top, yes);
    await until(a, since + 100);
    const before = await places(a), hit = await press(a, yes);
    await refused('the note: a tap 0.1 s after the page moved the button is told', a, id, hit, since, NOT_COUNTED);
    const during = await places(a);
    ok('the note moves nothing on the page', apart(before, during) === 0, `moved ${apart(before, during)} px`);
    const gap = await a.evaluate((i) => {
      const r = document.getElementById('toast')?.getBoundingClientRect(), b = document.querySelector(`#cards [data-card="${i}"] .options`).getBoundingClientRect();
      return r?.height && r.top >= 0 && r.bottom <= innerHeight ? Math.round(Math.max(b.top - r.bottom, r.top - b.bottom)) : null;
    }, id);
    ok('the note stands next to the buttons he is at', gap !== null && gap >= 0 && gap < 40, gap === null ? 'there is no note in sight' : `${gap} px from them`);
    let said = '', ms = 0;
    for (; ms < 7000; ms = await a.evaluate((t) => performance.now() - t, hit.at)) { said = await note(a, NOT_COUNTED); if (!NOT_COUNTED.test(said)) break; await sleep(100); }
    ok('the note goes away by itself after about six seconds', ms > 5000 && ms < 7000 && apart(before, await places(a)) === 0, `${Math.round(ms)} ms: ${said}`);
    put({ ...card, ...HARMFUL });
    await read(a);
    const fresh = await shows(a, id, HARMFUL.title), now = `${(await cardIn(a, id).locator('.panel').innerText()).replace(/\s+/g, ' ')} ${await note(a, NOT_COUNTED)}`;
    ok('a press refused long ago, then new words: the page says that they are new, not only 再点一下', /改过|换过|变了/.test(now) && !now.includes('再点一下'), now.slice(-80));
    await until(a, fresh + 500);
    await press(a, yes);
    await sleep(300);
    ok('a press refused long ago does not open the new words early', disk(id) === '', `saved ${disk(id)}`);
  });
  await tell('改 on a line that has just moved', async (own) => {
    const top = above(), { id } = ask(), a = await own(TALL), change = a.line(id).locator('[data-act="change"]');
    ask();
    await press(a, pick(a, id, 'yes'));
    await a.line(id).waitFor();
    await a.evaluate(() => scrollTo(0, 0));
    await rest(a);
    const since = await shorten(a, top, change);
    await until(a, since + 100);
    const hit = await press(a, change);
    await refused('改 on a line that has just moved: a tap 0.1 s later is told that it did not count', a, id, hit, since, NOT_COUNTED, 'yes');
    const early = await a.line(id).locator('.panel').count();
    await until(a, hit.at + 500);
    if (!early) await press(a, change);
    ok('改 on a line that has just moved: the second tap opens it, not the first', !early && await a.line(id).locator('.panel').waitFor({ timeout: 800 }).then(() => true, () => false), `open after the first: ${early}`);
  });
  await tell('a title that has just moved', async (own) => {
    // A low window: only the list on top is in sight, and there is no question that could hold its place.
    const cards = [1, 2, 3, 4, 5, 6].map((i) => ask({ title: `示例：题目 ${i}` })), a = await own({ ...PHONE, height: 420 }), title = a.locator('#toc a').filter({ hasText: '题目 2' });
    const moment = await leaves(a, title);
    ask({ title: '示例：挤到最前面的一条', due: '2026-12-25' });
    await read(a);
    const since = await moment();
    await until(a, since + 100);
    const from = await a.evaluate(() => scrollY), hit = await press(a, title), said = await told(a, NOT_COUNTED), y = await a.evaluate(() => scrollY) - from;
    ok('a title that has just moved: a tap 0.1 s later is told that it did not count', y === 0 && says(said, NOT_COUNTED) && hit.on.includes('题目 2'), `scrolled ${y}, by a press on ${hit.on} after ${Math.round(hit.at - since)} ms; said: ${said}`);
    await until(a, hit.at + 500);
    await press(a, title);
    await sleep(150);
    const heading = await cardIn(a, cards[1].id).locator('h3').evaluate((h) => {
      const r = h.getBoundingClientRect(), bar = document.getElementById('section-toggle').getBoundingClientRect();
      const clear = (y) => h.contains(document.elementFromPoint(r.left + 4, y));
      return { belowBar: r.top - bar.bottom, visible: clear(r.top + 1) && clear(r.bottom - 1) };
    });
    ok('a title that has just moved: the second tap goes to its question',
      heading.visible && heading.belowBar >= 0 && heading.belowBar < 100, JSON.stringify(heading));
  });

  // ─── What his own press moves ───
  await tell('改, and the next question goes down', async (own) => {
    const { id } = ask(), next = ask(), a = await own(TALL), no = pick(a, next.id, 'no');
    await press(a, pick(a, id, 'yes'));
    await a.line(id).waitFor();
    await rest(a);
    const own1 = await press(a, a.line(id).locator('[data-act="change"]'));
    await a.line(id).locator('.panel').waitFor();
    await until(a, own1.at + 300);
    const hit = await press(a, no);
    if (!await refused('改, and the next question goes down: a tap on its button 0.3 s later does not count', a, next.id, hit, own1.at, NOT_COUNTED)) return;
    await until(a, hit.at + 500);
    await press(a, no);
    await counts('改, and the next question goes down: the second tap counts', next.id, 'no');
  });
  await tell('a saved answer, and the next question comes up', async (own) => {
    const { id } = ask(), next = ask(), a = await own(TALL), no = pick(a, next.id, 'no'), from = (await a.spot(no)).y;
    await press(a, pick(a, id, 'yes'));
    const since = await shows(a, id, '✓ 已记下');
    await until(a, since + 480);
    ok('a saved answer: the card is folded, and the next question has moved', Math.abs((await a.spot(no)).y - from) > 4);
    const hit = await press(a, no);
    if (!await refused('a saved answer, and the next question comes up: a tap on its button 0.5 s later does not count', a, next.id, hit, since, NOT_COUNTED)) return;
    await until(a, hit.at + 500);
    await press(a, no);
    await counts('a saved answer, and the next question comes up: the second tap counts', next.id, 'no');
  });

  await tell('知道了, and the next question comes up', async (own) => {
    const { id } = ask(), next = ask(), a = await own(TALL), fine = cardIn(a, id).getByRole('button', { name: '知道了' }), no = pick(a, next.id, 'no');
    await cardIn(a, id).locator('textarea').fill('还想说的一句');
    await a.evaluate(() => { document.activeElement.blur(); scrollTo(0, 0); });
    withdraw(id);
    await read(a);
    await fine.waitFor();
    await rest(a);
    let since = await press(a, fine);
    if (await fine.count()) { await until(a, since.at + 450); since = await press(a, fine); } // it had just come itself
    await fine.waitFor({ state: 'detached' });
    await until(a, since.at + 480);
    await refused('知道了, and the next question comes up: a tap on its button 0.5 s later does not count', a, next.id, await press(a, no), since.at, NOT_COUNTED);
  });

  // ─── Two quick presses ───
  let lines = 0;
  /** Under 改 he writes so many lines that an option of the next question comes to stand where 不改了 was.
      How many: he tries it once. The box is left open, 不改了 in the middle of the window. */
  const lineUp = async (a, id, next) => {
    const line = a.line(id), change = line.locator('[data-act="change"]'), shut = line.getByRole('button', { name: '不改了' }), box = line.locator('textarea'), option = pick(a, next, 'yes');
    const open = async (n) => { await rest(a); await press(a, change); await box.fill(Array(n).fill(LINE).join('\n')); await into(a, shut); };
    if (!lines) {
      await open(2);
      await rest(a);
      const from = await a.spot(shut);
      await press(a, shut);
      await line.locator('.panel').waitFor({ state: 'detached' });
      lines = 2 + Math.round(((await a.spot(option)).y - from.y) / 26); // a line of text is 26 px high
    }
    await open(lines);
    return shut;
  };
  /** Two presses on 不改了, so many ms apart: the second one lands on the next question and does not answer it. */
  const twice = async (what, a, shut, next, gap) => {
    const p = await a.spot(shut), first = await press(a, p);
    await until(a, first.at + gap);
    const second = await press(a, p, 2);
    await sleep(300);
    ok(what, first.on === '不改了' && second.card === next && !!second.choice && disk(next) === '', `the second one, count ${second.count}, was on ${second.card} ${second.on}; saved ${disk(next) || 'nothing'}`);
  };
  await tell('不改了 tapped twice', async (own) => {
    const { id } = ask(), next = ask({ what: '一行。' }), a = await own({ ...PHONE });
    await into(a, pick(a, id, 'yes'));
    await press(a, pick(a, id, 'yes'));
    await a.line(id).waitFor();
    const shut = await lineUp(a, id, next.id);
    await rest(a);
    await twice('不改了 tapped twice, 180 ms apart: no answer to the question that comes under the finger', a, shut, next.id, 180);
  });
  await tell('不改了 clicked twice, after a refused press', async (own) => {
    const top = above(), { id } = ask(), next = ask({ what: '一行。' }), a = await own({ width: 390, height: 1400 });
    await press(a, pick(a, id, 'yes'));
    await a.line(id).waitFor();
    const shut = await lineUp(a, id, next.id), option = a.line(id).locator('.panel [data-choice="later"]');
    await a.evaluate(() => { document.activeElement.blur(); scrollTo(0, 0); });
    await rest(a);
    const since = await shorten(a, top, option), hit = await press(a, option);
    ok('不改了 clicked twice, after a refused press: that press did not count', disk(id) === 'yes' && hit.on === '先放着', `saved ${disk(id)}, by a press on ${hit.on} after ${Math.round(hit.at - since)} ms`);
    await into(a, shut);
    await until(a, since + READING);
    await twice('不改了 clicked twice, three seconds after a refused press: no answer to the question that comes under the mouse', a, shut, next.id, 160);
  });
  await tell('a title tapped twice', async (own) => {
    const cards = [1, 2, 3, 4, 5, 6].map((i) => ask({ title: `示例：题目 ${i}`, recommend: '一行。' })), last = cards.at(-1), { id } = last;
    // How far below the option of the last question, once he is there, does its title in the list stand? And how high is a line?
    const apart = (page) => page.evaluate((i) => {
      const box = (q) => document.querySelector(q).getBoundingClientRect(), title = [...document.querySelectorAll('#toc a')][5].getBoundingClientRect(), card = `#cards [data-card="${i}"]`;
      document.querySelector(card).scrollIntoView({ block: 'start' });
      const b = box(`${card} [data-choice="yes"]`), line = box(`${card} dd`).height;
      scrollTo(0, 0);
      return { by: title.top + title.height / 2 - (b.top + b.height / 2), line, room: b.height / 2 - 6 };
    }, id);
    // So many lines more in the question bring its option under the title: the second tap falls on it.
    const far = await apart(await own({ ...PHONE })), more = Math.round(far.by / far.line);
    if (more > 0) put({ ...last, recommend: Array(more + 1).fill('一行。').join('\n') });
    const a = await own({ ...PHONE }), now = await apart(a);
    if (Math.abs(now.by) > now.room) throw new Error(`the title does not stand where the option comes: ${JSON.stringify([far, now])}`);
    const p = await a.spot(a.locator('#toc a').nth(5)), first = await press(a, p);
    await until(a, first.at + 180);
    const second = await press(a, p);
    await sleep(300);
    ok('a title tapped twice, 180 ms apart: no answer to the question that comes under the finger', first.on.includes('题目') && second.card === id && !!second.choice && disk(id) === '', `the second one, count ${second.count}, was on ${second.card} ${second.on}; saved ${disk(id) || 'nothing'}`);
  });
  await tell('a click just beside the button', async (own) => {
    const { id } = ask(), a = await own(), no = pick(a, id, 'no'), p = await a.spot(no), first = await press(a, { x: p.x, y: p.top - 2 });
    await until(a, first.at + 150);
    const second = await press(a, no, 2);
    await counts(`a click 2 px beside the button, then one on it 150 ms later: the second counts (first on ${first.on}, then ${second.on})`, id, 'no');
  });
  await tell('a tap just beside the button', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE }), yes = pick(a, id, 'yes');
    await into(a, yes);
    // Nearer than 10 px the browser itself takes it for the button.
    const p = await a.spot(yes), first = await press(a, { x: p.x, y: p.top - 14 });
    if (first.choice) throw new Error(`the first tap was on ${first.on}`);
    await until(a, first.at + 200);
    const second = await press(a, { x: p.x, y: p.top + 6 });
    await counts(`a tap 14 px above the button, then one on it 200 ms later: the second counts (first on ${first.on}, then ${second.on}, count ${second.count})`, id, 'yes');
  });

  // ─── What a button and a line say is true ───
  await tell('other options while words are marked', async (own) => {
    const card = ask({ title: '示例：在手机上把通知打开', by_hand: true, how: '1. 打开设置。', options: [{ id: 'yes', label: '都打开了' }, { id: 'no', label: '不做' }] }), { id } = card, a = await own(), yes = pick(a, id, 'yes');
    await cardIn(a, id).locator('.first').click({ clickCount: 3 });
    put({ ...card, title: '示例：在手机上把通知关掉', how: '1. 打开设置，全部关掉。', options: [{ id: 'yes', label: '都关掉了' }, { id: 'no', label: '不做' }] });
    await read(a);
    const since = await shows(a, id, '把通知关掉');
    ok('other options while words are marked: the button shows the new one', (await yes.innerText()).trim() === '都关掉了', `it shows ${await yes.innerText()} under ${await cardIn(a, id).locator('h3').innerText()}`);
    await until(a, since + READING);
    const said = (await yes.innerText()).trim();
    await press(a, yes);
    await saved(id, 'yes');
    const now = answers().find((x) => x.card === id)?.label;
    ok('other options while words are marked: what is saved is what the button said', now === said, `the button said ${said}, saved ${now || 'nothing'}`);
  });
  await tell('a line whose work is done', async (own) => {
    const first = ask(), { id } = ask(), a = await own(TALL);
    for (const c of [first.id, id]) { await rest(a); await press(a, pick(a, c, 'yes')); await a.line(c).waitFor(); }
    const n = String(answers().find((x) => x.card === id).id);
    board('take', id, '--answer', n, '--lane', 'demo');
    board('done', id, '--answer', n, '--lane', 'demo', '示例：发出去了，对方下午回了信。');
    await read(a);
    await a.waitForFunction((i) => /做完了|回了信/.test(document.querySelector(`#cards [data-card="${i}"]`)?.textContent), id);
    const line = (await a.line(id).innerText()).replace(/\s+/g, ' ');
    ok('a line whose work is done: it shows what the lane says, beside his answer', line.includes('对方下午回了信') && line.includes('✓ 已记下') && line.includes('同意'), line);
    await press(a, a.line(first.id).locator('[data-act="change"]'));
    ok('a line whose work is done: 改 on the line above it opens at once', await a.line(first.id).locator('.panel').waitFor({ timeout: 800 }).then(() => true, () => false));
  });

  // ─── A press that is meant counts ───
  await tell('seven in a row', async (own) => {
    const want = ['yes', 'no', 'later', 'no', 'yes', 'later', 'no'], cards = want.map((_, i) => ask({ title: `示例：第 ${i + 1} 条` })), a = await own({ ...PHONE });
    for (const [i, { id }] of cards.entries()) {
      await into(a, pick(a, id, want[i]));
      if (i) await rest(a);
      const { at } = await press(a, pick(a, id, want[i]));
      if (!i) await counts(`a question that was there from the start is answered at once, ${Math.round(at)} ms after the page was asked for`, id, want[i]);
      await a.line(id).waitFor({ timeout: 700 }).catch(() => {});
    }
    const now = cards.map((c) => disk(c.id) || 'nothing').join();
    ok('seven in a row, each 0.7 s after the next question came to rest: all are saved, each for its own question', now === want.join(), now);
  });

  ok('no script error', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
