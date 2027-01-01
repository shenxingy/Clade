// He aims at a button, and the page changes before his finger is down. The question he is at keeps
// its place in the window; where the page can not do that, a press on a button that has moved saves
// nothing and a note above its buttons says so. A question that is taken back leaves no other one in its
// place, and he finds his place again when he comes back. See also moves.mjs and still.mjs.
//   PLAYWRIGHT_CORE=... node board/tests/browser/place.mjs SCRATCH [PORT]
import { stories } from './stories.mjs';

const { ok, sleep, look, board, answers, put, ask, withdraw, read, elsewhere, cardIn, pick, story, counted, PHONE, finish } = await stories('place.mjs', 18871);

// tall: there the buttons of the first question are in sight while the page is at its top
const SIZES = { phone: { ...PHONE }, tall: { ...PHONE, height: 844 }, desktop: {} };
const LONG = '这一条写得很长，因为它要说清楚三家苗圃各自怎么读这张表，以及换的时候谁先谁后。'.repeat(6);
const finger = (a) => a.viewportSize().width < 500;
const press = (a, at) => (finger(a) ? a.touchscreen.tap(at.x, at.y) : a.mouse.click(at.x, at.y));
/** The same on a thing by itself. A phone has no mouse that stays behind on some question. */
const click = (a, what) => (finger(a) ? what.tap() : what.click());
/** What the disk holds for these questions, in the order it came: "m2=no m3=yes". */
const saved = (...cards) => answers().filter((x) => cards.some((c) => c.id === x.card)).map((x) => `${x.card}=${x.choice || ''}${x.text ? `:${x.text}` : ''}`).join(' ');
/** Scroll, as he would, until the top of `what` stands at `y` in the window. */
const stand = (what, y) => what.evaluate((n, to) => scrollBy(0, n.getBoundingClientRect().top - to), y);
/** Scroll on until `what` has just left the window at its top. */
const past = (what) => what.evaluate((n) => scrollBy(0, n.getBoundingClientRect().bottom + 10));
const answer = async (a, { id }) => { await click(a, pick(a, id, 'yes')); await a.line(id).waitFor(); };
const gone = (a, { id }) => a.waitForFunction((i) => !document.querySelector(`#cards [data-card="${i}"]`), id, { timeout: 9500 });
/** Nine seconds pass on both clocks of the page: a saved line that he does not see may leave now. */
const pass = (a) => a.evaluate(() => { for (const c of [Date, performance]) { const real = c.now.bind(c); c.now = () => real() + 9000; } });
/** A lane takes his answer, and says what came of it when `then` is given. The line has no 改 any more. */
const taken = async (a, { id }, then) => {
  const n = String(answers().findLast((x) => x.card === id).id);
  board('take', id, '--answer', n, '--lane', 'demo');
  if (then) board('done', id, '--answer', n, '--lane', 'demo', then);
  await read(a);
  await a.line(id).locator('[data-act="change"]').waitFor({ state: 'detached' });
};
/** What the note says that lies over the page, '' when he sees none. */
const note = (a) => a.evaluate(() => {
  const n = document.getElementById('toast'), r = n?.getBoundingClientRect(), s = n && getComputedStyle(n);
  return r?.height && s.position === 'fixed' && s.visibility === 'visible' && r.top >= 0 && r.bottom <= innerHeight ? n.innerText.trim() : '';
});
/** Press, and wait until it has come to something: one line more, or the note. Gives what the note says. */
const pressed = async (a, at) => {
  const lines = await a.locator('#cards .saved').count();
  await press(a, at);
  for (const till = Date.now() + 600; Date.now() < till; await sleep(30)) {
    const says = await note(a);
    if (says || await a.locator('#cards .saved').count() > lines) return says;
  }
  return '';
};
/** He aims at `button`, `change` happens, and `wait` ms later he presses the place where it stood. */
const aimed = async (a, button, change, { of, wait = 600, dx = 0, dy = 0 }) => {
  const was = await a.spot(button), at = { x: was.x + dx, y: was.y + dy };
  if (!await button.evaluate((b, p) => b.contains(document.elementFromPoint(p.x, p.y)), at)) throw new Error(`he can not aim at it: ${JSON.stringify(at)}`);
  if (!finger(a)) await a.mouse.move(at.x, at.y);
  await change();
  await sleep(wait);
  const moved = await button.count() ? Math.round((await a.spot(button)).top - was.top) : NaN;
  const there = await a.evaluate(({ x, y }) => { const e = document.elementFromPoint(x, y); return `${e?.closest('[data-card]')?.dataset.card || 'no question'} ${e?.closest('button')?.textContent || 'no button'}`; }, at);
  const says = await pressed(a, at), disk = saved(...of);
  return { at, moved, says, disk, all: `moved ${moved} px, there stood ${there}, saved ${disk || 'nothing'}, note ${says || 'none'}` };
};
const kept = (name, r, { id }, choice) => {
  ok(`${name}: the question he reads keeps its place`, Math.abs(r.moved) <= 2, r.all);
  ok(`${name}: and the press is saved as he aimed it`, r.disk === `${id}=${choice}`, r.all);
};
const refused = (name, r) => {
  ok(`${name}: the press at the old place saves nothing`, r.disk === '', r.all);
  ok(`${name}: and he is told`, r.says.includes('没有记'), r.all);
};
/** One story that is told with its own name. */
const tale = (name, tell) => story(name, (own) => tell(own, name));

try {
  // ─── What stands above the question he reads gets higher, lower, or leaves ───
  for (const [what, then] of [['taken'], ['done', '示例：发出去了，对方下午回了信。']]) {
    await tale(`the line above is ${what}`, async (own, name) => {
      const over = ask(), here = ask({ title: '示例：删掉正式库吗？' }), next = ask(), a = await own(SIZES.phone);
      await answer(a, over);
      await stand(a.line(over.id), 100);
      kept(name, await aimed(a, pick(a, here.id, 'no'), () => taken(a, over, then), { of: [here, next] }), here, 'no');
    });
  }
  await tale('the question above gets other words', async (own, name) => {
    ask();
    const above = ask(), here = ask({ title: '示例：删掉正式库吗？' }), a = await own(SIZES.phone);
    await stand(pick(a, here.id, 'no'), 603);
    kept(name, await aimed(a, pick(a, here.id, 'no'), async () => {
      put({ ...above, title: '示例：第二条，换了说法' });
      await read(a);
      await a.has(above.id, '换了说法');
    }, { of: [above, here] }), here, 'no');
  });
  await tale('a new question comes above', async (own, name) => {
    ask({ due: '2027-01-02' });
    const over = ask({ due: '2027-01-03' }), here = ask({ title: '示例：给客户发一封谢谢的信吗？' }), a = await own(SIZES.phone), fresh = { id: 'fresh', title: '示例：删掉正式库吗？', due: '2027-01-04' };
    await answer(a, over);
    await stand(a.line(over.id), 80);
    kept(name, await aimed(a, pick(a, here.id, 'yes'), async () => {
      ask(fresh);
      await read(a);
      await cardIn(a, fresh.id).waitFor();
    }, { of: [here, fresh], dy: 14 }), here, 'yes');
  });
  await tale('a new question at the end, the page at its top', async (own, name) => {
    // The list of titles on top gets one more row.
    const here = ask(), next = ask(), a = await own(SIZES.tall);
    kept(name, await aimed(a, pick(a, here.id, 'no'), async () => {
      const last = ask();
      await read(a);
      await cardIn(a, last.id).waitFor();
    }, { of: [here, next] }), here, 'no');
  });
  await tale('the question above goes down the list', async (own, name) => {
    ask({ due: '2027-01-02' });
    const above = ask({ due: '2027-01-03' }), here = ask({ due: '2027-01-04' }), next = ask({ due: '2027-01-05' }), a = await own(SIZES.phone);
    await stand(pick(a, above.id, 'no'), 70);
    kept(name, await aimed(a, pick(a, here.id, 'yes'), async () => {
      put({ ...above, due: '2027-01-30' });
      await read(a);
      await a.waitForFunction((i) => [...document.querySelectorAll('#cards .card')].at(-1).dataset.card === i, above.id);
    }, { of: [above, here, next] }), here, 'yes');
  });
  await tale('the long question he reads gets other words', async (own, name) => {
    // Every question has the same headings: the one he sees is the one of this question.
    const top = ask(), here = ask({ what: LONG, if_yes: LONG, if_nothing: LONG, recommend: LONG }), a = await own(SIZES.phone), head = cardIn(a, here.id).locator('dt').last();
    await cardIn(a, top.id).waitFor();
    await stand(head, 4);
    const was = await a.spot(head);
    put({ ...here, title: '示例：换了说法' });
    await read(a);
    await a.has(here.id, '换了说法');
    const moved = Math.round((await a.spot(head)).top - was.top);
    ok(`${name}: the heading he sees stays`, Math.abs(moved) <= 2, `moved ${moved} px`);
  });
  await tale('an old answer changed', async (own) => {
    const old = ask(), other = ask();
    await elsewhere(old.id, 'yes');
    await sleep(1100); // the newest answer stands first
    await elsewhere(other.id, 'yes');
    const a = await own(SIZES.desktop), change = (c) => a.row(c.id).locator('[data-act="change"]'), opened = (c) => a.row(c.id).locator('[data-choice="no"]').waitFor({ timeout: 1500 }).then(() => true, () => false);
    await change(old).waitFor();
    await sleep(3100);
    await click(a, change(old));
    await sleep(3100);
    const was = (await a.spot(change(other))).top;
    await click(a, a.row(old.id).locator('[data-choice="no"]'));
    await a.waitForFunction(([x, y]) => { const at = (i) => document.querySelector(`#decided [data-card="${i}"]`).getBoundingClientRect().top; return at(x) < at(y); }, [old.id, other.id]);
    const at = await a.spot(change(other)), moved = Math.round(at.top - was), says = await pressed(a, at), open = await a.row(other.id).locator('[data-choice="no"]').count() > 0;
    ok('an old answer changed: its row goes up, and a press on 改 of the one it passed opens it where that stood still; else it is refused and he is told', Math.abs(moved) <= 4 ? open : !open && says.includes('没有记'), `moved ${moved} px, ${open ? 'open' : 'shut'}, note ${says || 'none'}`);
    await sleep(3200);
    if (!open) await click(a, change(other));
    ok('an old answer changed: a moment later the press on it has opened it', await opened(other), await note(a));
  });
  await tale('a line leaves, and his keyboard is in a box far above', async (own, name) => {
    const top = ask(), over = ask(), here = ask(), a = await own(SIZES.phone);
    await answer(a, over);
    await cardIn(a, top.id).locator('textarea').fill('先问一下');
    await past(a.line(over.id));
    kept(name, await aimed(a, pick(a, here.id, 'no'), async () => { await pass(a); await gone(a, over); }, { of: [top, here] }), here, 'no');
  });
  await tale('a line leaves while the tab is hidden', async (own, name) => {
    const over = ask(), here = ask(), next = ask(), a = await own(SIZES.phone);
    await answer(a, over);
    await stand(a.locator('#cards .group').first(), 50);
    const hide = (yes) => a.evaluate((h) => {
      for (const [k, v] of [['hidden', h], ['visibilityState', h ? 'hidden' : 'visible']]) Object.defineProperty(document, k, { configurable: true, get: () => v });
      document.dispatchEvent(new Event('visibilitychange'));
    }, yes);
    kept(name, await aimed(a, pick(a, here.id, 'no'), async () => { await hide(true); await pass(a); await gone(a, over); await hide(false); }, { of: [here, next] }), here, 'no');
  });
  for (const size of ['phone', 'desktop']) {
    await tale(`a line leaves above a question that fills the window, ${size}`, async (own, name) => {
      const over = ask(), here = ask({ what: LONG, if_yes: LONG, if_nothing: LONG, recommend: LONG }), a = await own(SIZES[size]), text = cardIn(a, here.id).locator('.body dl'); // what stands under the answers
      await answer(a, over);
      await stand(text, 50);
      if (size === 'desktop') await a.mouse.move(1100, 400); // it rests on the side column
      const was = await a.spot(text), buttons = await a.spot(pick(a, here.id, 'yes'));
      await pass(a);
      await gone(a, over);
      const moved = Math.round((await a.spot(text)).top - was.top);
      ok(`${name}: the text he reads keeps its place`, buttons.top < 50 && Math.abs(moved) <= 2, `moved ${moved} px, its buttons at ${Math.round(buttons.top)}`);
    });
  }
  await tale('desktop, the mouse on a button', async (own, name) => {
    const top = ask({ due: '2027-01-02' }), above = ask({ due: '2027-01-03' }), over = ask({ due: '2027-01-04' }), here = ask({ due: '2027-01-06' }), a = await own(SIZES.desktop), no = pick(a, here.id, 'no');
    await answer(a, over);
    // One change after the other; before each he has the button where he wants it.
    for (const [what, y, change] of [
      ['the line above is done', 650, () => taken(a, over, '示例：发出去了，对方下午回了信。')],
      ['a line leaves, and his keyboard is in a box far above', 0, async () => { await cardIn(a, top.id).locator('textarea').evaluate((n) => n.focus({ preventScroll: true })); await pass(a); await gone(a, over); await a.evaluate(() => document.activeElement.blur()); }],
      ['the question above gets other words', 765, async () => { put({ ...above, title: '示例：换了说法' }); await read(a); await a.has(above.id, '换了说法'); }],
      ['the question above goes down the list', 700, async () => {
        put({ ...above, title: '示例：换了说法', due: '2027-01-30' });
        await read(a);
        await a.waitForFunction((i) => [...document.querySelectorAll('#cards .card')].at(-1).dataset.card === i, above.id);
      }],
      ['a new question comes above', 580, async () => { const { id } = ask({ due: '2027-01-05' }); await read(a); await cardIn(a, id).waitFor(); }],
    ]) {
      await (y ? stand(no, y) : past(a.line(over.id)));
      const was = await a.spot(no);
      await a.mouse.move(was.x, was.y);
      await change();
      const moved = Math.round((await a.spot(no)).top - was.top);
      ok(`${name}, ${what}: it stays under the mouse`, Math.abs(moved) <= 2, `moved ${moved} px`);
    }
    await sleep(600);
    await stand(no, 500);
    await press(a, await a.spot(no));
    await a.line(here.id).waitFor({ timeout: 1000 }).catch(() => {});
    ok(`${name}: and after all of it one press counts`, saved(above, here) === `${here.id}=no`, saved(above, here) || 'nothing');
  });

  await tale('desktop, the mouse on the question before', async (own, name) => {
    // The lower question fills the window; his mouse is on the last button of the one above it.
    const here = ask(), over = ask(), below = ask({ what: LONG }), a = await own(SIZES.desktop);
    await answer(a, over);
    await stand(pick(a, here.id, 'no'), 70);
    kept(name, await aimed(a, pick(a, here.id, 'no'), () => taken(a, over, '示例：发出去了，对方下午回了信。'), { of: [here, below] }), here, 'no');
  });
  await tale('phone, the end of a long question above', async (own, name) => {
    // The end of the question above fills most of the window, and its answers are gone from it: his thumb is at those of the next one.
    const above = ask({ what: LONG, if_yes: LONG, if_nothing: LONG }), over = ask(), here = ask(), a = await own(SIZES.tall);
    await answer(a, over);
    await stand(pick(a, here.id, 'yes'), 700);
    const [up, at] = await Promise.all([above, here].map((c) => cardIn(a, c.id).evaluate((n) => ({ px: Math.min(n.getBoundingClientRect().bottom, innerHeight) - Math.max(n.getBoundingClientRect().top, 0), answers: [...n.querySelectorAll('.options button')].some((b) => { const r = b.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }) }))));
    ok(`${name}: the page stands as this story needs it`, up.px > at.px && !up.answers && at.answers, JSON.stringify([up, at]));
    kept(name, await aimed(a, pick(a, here.id, 'yes'), () => taken(a, over, '示例：发出去了，对方下午回了信。'), { of: [above, here] }), here, 'yes');
  });

  // ─── The page can not hold him: a press on a button that has moved ───
  await tale('at the very top, phone', async (own, name) => {
    const here = ask(), next = ask(), last = ask(), a = await own(SIZES.tall);
    // One title less in the list on top, and nothing left to scroll: 不同意 comes to where 同意 was.
    const r = await aimed(a, pick(a, here.id, 'yes'), async () => { withdraw(last.id); await read(a); await gone(a, last); }, { of: [here, next], wait: 1500, dx: -80 });
    refused(name, r);
    if (r.disk) return;
    await sleep(500);
    await press(a, r.at);
    await a.line(here.id).waitFor({ timeout: 1000 }).catch(() => {});
    ok(`${name}: told, and pressed again, it counts`, saved(here, next) === `${here.id}=no`, saved(here, next) || 'nothing');
  });
  await tale('at the very top, desktop', async (own, name) => {
    // The first question goes and one comes at the end: the third stands exactly where the second was.
    const above = ask(), here = ask(), next = ask(), a = await own({ height: 1450 });
    refused(name, await aimed(a, pick(a, here.id, 'no'), async () => {
      withdraw(above.id);
      const last = ask();
      await read(a);
      await cardIn(a, last.id).waitFor();
    }, { of: [here, next] }));
  });
  await tale('at the very bottom, desktop', async (own, name) => {
    ask();
    const above = ask(), here = ask(), last = ask(), a = await own({ height: 1250 });
    // Nothing is decided yet on this page, so that it ends with the last question.
    await a.route('**/api/state', async (r) => {
      const headers = { ...r.request().headers() };
      delete headers['if-none-match'];
      const got = await r.fetch({ headers }), known = await got.json();
      await r.fulfill({ response: got, json: { ...known, decided: known.decided.filter((c) => [above, here, last].some((x) => x.id === c.id)) } });
    });
    await read(a);
    await a.waitForFunction(() => !document.querySelector('#decided > li'));
    await a.evaluate(() => scrollTo(0, document.documentElement.scrollHeight));
    refused(name, await aimed(a, pick(a, here.id, 'no'), async () => { withdraw(last.id); await read(a); await gone(a, last); }, { of: [above, here] }));
  });
  await tale('the buttons of the question before', async (own, name) => {
    // He reads the lower question. The line between the two gets higher, so one of them has to move.
    const above = ask(), over = ask(), here = ask(), a = await own(SIZES.phone);
    await answer(a, over);
    await stand(pick(a, above.id, 'yes'), 70);
    const r = await aimed(a, pick(a, above.id, 'yes'), () => taken(a, over), { of: [above, here], dx: -80 });
    ok(`${name}: saved as he aimed, or not at all and he is told`, r.disk === `${above.id}=yes` ? Math.abs(r.moved) <= 4 : r.disk === '' && r.says.includes('没有记'), r.all);
  });
  await tale('the note', async (own, name) => {
    const here = ask(), last = ask(), a = await own(SIZES.tall), no = pick(a, here.id, 'no');
    const tops = () => a.evaluate(() => [...document.querySelectorAll('.view:not([hidden]) :is(button, h2, h3, p, textarea)')].map((n) => Math.round(n.getBoundingClientRect().top)).join());
    withdraw(last.id);
    await read(a);
    await gone(a, last);
    await a.evaluate(() => { window.downs = []; addEventListener('pointerdown', () => window.downs.push(performance.now()), true); });
    // A double tap: the second one goes by its own clock, not after whatever is measured in between.
    const moved = Date.now(), was = await tops(), at = await a.spot(no), second = sleep(200).then(() => press(a, at)), says = await pressed(a, at), since = Date.now();
    await second;
    const apart = await a.evaluate(() => Math.round(window.downs[1] - window.downs[0]));
    ok(`${name}: a double tap on a button that has just moved brings it, and saves nothing`, says.includes('没有记') && saved(here) === '', apart < 400 ? `note ${says || 'none'}, saved ${saved(here) || 'nothing'}` : `this machine was too slow for a double tap: ${apart} ms`);
    if (saved(here)) return;
    if (says) {
      const gap = await a.evaluate((id) => {
        const r = document.getElementById('toast').getBoundingClientRect(), b = document.querySelector(`#cards [data-card="${id}"] .options`).getBoundingClientRect();
        return r.top >= 0 && r.bottom <= innerHeight ? Math.round(Math.max(b.top - r.bottom, r.top - b.bottom)) : NaN;
      }, here.id);
      ok(`${name}: it stands next to the buttons he is at`, gap >= 0 && gap < 40, `${gap} px from them`);
      ok(`${name}: it moves nothing on the page`, await tops() === was);
      while (await note(a) && Date.now() - since < 8500) await sleep(100);
      const stood = (Date.now() - since) / 1000;
      ok(`${name}: it stands for about 6 seconds`, stood > 4.5 && stood < 8, `${stood} s`);
    }
    await sleep(Math.max(0, moved + 3200 - Date.now()));
    await pressed(a, await a.spot(pick(a, here.id, 'later'))); // a button that he has not pressed yet
    ok(`${name}: more than three seconds after the page moved them, one press is enough`, saved(here) === `${here.id}=later`, saved(here) || 'nothing');
  });

  // ─── What his own press moves ───
  /** `before` asks the questions, `set` brings the page there. He presses `by`; 0.45 s after the button of
      `aim` has come to rest he presses that, and half a second after the note once more. */
  const quick = (name, size, n, set) => tale(`${name}, a press right after it`, async (own, what) => {
    const cards = Array.from({ length: n }, () => ask()), a = await own(SIZES[size]), aim = cards.at(-1), { by, had = '' } = await set(a, ...cards);
    await a.evaluate((id) => {
      const top = () => document.querySelector(`#cards [data-card="${id}"] [data-choice="no"]`)?.getBoundingClientRect().top;
      let was = top();
      window.moved = Infinity;
      const step = () => { const now = top(); if (now !== was) { was = now; window.moved = performance.now(); } requestAnimationFrame(step); };
      step();
      addEventListener('pointerdown', () => { window.after = Math.round(performance.now() - window.moved); }, true);
    }, aim.id);
    await click(a, by);
    const spot = await (await a.waitForFunction((id) => {
      if (performance.now() - window.moved < 430) return null;
      const r = document.querySelector(`#cards [data-card="${id}"] [data-choice="no"]`).getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    }, aim.id, { polling: 'raf' })).jsonValue(), says = await pressed(a, spot), disk = saved(aim), after = await a.evaluate(() => window.after);
    const all = `${after} ms after it moved, saved ${disk || 'nothing'}, note ${says || 'none'}${after > 580 ? ' (the machine was too slow for this check)' : ''}`;
    ok(`${what}: saves nothing`, disk === had, all);
    ok(`${what}: and he is told`, says.includes('没有记'), all);
    if (disk !== had) return;
    await sleep(500);
    await press(a, spot);
    for (let i = 0; i < 20 && saved(aim) === had; i += 1) await sleep(30);
    ok(`${what}: and the second press counts`, saved(aim) === `${had} ${aim.id}=no`.trim(), saved(aim) || 'nothing');
  });
  await quick('a saved answer folds its card', 'phone', 2, async (a, over) => {
    await stand(pick(a, over.id, 'yes'), 60);
    return { by: pick(a, over.id, 'yes') };
  });
  await quick('不改了', 'phone', 2, async (a, over) => {
    await answer(a, over);
    await look();
    await click(a, a.line(over.id).locator('[data-act="change"]'));
    await stand(a.line(over.id), 20);
    await look();
    return { by: a.line(over.id).getByRole('button', { name: '不改了' }) };
  });
  await quick('改', 'phone', 1, async (a, over) => {
    await answer(a, over);
    await look();
    return { by: a.line(over.id).locator('[data-act="change"]'), had: `${over.id}=yes` };
  });
  await quick('a title in the list on top', 'phone', 2, async (a) => ({ by: a.locator('#toc a').nth(1) }));
  await quick('留言', 'desktop', 2, async (a, over) => {
    await answer(a, over);
    await taken(a, over);
    await stand(a.line(over.id), 40);
    await sleep(3100);
    return { by: a.line(over.id).locator('[data-act="comment"]') };
  });
  await quick('知道了', 'desktop', 2, async (a, over) => {
    // Another screen has answered, and somebody works on it: his press here is refused.
    board('take', over.id, '--answer', await elsewhere(over.id, 'later'), '--lane', 'demo');
    await pick(a, over.id, 'yes').click();
    const by = cardIn(a, over.id).getByRole('button', { name: '知道了' });
    await by.waitFor();
    await look();
    return { by };
  });

  // ─── The question he is at is taken back, or answered elsewhere ───
  for (const [how, size, sentence] of [['withdrawn', 'phone', '这个问题刚被撤回'], ['withdrawn', 'desktop', '这个问题刚被撤回'], ['answered elsewhere', 'phone', '在别处已经答过了']]) {
    await tale(`the question he reads is ${how}, ${size}`, async (own, name) => {
      const above = ask(), here = ask(), next = ask(), last = ask(), of = [above, here, next, last], a = await own(SIZES[size]), title = cardIn(a, here.id).locator('h3');
      await stand(title, 50);
      await sleep(1000); // he reads it
      const was = await a.spot(title), had = how === 'withdrawn' ? '' : `${here.id}=later`;
      const r = await aimed(a, pick(a, here.id, 'yes').first(), async () => { // the sentence may bring a 改成「同意」 as well
        if (had) await elsewhere(here.id, 'later'); else withdraw(here.id);
        await read(a);
        await a.waitForFunction(([id, t]) => { const c = document.querySelector(`#cards [data-card="${id}"]`); return !c || c.textContent.includes(t); }, [here.id, sentence]);
      }, { of, wait: 1500 });
      ok(`${name}: his press answers no other question`, r.disk === had, r.all);
      const there = await title.count() === 1, moved = there ? Math.round((await a.spot(title)).top - was.top) : NaN, text = there ? await cardIn(a, here.id).innerText() : '';
      ok(`${name}: it stays where it was, and says so`, Math.abs(moved) <= 2 && text.includes(sentence), there ? `moved ${moved} px, it says ${text.slice(-90).replaceAll('\n', ' ')}` : 'it is gone');
      if (!there) return;
      if (had) { // he reads on, and it goes when he does not see it
        const no = pick(a, next.id, 'no');
        await a.evaluate(() => document.activeElement.blur()); // his press may have hit the box and brought the keyboard
        await past(cardIn(a, here.id));
        const before = await a.spot(no);
        await pass(a);
        await gone(a, here);
        const jump = Math.round((await a.spot(no)).top - before.top);
        ok(`${name}: it leaves when it is out of sight, and what he reads does not move`, Math.abs(jump) <= 2, `moved ${jump} px`);
        return;
      }
      const fine = cardIn(a, here.id).getByRole('button', { name: '知道了' });
      for (let i = 0; i < 2 && await fine.count(); i += 1) { await sleep(500); await press(a, await a.spot(fine)); await sleep(150); }
      ok(`${name}: it leaves when he says 知道了, and nothing is saved by that`, await cardIn(a, here.id).count() === 0 && saved(...of) === '', saved(...of) || 'it is still there');
    });
  }

  // ─── He comes back ───
  for (const [how, size] of [['back from another part', 'phone'], ['back from another part', 'desktop'], ['the page loaded again', 'phone']]) {
    await tale(`${how}, ${size}`, async (own, name) => {
      ask(); // enough stands above to scroll by when the line leaves
      const over = ask(), here = ask(), next = ask(), a = await own(SIZES[size]), no = pick(a, here.id, 'no'), tab = (name) => a.locator('#tabs a', { hasText: name });
      const part = (which) => a.waitForSelector(`.view[data-view="${which}"]:not([hidden])`);
      // The tabs are always in sight on the phone. On the desktop they are far above, so he goes with the browser's own back and forward.
      const [leave, back] = finger(a) ? [() => tab('正在做').tap(), () => a.goBack()] : [() => a.goBack(), () => a.goForward()];
      if (how.startsWith('back') && !finger(a)) { await tab('正在做').click(); await part('doing'); await tab('需要你').click(); await part('need'); await look(); }
      await answer(a, over);
      await stand(no, Math.round(a.viewportSize().height * 0.7));
      const was = await a.spot(no);
      if (!finger(a)) await a.mouse.move(was.x, was.y);
      await sleep(500); // the page may write down where he is
      if (how.startsWith('back')) {
        await leave();
        await part('doing');
        await pass(a);
        await gone(a, over);
        await back();
      } else await a.reload();
      await no.waitFor();
      await a.evaluate(() => document.fonts.ready.then(() => true));
      await sleep(700);
      const moved = Math.round((await a.spot(no)).top - was.top), lines = await a.locator('#cards .saved').count();
      ok(`${name}: the line above has left, and his button stands where it was`, lines === 0 && Math.abs(moved) <= 2, `moved ${moved} px, ${lines} lines left`);
      await pressed(a, was);
      ok(`${name}: and a press at its place answers it`, saved(here, next) === `${here.id}=no`, saved(here, next) || 'saved nothing');
    });
  }

  // ─── The groups ───
  await tale('each group stands once', async (own, name) => {
    const first = ask({ group: '今天' }), over = ask({ group: '今天' });
    ask({ group: '可以等的' });
    const a = await own(SIZES.phone);
    await answer(a, over);
    put({ ...first, group: '可以等的' });
    const fresh = ask({ group: '今天' });
    await read(a);
    await cardIn(a, fresh.id).waitFor();
    const heads = (await a.locator('#cards .group h3').allInnerTexts()).map((t) => t.replace(/\s+/g, ' ')).join(' / ');
    ok(`${name}, with the number of its open questions`, heads === '今天 1 / 可以等的 2', heads);
  });

  // ─── And the page is not deaf ───
  await tale('a question that was there from the start', async (own, name) => {
    const here = ask(), a = await own(SIZES.tall), began = Date.now();
    await press(a, await a.spot(pick(a, here.id, 'no')));
    await a.line(here.id).waitFor();
    ok(`${name}: one press at once is saved`, saved(here) === `${here.id}=no`, `${saved(here)} after ${Date.now() - began} ms`);
  });
  await tale('seven answers in a row', async (own, name) => {
    const list = Array.from({ length: 7 }, () => ask()), want = list.map((c, i) => [c.id, ['yes', 'no', 'later'][i % 3]]), a = await own(SIZES.phone);
    for (const [id, choice] of want) {
      await pick(a, id, choice).evaluate((b) => { if (b.getBoundingClientRect().bottom > innerHeight - 80) scrollBy(0, b.getBoundingClientRect().top - 420); });
      await sleep(700); // he reads it
      await pressed(a, await a.spot(pick(a, id, choice)));
    }
    ok(`${name}: each is saved, for its own question`, saved(...list) === want.map((w) => w.join('=')).join(' '), saved(...list));
  });

  ok('no script error', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
