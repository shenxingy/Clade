// A tap on an answer had no reply, and now he only wants to ask or to write something. His words go out alone: no
// answer goes with them. What the server says then tells whether the tap had arrived after all, and the page says it.
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core [ENGINE=webkit] [ONLY='part of a name'] node board/tests/browser/alone.mjs SCRATCH [PORT]
import { throws } from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { stories } from './stories.mjs';
const { ok, sleep, look, board, url, as, cardIn, pick, run, counted, PHONE, finish, ask, put, withdraw, read, disk, elsewhere, story } = await stories('alone.mjs', 18897);
const DESK = { viewport: { width: 1440, height: 900 } };
const Q = '问「我的建议」：要花多少';
const HAND = { by_hand: true, how: '示例：1. 开手机。\n2. 换卡。', options: [{ id: 'done', label: '都做完了' }, { id: 'later', label: '晚点做' }], recommended: 'done' };
const box = (a, id) => a.card(id).locator('textarea');
const alone = (a, id) => a.card(id).getByRole('button', { name: /^(只留这句话|先问这一句|记下这句话)$/ });
const status = (a, id) => a.card(id).locator('.status').innerText();
const all = (a, id) => a.card(id).first().innerText();
const pressed = (a, id) => a.card(id).locator('[data-choice][aria-pressed="true"]').count();
const told = (id) => readFileSync(path.join(run, 'shared/log.md'), 'utf8').split('\n').filter((l) => l.includes(` ${id}:`) || l.includes(` ${id}, `));
/** He taps an answer, and no reply comes. abort: it never arrived; lost: it was saved, and the page does not hear of it. */
const lost = async (a, id, how, choice = 'yes', by = 'click') => {
  await look();
  a.how = how;
  await a.deaf(true); // or the next reading would find it at once
  await pick(a, id, choice)[by]();
  await a.card(id).locator('.retry').waitFor();
  a.how = 'ok';
};
/** The page takes a reading, and has shown it. One that is refused at this moment takes the next one with it: ask again. */
const reads = async (a) => {
  let there = false;
  const got = a.waitForResponse((r) => r.url().endsWith('/api/state')).finally(() => { there = true; });
  while (!there) { await read(a); await sleep(100); }
  await got;
  await sleep(300);
};
/** He writes, and sends the words alone. No reading helps: the page is still deaf. */
const writes = async (a, id, text, how = 'ok') => {
  await box(a, id).fill(text);
  await look();
  a.how = how;
  await alone(a, id).click();
  await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .busy`), id);
  a.how = 'ok';
};
/** The proxy in front of the server refuses. Nothing is known about a try before that. */
const no = (r) => r.fulfill({ status: 403, contentType: 'application/json', body: '{"error":"refused"}' });
const door = (a, shut) => (shut ? a.route('**/api/say', no) : a.unroute('**/api/say', no));
const change = async (a, id) => { await look(); await pick(a, id, 'yes').click(); await a.line(id).waitFor(); await look(); await a.line(id).locator('[data-act="change"]').click(); };
const take = (id) => board('take', id, '--answer', JSON.parse(board('answers', '--since', '10m', '--json')).filter((x) => x.card === id && x.choice).at(-1).id.toString(), '--lane', 'demo');
/** He asks about a part. */
const asks = async (a, id, by = 'click') => {
  const b = cardIn(a, id).locator('[data-ask="我的建议"]');
  await b.scrollIntoViewIfNeeded();
  await look();
  await b[by]();
  await a.keyboard.type('要花多少');
  await sleep(1000); // a phone may bring its keyboard until then
  await look();
};

try {
  // ─── It never arrived ───
  for (const [where, size, by] of [['phone', { ...PHONE }, 'tap'], ['desktop', DESK, 'click']]) {
    await story(`never arrived, ${where}`, async (own) => {
      const { id } = ask(), a = await own(size);
      await lost(a, id, 'abort', 'yes', by);
      await asks(a, id, by);
      const says = await cardIn(a, id).locator('.panel .hint').innerText();
      ok(`never arrived, ${where}: a button sends the question and says that no answer goes with it`, await alone(a, id).innerText() === '先问这一句' && await alone(a, id).isEnabled() && says === '「先问这一句」只发这句话，不选答案。', says);
      ok(`never arrived, ${where}: the button that would record the answer names it, and says that the question goes with it`, await a.card(id).locator('.retry').innerText() === '再试一次「同意」' && (await status(a, id)).includes('你点过「同意」，不确定有没有存上：连不上服务器。点「再试一次」，会连你现在写的一起记。'), await status(a, id));
      await alone(a, id)[by]();
      await a.has(id, '已记下');
      ok(`never arrived, ${where}: the question alone is saved, no answer`, disk(id) === `:${Q}`, disk(id));
      ok(`never arrived, ${where}: who hears the page hears it too`, /^已记下 \d\d:\d\d。你先前点的「同意」没有记上。$/.test(await a.locator('#say').textContent()), await a.locator('#say').textContent());
      ok(`never arrived, ${where}: he reads that his tap does not count`, (await status(a, id)).includes('你先前点的「同意」没有记上。要选就再点一次。'), await status(a, id));
      ok(`never arrived, ${where}: green is only what was saved`, /^✓ 已记下 \d\d:\d\d，只有这句话。$/.test((await a.card(id).locator('.status .good').allInnerTexts()).join('|')), (await a.card(id).locator('.status .good').allInnerTexts()).join('|'));
      ok(`never arrived, ${where}: every answer is free again, none is marked, nothing offers to send the tap`, await pick(a, id, 'yes').isEnabled() && await pressed(a, id) === 0 && await a.card(id).locator('.retry').count() === 0 && await box(a, id).inputValue() === '');
      ok(`never arrived, ${where}: the lane reads a question and no answer`, told(id).length === 1 && told(id)[0].includes(`COMMENTED ${id}: "${Q}"`), told(id).join(' / '));
      await a.deaf(false);
      await reads(a);
      ok(`never arrived, ${where}: the next reading says the same`, (await status(a, id)).includes('「同意」没有记上') && await pick(a, id, 'yes').isVisible(), await status(a, id));
      await look();
      await pick(a, id, 'no')[by]();
      await a.line(id).waitFor();
      ok(`never arrived, ${where}: and then he answers`, disk(id) === `:${Q} | no`, disk(id));
    });
  }
  await story('the question was in the box when he tapped', async (own) => {
    const { id } = ask(), a = await own({ ...PHONE });
    await asks(a, id, 'tap');
    const stood = await a.spot(alone(a, id));
    await lost(a, id, 'abort', 'yes', 'tap');
    await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] textarea`).readOnly, id);
    ok('the question was in the box when he tapped: the button for it is still there', await alone(a, id).isEnabled() && Math.abs((await a.spot(alone(a, id))).top - stood.top) <= 1, JSON.stringify([stood, await alone(a, id).count() && await a.spot(alone(a, id))]));
    await look();
    await alone(a, id).tap();
    await a.has(id, '已记下');
    ok('the question was in the box when he tapped: it goes out alone', disk(id) === `:${Q}`, disk(id));
  });
  await story('while the tap is on its way', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await box(a, id).fill('先问合作方');
    await look();
    a.how = 1500;
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.busy').waitFor();
    ok('while the tap is on its way: the button stays where it is and takes no press', await alone(a, id).isVisible() && await alone(a, id).isDisabled());
    await a.line(id).waitFor();
    ok('while the tap is on its way: one answer with his words', disk(id) === 'yes:先问合作方', disk(id));
  });
  await story('refused for certain', async (own) => {
    const { id } = ask(), a = await own(DESK), no = (r) => r.fulfill({ status: 500, contentType: 'application/json', body: '{"error":"too_long"}' });
    await look();
    await a.route('**/api/say', no);
    await pick(a, id, 'yes').click();
    await a.card(id).locator('.retry').waitFor();
    await asks(a, id);
    await alone(a, id).click();
    await a.waitForFunction((i) => /你先前点的/.test(document.querySelector(`[data-card="${i}"] .status`).textContent), id);
    ok('refused for certain: no doubt is claimed where there is none', (await status(a, id)).includes('你先前点的「同意」没有记上。') && !(await status(a, id)).includes('不确定'), await status(a, id));
    await a.unroute('**/api/say', no);
    await look();
    await a.card(id).locator('.retry').click();
    await a.has(id, '已记下');
    ok('refused for certain: the question goes out alone', disk(id) === `:${Q}` && (await status(a, id)).includes('「同意」没有记上'), `${disk(id)} ${await status(a, id)}`);
  });

  // ─── It had arrived after all ───
  for (const [where, size, by] of [['phone', { ...PHONE }, 'tap'], ['desktop', DESK, 'click']]) {
    await story(`had arrived, ${where}`, async (own) => {
      const { id } = ask(), a = await own(size);
      await lost(a, id, 'lost', 'yes', by);
      await asks(a, id, by);
      await alone(a, id)[by]();
      await a.line(id).waitFor(); // no reading helps: the reply to the question says it
      const says = await all(a, id), at = await a.spot(a.line(id));
      ok(`had arrived, ${where}: the line stands where he looks`, at.top >= 0 && at.top < await a.evaluate(() => innerHeight) - 200, JSON.stringify(at));
      ok(`had arrived, ${where}: both stand on the disk, once each`, disk(id) === `yes | :${Q}`, disk(id));
      ok(`had arrived, ${where}: he reads that the tap counts, and what to do if he did not mean it`, /✓ 已记下 \d\d:\d\d\s*· 同意/.test(says) && says.includes('✓ 补的那句话也记下了') && says.includes('你先前点的「同意」其实记上了。不是你的意思，就点「改」。') && !says.includes('在别处'), says);
      await a.deaf(false);
      await reads(a);
      ok(`had arrived, ${where}: the next reading changes nothing about it`, await all(a, id) === says, await all(a, id));
      throws(() => take(id), /a later comment/, 'the later question blocks pickup of the click');
      await sleep(3100); // a reading may have moved the buttons
      await a.line(id).locator('[data-act="change"]')[by]();
      await look();
      await a.line(id).locator('[data-choice="no"]')[by]();
      await a.has(id, '· 不同意');
      ok(`had arrived, ${where}: he can still change it, and the sentence about the tap is gone`, disk(id) === `yes | :${Q} | no` && !(await all(a, id)).includes('其实记上了'), `${disk(id)} ${await all(a, id)}`);
    });
  }
  await story('had arrived, and a lane works on it', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost');
    take(id); // pickup precedes the later words, which would otherwise supersede the tap
    await asks(a, id);
    await alone(a, id).click();
    await a.line(id).waitFor();
    await a.deaf(false);
    await reads(a);
    await a.has(id, '有人在做了');
    const says = await all(a, id);
    ok('had arrived, and a lane works on it: no word about a button that is not there', says.includes('其实记上了') && !says.includes('就点「改」') && await a.line(id).locator('[data-act="change"]').count() === 0, says);
  });

  for (const [name, question] of [['the reply to them says it', 'ok'], ['a reading says it', 'abort']]) {
    await story(`the words had gone out with the tap, ${name}`, async (own) => {
      const { id } = ask(), a = await own({ ...PHONE });
      await asks(a, id, 'tap');
      await lost(a, id, 'lost', 'yes', 'tap');
      await look();
      a.how = question;
      await alone(a, id).tap();
      if (question === 'abort') {
        await a.has(id, '不会记成两次。你先前点的');
        a.how = 'ok';
        await a.deaf(false);
        await reads(a);
      }
      await a.line(id).waitFor();
      const says = await all(a, id);
      ok(`the words had gone out with the tap, ${name}: they stand on the disk once`, disk(id) === `yes:${Q}` && told(id).length === 1, `${disk(id)} ${told(id).join()}`);
      ok(`the words had gone out with the tap, ${name}: he reads them once, and no box is open with them`, says.split('要花多少').length === 2 && !says.includes('补的那句话') && await box(a, id).count() === 0 && (question === 'abort' || says.includes('「同意」其实记上了。不是你的意思，就点「改」。')), says);
    });
  }

  // ─── The tap is tried again ───
  for (const [name, more, choice, says] of [['an answer', {}, 'yes', '「同意」其实记上了'], ['a part of it', HAND, 'part', '「做了一部分」其实记上了']]) {
    await story(`the tap had arrived, and the second one on the same button not, ${name}`, async (own) => {
      const { id } = ask(more), a = await own(DESK);
      await lost(a, id, 'lost', choice);
      await box(a, id).fill('先问合作方');
      await look();
      a.how = 'abort';
      await a.card(id).locator('.retry').click();
      await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .busy`), id);
      a.how = 'ok';
      await alone(a, id).click();
      await (choice === 'yes' ? a.line(id).waitFor() : a.has(id, '已记下'));
      const first = await all(a, id);
      await a.deaf(false);
      await reads(a);
      ok(`the tap had arrived, and the second one on the same button not, ${name}: he is not told that it was not saved`, disk(id) === `${choice} | :先问合作方` && [first, await all(a, id)].every((x) => x.includes(says) && !x.includes('没有记上')), `${disk(id)} ${first} / ${await all(a, id)}`);
    });
  }
  await story('the tap had arrived, and its retry is refused at the door', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost');
    await door(a, true);
    await look();
    await a.card(id).locator('.retry').click();
    await a.has(id, '不会记成两次');
    ok('the tap had arrived, and its retry is refused at the door: the doubt stays', /不确定有没有存上：.*不会记成两次/.test(await status(a, id)), await status(a, id));
    await box(a, id).fill('先问合作方');
    await look();
    await alone(a, id).click();
    await a.has(id, '没有存上：');
    ok('the tap had arrived, and its retry is refused at the door: words refused there too, and it is not called lost', !(await status(a, id)).includes('没有记上') && (await status(a, id)).includes('你先前点的「同意」不确定有没有存上。'), await status(a, id));
    await box(a, id).fill('');
    await look();
    await a.card(id).getByRole('button', { name: '不发了' }).click();
    await a.deaf(false);
    await reads(a);
    await a.line(id).waitFor();
    ok('the tap had arrived, and its retry is refused at the door: the reading knows it as his own', disk(id) === 'yes' && !(await all(a, id)).includes('在别处'), await all(a, id));
  });

  await story('the tap had arrived, the next one with words is refused at the door', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost');
    await door(a, true);
    await box(a, id).fill('先问合作方');
    await look();
    await a.card(id).locator('.retry').click();
    await a.has(id, '不会记成两次');
    await look();
    await alone(a, id).click();
    await a.has(id, '没有存上：');
    ok('the tap had arrived, the next one with words is refused at the door: the answer stays in doubt', (await status(a, id)).includes('你先前点的「同意」不确定有没有存上。'), await status(a, id));
  });

  // ─── The same words more than once ───
  await story('two taps with the same words, then the words alone', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await box(a, id).fill('先问合作方');
    await lost(a, id, 'lost', 'yes');
    await look();
    a.how = 'abort';
    await pick(a, id, 'no').click();
    await a.waitForFunction((i) => document.querySelector(`[data-card="${i}"] [data-choice="no"][aria-pressed="true"]`) && !document.querySelector(`[data-card="${i}"] .busy`), id);
    a.how = 'ok';
    await look();
    await alone(a, id).click();
    await a.line(id).waitFor();
    ok('two taps with the same words, then the words alone: they stand on the disk once', disk(id) === 'yes:先问合作方' && await box(a, id).count() === 0, `${disk(id)} ${await all(a, id)}`);
  });
  for (const then of ['he sends them at once', 'a reading comes first']) {
    await story(`the words had gone out with the first tap, the second is refused, ${then}`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      await box(a, id).fill('先问合作方');
      await lost(a, id, 'lost', 'yes');
      await look();
      await pick(a, id, 'no').click();
      await a.has(id, '你先前那一下已经记上了');
      if (then === 'a reading comes first') { await a.deaf(false); await reads(a); } else {
        await sleep(3100);
        await alone(a, id).click();
        await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .busy`), id);
      }
      ok(`the words had gone out with the first tap, the second is refused, ${then}: they are on the disk once and not in his box`, disk(id) === 'yes:先问合作方' && (await box(a, id).count() === 0 || await box(a, id).inputValue() === ''), `${disk(id)} ${await all(a, id)}`);
    });
  }
  await story('two taps on one answer, the second refused, then words lost', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost', 'yes');
    await box(a, id).fill('先问合作方');
    await look();
    await a.card(id).locator('.retry').click();
    await a.has(id, '刚才这一下没有记');
    await sleep(3100);
    a.how = 'lost';
    await alone(a, id).click();
    await a.has(id, '不会记成两次');
    a.how = 'ok';
    const first = await status(a, id);
    await a.deaf(false);
    await reads(a);
    ok('two taps on one answer, the second refused, then words lost: it is not said of his words that they were not saved', disk(id) === 'yes | :先问合作方' && [first, await status(a, id)].every((x) => x.includes('你先前那一下已经记上了') && !x.includes('刚才这一下')), `${disk(id)} ${first} / ${await status(a, id)}`);
  });
  await story('the words had gone out with the tap, and he changed the answer on another screen', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await box(a, id).fill('先问合作方');
    await lost(a, id, 'lost', 'yes');
    await look();
    a.how = 'abort';
    await alone(a, id).click();
    await a.has(id, '不会记成两次。你先前点的');
    a.how = 'ok';
    await elsewhere(id, 'later');
    await a.deaf(false);
    await reads(a);
    const says = await status(a, id);
    ok('the words had gone out with the tap, and he changed the answer on another screen: they are not shown as unsent', disk(id) === 'yes:先问合作方 | later' && await box(a, id).inputValue() === '' && says.includes('你先前那一下也记着') && !says.includes('还在') && !says.includes('✓'), `${disk(id)} ${says}`);
  });
  await story('the tap is known, a lane works on it, and he writes once more', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await box(a, id).fill('先问合作方');
    await lost(a, id, 'lost', 'yes');
    take(id); // pickup precedes the later words, which would otherwise supersede the tap
    await writes(a, id, '第二句');
    await a.line(id).waitFor();
    await a.deaf(false);
    await reads(a);
    await a.has(id, '有人在做了，要改请留言');
    await sleep(3100);
    await a.deaf(true);
    await a.line(id).locator('[data-act="comment"]').click();
    await writes(a, id, '先问合作方');
    await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] textarea`), id);
    const says = await all(a, id);
    ok('the tap is known, a lane works on it, and he writes once more: the card stays with the lane', says.includes('有人在做了，要改请留言') && await a.card(id).locator('[data-act="change"]').count() === 0, says);
    ok('the tap is known, a lane works on it, and he writes once more: these words are new', disk(id) === 'yes:先问合作方 | :第二句 | :先问合作方', disk(id));
  });

  // ─── Two taps, two sentences ───
  for (const second of ['abort', 'refused']) {
    await story(`the first tap had arrived, the second not (${second})`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      await lost(a, id, 'lost', 'yes');
      await look();
      a.how = second === 'abort' ? 'abort' : 'lost'; // the server says no to it, and that reply is lost
      await pick(a, id, 'no').click();
      await a.waitForFunction((i) => document.querySelector(`[data-card="${i}"] [data-choice="no"][aria-pressed="true"]`) && !document.querySelector(`[data-card="${i}"] .busy`), id);
      await writes(a, id, '先问合作方');
      await a.line(id).waitFor();
      const says = await all(a, id);
      ok(`the first tap had arrived, the second not (${second}): the line names the one that counts`, disk(id) === 'yes | :先问合作方' && /✓ 已记下 \d\d:\d\d\s*· 同意/.test(says) && !says.includes('「不同意」其实记上了'), `${disk(id)} ${says}`);
      await a.deaf(false);
      await reads(a);
      ok(`the first tap had arrived, the second not (${second}): and what became of the other`, (await all(a, id)).includes('你先前点的「不同意」没有记上。要换就点「改」。'), await all(a, id));
    });
  }
  await story('words sent twice after one tap', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'abort');
    await writes(a, id, '第一句', 'lost');
    await writes(a, id, '第二句');
    await a.has(id, '已记下');
    await a.deaf(false);
    await reads(a);
    ok('words sent twice after one tap: the first words are not taken for the tap', disk(id) === ':第一句 | :第二句' && (await status(a, id)).includes('「同意」没有记上') && await pick(a, id, 'yes').isEnabled(), `${disk(id)} ${await status(a, id)}`);
  });

  // ─── The question had no reply either ───
  await story('neither arrived', async (own) => {
    const { id } = ask();
    ask(); // the list of titles needs two
    const a = await own({ ...PHONE });
    await lost(a, id, 'abort', 'yes', 'tap');
    await asks(a, id, 'tap');
    a.how = 'abort';
    await alone(a, id).tap();
    await a.has(id, '不会记成两次。你先前点的');
    const says = await status(a, id);
    ok('neither arrived: both are said', says.includes('这句话不确定有没有存上：连不上服务器。点「再试一次」，只发这句话，不会记成两次。你先前点的「同意」也不确定有没有存上。') && await a.card(id).locator('.retry').innerText() === '再试一次', says);
    ok('neither arrived: the list of titles still says that a tap had no reply', (await a.locator('#toc').innerText()).includes('没有等到回音'), await a.locator('#toc').innerText());
    await a.deaf(false);
    await a.reload();
    await a.waitForSelector('#rest span');
    await a.card(id).locator('.retry').waitFor();
    ok('neither arrived: and after a reload', (await status(a, id)).includes('你先前点的「同意」也不确定有没有存上。') && await box(a, id).inputValue() === Q, await status(a, id));
    a.how = 'ok';
    await look();
    await a.card(id).locator('.retry').tap();
    await a.has(id, '已记下');
    ok('neither arrived: 再试一次 sends the question and no answer', disk(id) === `:${Q}` && (await status(a, id)).includes('「同意」没有记上'), `${disk(id)} ${await status(a, id)}`);
  });
  await story('the question is given up', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'abort');
    await asks(a, id);
    a.how = 'abort';
    await alone(a, id).click();
    await a.has(id, '不会记成两次。你先前点的');
    await box(a, id).fill('');
    await look();
    a.how = 'ok';
    await a.card(id).getByRole('button', { name: '不发了' }).click();
    ok('the question is given up: the tap without a reply is back in sight', await pressed(a, id) === 1 && (await status(a, id)).includes('不确定有没有存上') && !(await status(a, id)).includes('你先前点的'), await status(a, id));
    await a.deaf(false);
    await a.reload();
    await a.waitForSelector('#rest span');
    ok('the question is given up: also after a reload', await pressed(a, id) === 1 && await a.card(id).getByRole('button', { name: '再试一次' }).count() === 1);
    await look();
    await a.card(id).getByRole('button', { name: '再试一次' }).click();
    await a.line(id).waitFor();
    ok('the question is given up: and can be sent again', disk(id) === 'yes', disk(id));
  });
  await story('the question is refused for certain', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'abort');
    await door(a, true);
    await box(a, id).fill('再想想');
    await look();
    await alone(a, id).click();
    await a.waitForFunction((i) => /没有存上/.test(document.querySelector(`[data-card="${i}"] .status`).textContent), id);
    ok('the question is refused for certain: the tap is still in doubt', /没有存上：.*你先前点的「同意」不确定有没有存上。/.test(await status(a, id)), await status(a, id));
    await door(a, false);
    await a.deaf(false);
    await a.reload();
    await a.waitForSelector('#rest span');
    ok('the question is refused for certain: a reload keeps the doubt and his words', await pressed(a, id) === 1 && (await status(a, id)).includes('不确定有没有存上') && await box(a, id).inputValue() === '再想想', await status(a, id));
  });
  for (const [name, question, then] of [['the tap had arrived, the question not', 'abort', ''], ['both had arrived', 'lost', ` | :${Q}`]]) {
    await story(`a reading finds that ${name}`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      await lost(a, id, 'lost');
      await asks(a, id);
      a.how = question;
      await alone(a, id).click();
      await a.has(id, '不会记成两次。你先前点的');
      a.how = 'ok';
      await a.deaf(false);
      await reads(a);
      await a.line(id).waitFor();
      const says = await all(a, id);
      ok(`a reading finds that ${name}: the tap is told as his own, not as an answer from elsewhere`, disk(id) === `yes${then}` && /✓ 已记下 \d\d:\d\d\s*· 同意/.test(says) && !says.includes('在别处') && !says.includes('也不确定'), says);
      if (then) { ok(`a reading finds that ${name}: he reads both`, says.includes('✓ 补的那句话也记下了') && says.includes('「同意」其实记上了') && await box(a, id).count() === 0, says); return; }
      ok(`a reading finds that ${name}: his question stands open under it`, await box(a, id).inputValue() === Q && await a.card(id).locator('.retry').count() === 1, says);
      await sleep(3100);
      await a.card(id).locator('.retry').click();
      await a.has(id, '补的那句话也记下了');
      ok(`a reading finds that ${name}: and goes out once`, disk(id) === `yes | :${Q}`, disk(id));
    });
  }
  await story('a reading finds that the question had arrived, the tap not', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'abort');
    await asks(a, id);
    a.how = 'lost';
    await alone(a, id).click();
    await a.has(id, '不会记成两次。你先前点的');
    a.how = 'ok';
    await a.deaf(false);
    await reads(a);
    await a.waitForFunction((i) => !document.querySelector(`[data-card="${i}"] .retry`), id);
    ok('a reading finds that the question had arrived, the tap not: he reads both', disk(id) === `:${Q}` && /已记下 \d\d:\d\d，只有这句话。\s*你先前点的「同意」没有记上/.test(await status(a, id)) && await box(a, id).inputValue() === '' && await pressed(a, id) === 0, `${disk(id)} ${await status(a, id)}`);
  });

  await story('a reading finds that the question had arrived, the tap not, and another answer', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'abort');
    await asks(a, id);
    a.how = 'lost';
    await alone(a, id).click();
    await a.has(id, '不会记成两次。你先前点的');
    a.how = 'ok';
    await elsewhere(id, 'later');
    await a.deaf(false);
    await reads(a);
    await a.has(id, '在别处已经答过了');
    const says = await status(a, id);
    ok('a reading finds that the question had arrived, the tap not, and another answer: he reads all three', disk(id) === `:${Q} | later` && /✓ 已记下 \d\d:\d\d，只有这句话。/.test(says) && says.includes('你先前点的「同意」没有记上。') && says.includes('「先放着」') && await box(a, id).inputValue() === '', `${disk(id)} ${says}`);
  });

  // ─── The tap arrives after the question ───
  for (const then of ['he reads on', 'he taps another answer']) {
    await story(`it arrives late, ${then}`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      let sent = '';
      a.on('request', (r) => { if (r.url().endsWith('/api/say') && !sent) sent = r.postData(); });
      await lost(a, id, 'abort');
      await asks(a, id);
      await alone(a, id).click();
      await a.has(id, '「同意」没有记上');
      const late = await fetch(`${url}api/say`, { method: 'POST', headers: { ...as('kim'), 'Content-Type': 'application/json', Origin: url.slice(0, -1) }, body: sent });
      if (!late.ok) throw new Error(`late: ${late.status}`);
      if (then === 'he reads on') {
        await a.deaf(false);
        await reads(a);
        await a.line(id).waitFor();
        const says = await all(a, id);
        ok(`it arrives late, ${then}: the page corrects itself`, says.includes('「同意」其实记上了') && !says.includes('没有记上') && !says.includes('在别处'), says);
        return;
      }
      await look();
      await pick(a, id, 'no').click();
      await a.has(id, '你先前那一下已经记上了');
      await a.deaf(false);
      await reads(a);
      ok(`it arrives late, ${then}: he is told that the first one was his own`, disk(id) === `:${Q} | yes` && !(await all(a, id)).includes('在别处') && (await status(a, id)).includes('你点的「不同意」没有记上。'), `${disk(id)} ${await all(a, id)}`);
      await sleep(3100);
      await writes(a, id, '再想想');
      const says = await status(a, id);
      ok(`it arrives late, ${then}: his next words are saved, and nothing beside that says the opposite`, disk(id) === `:${Q} | yes | :再想想` && says.includes('✓ 已记下') && says.includes('你点的「不同意」没有记上。') && !says.includes('刚才这一下'), says);
    });
  }

  // ─── Somebody answered, or took it back ───
  await story('answered elsewhere meanwhile', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'abort');
    await asks(a, id);
    await elsewhere(id, 'later');
    await alone(a, id).click();
    await a.has(id, '已记下');
    ok('answered elsewhere meanwhile: the reply tells about his tap', (await status(a, id)).includes('你先前点的「同意」没有记上。'), await status(a, id));
    await a.deaf(false);
    await reads(a);
    await a.has(id, '在别处已经答过了');
    const says = await status(a, id);
    ok('answered elsewhere meanwhile: which answer stands, and that his tap does not', disk(id) === `later | :${Q}` && says.includes('「先放着」') && says.includes('「同意」没有记上') && says.includes('✓ 已记下'), says);
  });
  for (const [name, meanwhile, word] of [['answered elsewhere', (id) => elsewhere(id, 'later'), '在别处已经答过了'], ['taken back', async (id) => withdraw(id), '刚被撤回']]) {
    await story(`the question is still in the box, ${name}`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      await lost(a, id, 'abort');
      await asks(a, id);
      a.how = 'abort';
      await alone(a, id).click();
      await a.has(id, '不会记成两次。你先前点的');
      a.how = 'ok';
      await meanwhile(id);
      await a.deaf(false);
      await reads(a);
      const says = await status(a, id);
      ok(`the question is still in the box, ${name}: what has happened`, says.includes(word), says);
      ok(`the question is still in the box, ${name}: he reads that his tap was not saved, and keeps his words`, says.includes('你点的「同意」没有记上') && await box(a, id).inputValue() === Q, says);
      await a.reload();
      await a.waitForSelector('#rest span');
      const later = await a.row(id).textContent();
      ok(`the question is still in the box, ${name}: a reload does not bring the doubt about his tap back`, later.includes('你先前点的「同意」没有记上。') && /没有等到回音/.test(later) && !later.includes('都没有等到') && !later.includes('也不确定'), later);
    });
  }

  await story('his tap had arrived, and he changed it on another screen', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost');
    await asks(a, id);
    a.how = 'abort';
    await alone(a, id).click();
    await a.has(id, '不会记成两次。你先前点的');
    a.how = 'ok';
    await elsewhere(id, 'later');
    await a.deaf(false);
    await reads(a);
    const says = await status(a, id);
    ok('his tap had arrived, and he changed it on another screen: it is not called lost', says.includes('「先放着」。你先前那一下也记着，算数的是后来这个。') && !says.includes('没有记上') && await box(a, id).inputValue() === Q, says);
    await sleep(3100);
    await alone(a, id).click();
    await a.has(id, '✓ 已记下');
    const then = await status(a, id);
    ok('his tap had arrived, and he changed it on another screen: his question goes out, and the tap is told once', disk(id) === `yes | later | :${Q}` && then.split('你先前').length === 2 && then.includes('「先放着」'), `${disk(id)} ${then}`);
  });
  await story('his tap had arrived, he changed it on another screen, and a lane works on that', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost');
    await asks(a, id);
    a.how = 'abort';
    await alone(a, id).click();
    await a.has(id, '不会记成两次。你先前点的');
    a.how = 'ok';
    await elsewhere(id, 'later');
    take(id);
    await a.deaf(false);
    await reads(a);
    await a.has(id, '有人照着在做');
    const says = await status(a, id);
    ok('his tap had arrived, he changed it on another screen, and a lane works on that: it is not called lost', disk(id) === 'yes | later' && says.includes('这一条已经答了「先放着」') && !says.includes('没有记上') && await box(a, id).inputValue() === Q, `${disk(id)} ${says}`);
  });
  // The reply to his words is the first he hears of it: no reading comes through.
  for (const [name, how, then, tap] of [['had arrived', 'lost', 'yes | no', '其实记上了'], ['never arrived', 'abort', 'no', '没有记上']]) {
    await story(`his tap ${name}, another answer counts, and only the reply to his words says so`, async (own) => {
      const { id } = ask(), a = await own(DESK), as1 = `his tap ${name}, another answer counts, and only the reply to his words says so`;
      await lost(a, id, how);
      await elsewhere(id, 'no');
      await asks(a, id);
      await alone(a, id).click();
      await a.has(id, '✓ 已记下');
      const says = await status(a, id);
      ok(`${as1}: which answer counts`, disk(id) === `${then} | :${Q}` && says.includes(`你先前点的「同意」${tap}。`) && says.includes('在别处已经答过了') && says.includes('「不同意」') && !says.includes('要选就再点一次'), `${disk(id)} ${says}`);
      await a.deaf(false);
      await reads(a);
      ok(`${as1}: the next reading changes nothing about it`, await status(a, id) === says, await status(a, id));
      await sleep(3100);
      await a.card(id).getByRole('button', { name: '改成「同意」' }).click();
      await a.has(id, '· 同意');
      ok(`${as1}: he can go over to the other one`, disk(id) === `${then} | :${Q} | yes`, disk(id));
    });
  }
  await story('a lane works on another answer, and only the reply to his words says that it counts', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost');
    await elsewhere(id, 'no');
    take(id);
    await asks(a, id);
    await alone(a, id).click();
    await a.has(id, '✓ 已记下');
    const says = await status(a, id);
    await a.deaf(false);
    await reads(a);
    const then = await status(a, id);
    ok('a lane works on another answer, and only the reply to his words says that it counts: the reading takes the buttons away', says.includes('「不同意」') && then.includes('这一条已经答了「不同意」，有人照着在做') && !then.includes('改成'), `${says} / ${then}`);
  });
  await story('under a decided question another answer counts, and only the reply to his words says so', async (own) => {
    const { id } = ask();
    await elsewhere(id, 'yes');
    const a = await own(DESK);
    await a.row(id).locator('[data-act="change"]').click();
    await look();
    a.how = 'lost';
    await a.deaf(true);
    await a.row(id).locator('[data-choice="no"]').click();
    await a.row(id).locator('.retry').waitFor();
    await elsewhere(id, 'later');
    await writes(a, id, '先问合作方');
    await a.waitForFunction((i) => document.querySelector(`[data-card="${i}"]`)?.innerText.includes('✓ 已记下'), id);
    const says = await a.row(id).innerText();
    ok('under a decided question another answer counts, and only the reply to his words says so: the row shows it', disk(id) === 'yes | no | later | :先问合作方' && /你选了\s*先放着/.test(says) && !says.includes('没有记上'), `${disk(id)} ${says}`);
  });
  // The server shows a mail address as [邮箱]. Words that he really wrote like that are not the ones that were saved.
  for (const then of ['and another answer counts', 'after a tap that was refused']) {
    await story(`words that only look like the saved ones, ${then}`, async (own) => {
      const { id } = ask(), a = await own(DESK), first = '问 a@example.org', now = '问 [邮箱]';
      await box(a, id).fill(first);
      await lost(a, id, 'lost');
      if (then === 'and another answer counts') {
        await writes(a, id, now, 'abort');
        await a.has(id, '不确定有没有存上');
        await elsewhere(id, 'later');
      } else {
        await box(a, id).fill(now);
        await look();
        await pick(a, id, 'no').click();
        await a.has(id, '你先前那一下已经记上了');
      }
      await a.deaf(false);
      await reads(a);
      ok(`words that only look like the saved ones, ${then}: they stay in the box`, disk(id).startsWith(`yes:${first}`) && !disk(id).includes(now) && await box(a, id).inputValue() === now, `${disk(id)} ${await all(a, id)}`);
    });
  }
  await story('words that only look like the saved ones', async (own) => {
    const { id } = ask(), a = await own(DESK), first = '问 a@example.org', then = '问 [邮箱]';
    await box(a, id).fill(first);
    await lost(a, id, 'lost');
    await writes(a, id, then, 'abort');
    await a.has(id, '不确定有没有存上');
    await a.deaf(false);
    await reads(a);
    await a.line(id).waitFor();
    ok('words that only look like the saved ones: they stay in the box', disk(id) === `yes:${first}` && await a.card(id).locator('textarea').inputValue() === then, `${disk(id)} ${await all(a, id)}`);
    await sleep(3100);
    await a.card(id).locator('.retry').click();
    await a.has(id, '补的那句话也记下了');
    ok('words that only look like the saved ones: they are saved as his own', disk(id) === `yes:${first} | :${then}`, disk(id));
  });
  for (const [name, end, word] of [['taken back', async (id) => withdraw(id), '刚被撤回'], ['taken by a lane', async (id) => { await elsewhere(id, 'later'); take(id); }, '有人照着在做']]) {
    await story(`the question is saved and then ${name}`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      await lost(a, id, 'abort');
      await asks(a, id);
      await alone(a, id).click();
      await a.has(id, '要选就再点一次');
      await end(id);
      await a.deaf(false);
      await reads(a);
      const says = await status(a, id);
      ok(`the question is saved and then ${name}: no word about an answer that he can not tap`, says.includes(word) && says.includes('「同意」没有记上。') && !says.includes('要选就再点一次') && !says.includes('要换就点'), says);
    });
  }
  /** Another screen has answered, and he goes over to another answer: that has no reply. */
  const over = async (own, how) => {
    const { id } = ask(), a = await own(DESK);
    await box(a, id).fill('先问合作方');
    await elsewhere(id, 'later');
    await reads(a);
    await a.has(id, '在别处已经答过了');
    await sleep(3100);
    await a.deaf(true);
    a.how = how;
    await a.card(id).getByRole('button', { name: '改成「同意」' }).click();
    await a.card(id).locator('.retry').waitFor();
    return { id, a };
  };
  for (const then of ['', 'words']) {
    await story(`a 改成 that had arrived${then && ', then words'}`, async (own) => {
      const { id, a } = await over(own, 'lost');
      if (then) await writes(a, id, '先问合作方，再定', 'abort');
      a.how = 'ok';
      await a.deaf(false);
      await reads(a);
      const says = await all(a, id);
      ok(`a 改成 that had arrived${then && ', then words'}: it is his own, not one from elsewhere`, disk(id) === 'later | yes:先问合作方' && /✓ 已记下 \d\d:\d\d\s*· 同意/.test(says) && !says.includes('在别处'), `${disk(id)} ${says}`);
      if (then) ok('a 改成 that had arrived, then words: they are still there to send', await box(a, id).inputValue() === '先问合作方，再定', says);
    });
  }
  await story('the words had gone out with a 改成, then alone', async (own) => {
    const { id, a } = await over(own, 'lost');
    await writes(a, id, '先问合作方', 'abort');
    await a.deaf(false);
    await reads(a);
    await a.line(id).waitFor();
    const says = await all(a, id);
    ok('the words had gone out with a 改成, then alone: they are saved, and no box is open with them', disk(id) === 'later | yes:先问合作方' && await box(a, id).count() === 0 && says.split('先问合作方').length === 2, `${disk(id)} ${says}`);
  });
  await story('a lost 改成, then words lost too', async (own) => {
    const { id, a } = await over(own, 'abort');
    await writes(a, id, '先问合作方，再定', 'abort');
    const other = ask(); // a reading that brings nothing new would look at nothing
    await a.deaf(false);
    await reads(a);
    await a.card(other.id).first().waitFor({ state: 'attached' });
    const says = await status(a, id);
    ok('a lost 改成, then words lost too: the doubt stays, beside the answer that stands', says.includes('你先前点的「同意」也不确定有没有存上。') && await a.card(id).locator('.retry').isEnabled() && says.includes('「先放着」'), says);
  });
  await story('a lost 改成, then words', async (own) => {
    const { id, a } = await over(own, 'abort');
    await writes(a, id, '先问合作方，再定');
    await a.deaf(false);
    await reads(a);
    const says = await status(a, id);
    ok('a lost 改成, then words: he reads again which answer stands, and can go with it', disk(id) === 'later | :先问合作方，再定' && says.includes('「先放着」') && says.includes('「同意」没有记上') && await a.card(id).getByRole('button', { name: '就用那个答案' }).isEnabled(), `${disk(id)} ${says}`);
  });

  await story('a lost 改成, then words given up', async (own) => {
    const { id, a } = await over(own, 'abort');
    await writes(a, id, '先问合作方，再定', 'abort');
    await box(a, id).fill('');
    await look();
    await a.card(id).getByRole('button', { name: '不发了' }).click();
    const says = await status(a, id);
    ok('a lost 改成, then words given up: the button names the answer that it would record', says.includes('你点过「同意」，不确定有没有存上') && await a.card(id).locator('.retry').innerText() === '再试一次「同意」' && says.includes('「先放着」'), says);
  });
  await story('his own first tap stands, he goes over to another answer, and that is lost', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await lost(a, id, 'lost', 'yes');
    await look();
    await pick(a, id, 'no').click();
    await a.has(id, '你先前那一下已经记上了');
    await sleep(3100);
    a.how = 'abort';
    await a.card(id).getByRole('button', { name: '改成「不同意」' }).click();
    await a.card(id).locator('.retry').waitFor();
    await writes(a, id, '先问合作方');
    await a.has(id, '✓ 已记下');
    const says = await status(a, id);
    ok('his own first tap stands, he goes over to another answer, and that is lost: the first one is still his own', disk(id) === 'yes | :先问合作方' && says.includes('你先前那一下已经记上了') && says.includes('「不同意」没有记上') && !says.includes('在别处'), `${disk(id)} ${says}`);
  });

  // ─── A change of an answer; a thing he does himself ───
  await story('a lane is at work when he changes his mind, then words lost', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await change(a, id);
    await a.deaf(true);
    take(id);
    await sleep(3100);
    await pick(a, id, 'no').click();
    await a.has(id, '有人照着在做');
    await sleep(3100);
    await writes(a, id, '先别做', 'abort');
    const says = await status(a, id);
    ok('a lane is at work when he changes his mind, then words lost: no answer is on offer again', says.includes('不会记成两次') && says.includes('有人照着在做') && await a.card(id).locator('[data-choice]:visible').count() === 0, says);
  });
  await story('a part of it is done, and the question is taken back', async (own) => {
    const { id } = ask(HAND), a = await own(DESK);
    await a.sat();
    await look();
    await pick(a, id, 'part').click();
    await a.has(id, '这一条留着');
    await withdraw(id);
    await reads(a);
    const says = await status(a, id);
    ok('a part of it is done, and the question is taken back: it does not say that the question stays', says.includes('刚被撤回') && says.includes('✓ 已记下') && !says.includes('这一条留着'), says);
  });
  await story('a lost change, then 留言', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await change(a, id);
    await lost(a, id, 'abort', 'no');
    await a.deaf(false);
    await a.reload();
    await a.waitForSelector('#rest span');
    await a.row(id).locator('[data-act="comment"]').click();
    await look();
    const says = await a.row(id).locator('.status').innerText();
    ok('a lost change, then 留言: the button that would change his answer says so', says.includes('你点过「不同意」，不确定有没有存上') && await a.row(id).locator('.retry').innerText() === '再试一次「不同意」', says);
    await box(a, id).fill('只是一句话');
    await look();
    await alone(a, id).click();
    await a.has(id, '已记下');
    await reads(a);
    ok('a lost change, then 留言: his words go out alone', disk(id) === 'yes | :只是一句话' && /✓ 已记下 \d\d:\d\d，只有这句话。你先前点的「不同意」没有记上。要换就点「改」。/.test(await a.row(id).textContent()), `${disk(id)} ${await a.row(id).textContent()}`);
  });
  await story('a lost change, then 留言, and he goes on writing', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await change(a, id);
    await lost(a, id, 'abort', 'no');
    await a.deaf(false);
    await a.reload();
    await a.waitForSelector('#rest span');
    await a.row(id).locator('[data-act="comment"]').click();
    await a.deaf(true);
    await writes(a, id, '只是一句话', 'lost');
    await a.has(id, '也不确定有没有存上');
    await box(a, id).fill('只是一句话，还有一句');
    await a.deaf(false);
    await reads(a);
    const says = await a.row(id).textContent();
    ok('a lost change, then 留言, and he goes on writing: what became of the change is said beside his open box', says.includes('你先前点的「不同意」没有记上。要换就点「改」。') && says.split('✓ 已记下').length === 2 && await box(a, id).inputValue() === '只是一句话，还有一句', says);
  });
  await story('a change he has ended after words that were refused', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await change(a, id);
    await lost(a, id, 'abort', 'no');
    await door(a, true);
    await box(a, id).fill('只是一句话');
    await sleep(3100);
    await alone(a, id).click();
    await a.has(id, '没有存上：');
    await box(a, id).fill('');
    await look();
    await a.card(id).getByRole('button', { name: '不改了' }).click();
    await door(a, false);
    await a.deaf(false);
    await reads(a);
    await a.reload();
    await a.waitForSelector('#rest span');
    ok('a change he has ended after words that were refused: a reload does not bring it back', !/点过|不确定/.test(await a.row(id).textContent()), await a.row(id).textContent());
  });
  await story('a change he has given up, then words', async (own) => {
    const { id } = ask(), a = await own(DESK);
    await change(a, id);
    await lost(a, id, 'abort', 'no');
    await sleep(3100); // the reading after his answer has moved the buttons
    await a.card(id).getByRole('button', { name: '不改了' }).click();
    await a.has(id, '点过「不同意」，没有等到回音');
    await look();
    await a.line(id).locator('[data-act="comment"], [data-act="change"]').last().click();
    await writes(a, id, '只是一句话', 'abort');
    await box(a, id).fill('');
    await look();
    await a.card(id).getByRole('button', { name: '不发了' }).click();
    ok('a change he has given up, then words: it does not come back', await pressed(a, id) === 0 && await a.card(id).locator('.retry').count() === 0 && disk(id) === 'yes', await status(a, id));
  });
  for (const [name, how, says, then] of [['did not arrive', 'abort', '你先前点的「不同意」没有记上。要换就点「改」。', ''], ['had arrived', 'lost', '你先前点的「不同意」其实记上了', ' | no']]) {
    await story(`a change that ${name}, then words`, async (own) => {
      const { id } = ask(), a = await own(DESK);
      await change(a, id);
      await lost(a, id, how, 'no');
      await box(a, id).fill('再想想');
      await look();
      await alone(a, id).click();
      await a.has(id, '补的那句话也记下了');
      const line = await all(a, id);
      ok(`a change that ${name}, then words: the line names the answer that counts`, disk(id) === `yes${then} | :再想想` && line.includes(then ? '· 不同意' : '· 同意') && line.includes(says), `${disk(id)} ${line}`);
    });
  }
  for (const [name, how, says, then] of [['did not arrive', 'abort', '你先前点的「做了一部分」没有记上。要选就再点一次。', ''], ['had arrived', 'lost', '你先前点的「做了一部分」其实记上了。', 'part | ']]) {
    await story(`a part of it that ${name}, then a question`, async (own) => {
      const { id } = ask(HAND), a = await own({ ...PHONE });
      await lost(a, id, how, 'part', 'tap');
      await asks(a, id, 'tap');
      await alone(a, id).tap();
      await a.has(id, '已记下');
      ok(`a part of it that ${name}, then a question: the reply tells`, disk(id) === `${then}:${Q}` && (await status(a, id)).includes(says), `${disk(id)} ${await status(a, id)}`);
      await a.deaf(false);
      await reads(a);
      ok(`a part of it that ${name}, then a question: the reading says the same`, (await status(a, id)).includes(says) && await pick(a, id, 'done').isEnabled() && await pressed(a, id) === 0, await status(a, id));
    });
  }
  await story('the question gets other words meanwhile', async (own) => {
    const card = ask(), { id } = card, a = await own(DESK);
    await lost(a, id, 'abort');
    await asks(a, id);
    put({ ...card, what: '示例：换过的一段。' });
    await alone(a, id).click();
    await a.has(id, '已记下');
    ok('the question gets other words meanwhile: a question about it is still taken', disk(id) === `:${Q}` && (await status(a, id)).includes('「同意」没有记上'), `${disk(id)} ${await status(a, id)}`);
    await a.deaf(false);
    await reads(a);
    ok('the question gets other words meanwhile: he sees the new ones and can answer', (await all(a, id)).includes('换过的一段') && await pick(a, id, 'yes').isEnabled(), await all(a, id));
  });
  ok('no fault in the console', counted.problems.length === 0, counted.problems.join(' / '));
  await finish();
} catch (e) { await finish(e); }
