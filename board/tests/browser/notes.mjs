// Notes: a pile becomes single notes, each with its thread, and what the page says about them is true.
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core [ENGINE=webkit] [ONLY='part of a name'] node board/tests/browser/notes.mjs SCRATCH [PORT]
// Notes are made the way he and the lanes make them: POST /api/note and `board note`. Pictures of
// every state go into SCRATCH/shots.
import { writeFileSync } from 'node:fs';
import path from 'node:path';
import { stories } from './stories.mjs';

const { ok, sleep, look, reach, read, board, seed, open, as, url, shots, run, engine, counted, PHONE, finish, ask, story, withdraw, elsewhere: chooses } = await stories('notes.mjs', 18951);
const state = async (login = 'kim') => (await fetch(`${url}api/state`, { headers: as(login) })).json();
const disk = async () => (await state()).notes.items;
/** He does it on another screen. */
const elsewhere = async (body) => {
  const res = await fetch(`${url}api/note`, { method: 'POST', headers: { ...as('kim'), 'Content-Type': 'application/json', Origin: url.slice(0, -1) }, body: JSON.stringify({ request_id: crypto.randomUUID(), ...body }) });
  if (!res.ok) throw new Error(`elsewhere: ${res.status} ${await res.text()}`);
  return res.json();
};
const leaves = async (...items) => (await elsewhere({ do: 'add', items })).items.map((x) => x.id);
const lastOf = async (id) => (await disk()).find((x) => x.id === id).last;
const does = async (id, what) => elsewhere({ do: what, note: id, seen: await lastOf(id) });
/** What a lane has to name when it writes: the last line of `show`, "read 12 answer 3". */
const numbers = (id) => board('note', 'show', String(id)).trim().split('\n').at(-1).split(' ').map((w, i) => (i % 2 ? w : `--${w}`));
/** A lane writes. */
const lane = async (id, to, ...text) => board('note', 'say', String(id), ...numbers(id), '--state', to, '--lane', 'demo', ...text);
/** A lane makes pieces of his words into notes of their own. */
const splits = (id, ...items) => {
  const file = path.join(run, `pieces-${id}.json`);
  writeFileSync(file, JSON.stringify({ items }));
  return board('note', 'split', String(id), file, ...numbers(id), '--lane', 'demo');
};
/** The step that has the frame. */
const framed = async (a, id) => (await row(a, id).locator('.acts .btn:not(.ghost)').allInnerTexts()).map((t) => t.replace(/\s*→\s*$/, ''));
const box = (a) => a.locator('#note-new'), pile = (a) => a.locator('.pile'), leave = (a) => pile(a).locator('.btn.primary');
/** A pile that he wants as several notes. */
const several = async (a, text) => { await box(a).fill(text); await pile(a).getByRole('button', { name: /^分成 \d+ 条$/ }).click(); };
/** The part at the foot: what is over, and the search. */
const fold = (a) => a.locator('#notes > .list > .fold');
const row = (a, id) => a.locator(`#notes [data-note="${id}"]`);
const button = (a, id, name) => row(a, id).locator('.acts').getByRole('button', { name, exact: true });
const has = (a, id, text) => a.waitForFunction(([i, t]) => document.querySelector(`#notes [data-note="${i}"]`)?.innerText.includes(t), [id, text])
  .catch(async () => { throw new Error(`#${id} never said "${text}": ${JSON.stringify([await row(a, id).allInnerTexts(), await note(a), a.sent.length])}`); });
/** Where it stands, the word at the right of its row. */
const word = async (a, id) => (await row(a, id).locator('.at').innerText()).replace(/\s+/g, ' ').trim();
/** The same without what it says about our having seen it. */
const stood = async (a, id) => (await word(a, id)).replace(/^(还没看|看过了)，/, '');
/** The list from top to bottom, and how far from its top each row stands. */
const rows = (a) => a.evaluate(() => { const l = document.querySelector('#notes .cards.notes'), top = l.getBoundingClientRect().top; return [...l.querySelectorAll('#notes [data-note]')].map((n) => [Number(n.dataset.note), Math.round(n.getBoundingClientRect().top - top)]); });
const order = async (a) => (await rows(a)).map(([id]) => id).join();
const note = (a) => a.evaluate(() => { const n = document.getElementById('toast'); return n.hidden ? '' : n.innerText; });
const SIX = '- 查一下域名哪天到期\n- 给 Lee 回信\n   他问的是合同那一页\n\n1. 订会议室\n2、看看新的打印机\n• 把上周的数字发我\n（3）记得买牛奶';
const SPLIT = ['- 查一下域名哪天到期', '- 给 Lee 回信\n   他问的是合同那一页', '1. 订会议室', '2、看看新的打印机', '• 把上周的数字发我', '（3）记得买牛奶'];
const DESK = { viewport: { width: 1440, height: 900 } };
/** A story that starts and ends without live notes. */
const tale = (name, tell) => story(name, async (own) => {
  for (const x of await disk()) if (!['closed', 'withdrawn'].includes(x.state)) await elsewhere({ do: x.can.includes('ok') ? 'ok' : 'drop', note: x.id, seen: x.last });
  await tell(async (o = DESK) => { const a = await own({ hash: '#/notes', ...o }); await a.waitForSelector('#note-new', { state: 'attached' }); return a; });
});

try {
  // ─── The pile ───
  for (const [where, size] of [['desk', DESK], ['phone', PHONE]]) {
    await tale(`a pile of six, ${where}`, async (own) => {
      const a = await own(size), known = (await disk()).length;
      ok(`a pile of six, ${where}: nothing written, nothing to send`, await leave(a).isDisabled() && !await a.locator('#note-count').isVisible());
      await several(a, SIX);
      ok(`a pile of six, ${where}: it says how many`, (await a.locator('#note-count').innerText()) === '会记成 6 条', await a.locator('#note-count').innerText());
      await sleep(250);
      await a.screenshot({ path: path.join(shots, `pile-${where}-before.png`) });
      a.how = 400;
      await leave(a).click();
      ok(`a pile of six, ${where}: not called saved while it is on its way`, /正在保存…/.test(await pile(a).innerText()) && !(await pile(a).innerText()).includes('已记下') && await leave(a).isDisabled());
      await pile(a).locator('.good').waitFor();
      const items = (await disk()).filter((x) => x.state === 'new');
      ok(`a pile of six, ${where}: six notes in his order`, JSON.stringify(items.map((x) => x.text)) === JSON.stringify(SPLIT) && (await disk()).length === known + 6, JSON.stringify(items.map((x) => x.text)));
      ok(`a pile of six, ${where}: saved with one request, and the box is empty`, a.sent.length === 1 && await box(a).inputValue() === '' && await a.evaluate(() => localStorage.getItem('board.note.draft') === null && localStorage.getItem('board.note.try') === null));
      ok(`a pile of six, ${where}: it says which they are`, new RegExp(`✓ 已记下 \\d\\d:\\d\\d，6 条：#${items[0].id} 到 #${items[5].id}。`).test((await pile(a).locator('.good').innerText()).replace(/\s+/g, ' ')), await pile(a).locator('.good').innerText());
      ok(`a pile of six, ${where}: each stands alone, and is not called read`, await word(a, items[5].id) === '还没看，排第 6 个', await row(a, items[5].id).innerText());
      ok(`a pile of six, ${where}: none waits for him`, (await a.locator('#tabs a', { hasText: '备忘' }).innerText()).trim() === '备忘');
      await a.screenshot({ path: path.join(shots, `pile-${where}-after.png`) });
    });
  }
  await tale('numbers of his', async (own) => {
    const a = await own(PHONE), live = async () => (await disk()).filter((x) => x.state === 'new').map((x) => x.text);
    const piles = [['1、查 A'], ['1. 交季度报告', '2. 14 号和 Lee 开会', '3. 订机票', '4. 查账单'], ['1、甲', '2、乙', '1、丙', '2、丁'], ['11、双十一的广告', '- 买票', '（12）月账单', '- [ ] 7 点出门']];
    let before = 0;
    for (const lines of piles) {
      await (lines.length > 1 ? several(a, lines.map((l) => `  ${l} `).join('\n')) : box(a).fill(`  ${lines[0]} `));
      await look();
      await leave(a).tap();
      await a.waitForFunction(() => document.getElementById('note-new').value === '');
      const got = (await live()).slice(before);
      ok(`numbers of his: ${lines.length} saved as he typed them: ${lines[0]}`, got.join('|') === lines.join('|'), got.join('|'));
      before += lines.length;
    }
  });
  await tale('what nobody can see', async (own) => {
    const a = await own();
    for (const text of ['\u200b', '\u0085\ufeff', '\u200b\u2060']) {
      await box(a).fill(text);
      ok(`what nobody can see: ${JSON.stringify(text)} is nothing to send`, await leave(a).isDisabled());
    }
    await several(a, '第一件\n\u200b\n\u0085\n第\u200b二件');
    ok('what nobody can see: such a line makes no note', (await a.locator('#note-count').innerText()) === '会记成 2 条', await a.locator('#note-count').innerText());
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    const live = (await disk()).filter((x) => x.state === 'new');
    ok('what nobody can see: inside his words it stays', live.map((x) => x.text).join('|') === '第一件|第\u200b二件', JSON.stringify(live.map((x) => x.text)));
    await look();
    await button(a, live[0].id, '回一句').click();
    await a.locator(`#note-say-${live[0].id}`).fill('\u200b');
    ok('what nobody can see: nor is it a reply', await row(a, live[0].id).getByRole('button', { name: '发出去' }).isDisabled());
  });
  await tale('all of it as one note', async (own) => {
    const a = await own();
    await box(a).fill('  三件事\n第一件\n- 第二件  ');
    ok('all of it as one note: it says so, and offers the other way', (await a.locator('#note-count').innerText()) === '会记成 1 条' && await a.getByRole('button', { name: '分成 3 条' }).isVisible());
    await a.reload();
    await a.waitForSelector('#note-new');
    ok('all of it as one note: the words and the switch survive a reload', (await box(a).inputValue()).includes('第二件') && (await a.locator('#note-count').innerText()) === '会记成 1 条');
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    const live = (await disk()).filter((x) => x.state === 'new');
    ok('all of it as one note: one, as he wrote it', live.length === 1 && live[0].text === '三件事\n第一件\n- 第二件', JSON.stringify(live.map((x) => x.text)));
    await several(a, '一\n二');
    ok('all of it as one note: apart when he says so', (await a.locator('#note-count').innerText()) === '会记成 2 条' && await a.getByRole('button', { name: '合成一条' }).isVisible());
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    await box(a).fill('三\n四');
    ok('all of it as one note: the next one is one note again', (await a.locator('#note-count').innerText()) === '会记成 1 条');
  });
  await tale('too much', async (own) => {
    const a = await own();
    await several(a, Array.from({ length: 51 }, (_, i) => `第 ${i} 件`).join('\n'));
    ok('too much: 51 notes are refused before they leave, in words', await leave(a).isDisabled() && (await pile(a).innerText()).includes('一次最多 50 条，现在 51 条'), await pile(a).innerText());
    await box(a).fill(`短的\n${'长'.repeat(4001)}`);
    ok('too much: which one is too long', await leave(a).isDisabled() && (await pile(a).innerText()).includes('第 2 条太长了，一条最多 4000 个字，现在 4001 个'));
    await box(a).fill(Array(5).fill('长'.repeat(3900)).join('\n'));
    ok('too much: all of it is too long', await leave(a).isDisabled() && (await pile(a).innerText()).includes('一次最多 16000 个字'));
    await box(a).fill('😀'.repeat(4000));
    ok('too much: a character is one character', await leave(a).isEnabled());
  });

  // ─── Lost replies ───
  await tale('a lost reply, then again', async (own) => {
    const a = await own(PHONE);
    await a.deaf(true);
    a.how = 'lost';
    await several(a, SIX);
    await leave(a).tap();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    const said = await pile(a).innerText();
    ok('a lost reply: nobody knows, and it says so', said.includes('不确定有没有存上') && said.includes('不会记成两遍') && !said.includes('已记下') && await box(a).inputValue() === SIX, said);
    await sleep(250);
    await a.screenshot({ path: path.join(shots, 'pile-lost.png') });
    a.how = 'ok';
    ok('a lost reply: the button says what it does', await leave(a).innerText() === '再试一次');
    await leave(a).tap();
    await pile(a).locator('.good').waitFor();
    ok('a lost reply, then again: the same request, and six notes', JSON.stringify(a.sent[0]) === JSON.stringify(a.sent[1]) && (await disk()).filter((x) => x.state === 'new').length === 6);
    await a.deaf(false);
  });
  await tale('a lost reply, found by reading', async (own) => {
    const a = await own();
    a.how = 'lost';
    await several(a, '一件事 a@example.com\n另一件');
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    ok('a lost reply, found by reading: saved, and the box is empty', await box(a).inputValue() === '' && (await disk()).filter((x) => x.state === 'new').length === 2 && await a.evaluate(() => localStorage.getItem('board.note.try') === null));
  });
  await tale('a lost reply, then one line more', async (own) => {
    const a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await several(a, '第一件\n第二件');
    await leave(a).click();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    a.how = 'ok';
    await box(a).fill('第一件\n第二件\n第三件');
    ok('a lost reply, then one line more: it says that nothing doubles', (await pile(a).innerText()).includes('不会再记一遍') && await leave(a).innerText() === '留下', await pile(a).innerText());
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    const live = (await disk()).filter((x) => x.state === 'new').map((x) => x.text);
    ok('a lost reply, then one line more: three notes, not five', live.join() === '第一件,第二件,第三件', live.join());
    ok('a lost reply, then one line more: two of them had come before', (await pile(a).innerText()).includes('其中 2 条先前就记上了'), await pile(a).innerText());
    await a.deaf(false);
  });
  const FOUR = ['1. 查域名', '2. 订会议室', '3. 回 Lee', '4. 买牛奶'];
  for (const [name, whole, then] of [['the third line goes', FOUR, FOUR.filter((_, i) => i !== 2)], ['the first line goes', FOUR, FOUR.slice(1)], ['the one that stood further out goes', ['  甲', '    细节', '乙'], ['  甲', '    细节']]]) await tale(`a lost reply, then ${name}`, async (own) => {
    const a = await own(PHONE), live = async () => (await disk()).filter((x) => x.state === 'new').map((x) => x.text);
    await a.deaf(true);
    a.how = 'lost';
    await several(a, whole.join('\n'));
    await leave(a).tap();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    const came = await live();
    a.how = 'ok';
    await box(a).fill(then.join('\n'));
    ok(`a lost reply, then ${name}: it says that nothing doubles`, (await pile(a).innerText()).includes('不会再记一遍'), await pile(a).innerText());
    counted.news = true; // the line that says 连不上了
    await look();
    await leave(a).tap();
    await pile(a).locator('.good').waitFor();
    ok(`a lost reply, then ${name}: no new note`, came.length > 1 && (await live()).join('|') === came.join('|'), (await live()).join('|'));
    ok(`a lost reply, then ${name}: and the line that went is named`, (await pile(a).innerText()).includes('先前发过、你后来去掉的也记上了'), await pile(a).innerText());
    await a.deaf(false);
  });
  await tale('a lost reply, then as one note', async (own) => {
    const a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await several(a, '甲事\n乙事');
    await leave(a).click();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    await a.getByRole('button', { name: '合成一条' }).click();
    ok('a lost reply, then as one note: it promises nothing that is not so', !(await pile(a).innerText()).includes('不会再记一遍') && (await pile(a).innerText()).includes('先前那几条可能已经记上了'), await pile(a).innerText());
    await a.deaf(false);
    await read(a);
    await pile(a).locator('.good').waitFor();
    ok('a lost reply, then as one note: found by reading, and still no promise', !(await pile(a).innerText()).includes('不会再记一遍') && (await pile(a).innerText()).includes('会另外记'), await pile(a).innerText());
    await a.getByRole('button', { name: '分成 2 条' }).click();
    ok('a lost reply, then as one note: apart again nothing doubles', (await pile(a).innerText()).includes('不会再记一遍'), await pile(a).innerText());
  });
  for (const [name, again] of [['it arrives while he writes on', false], ['it arrives while he writes on, and the page is loaded again', true]]) await tale(name, async (own) => {
    const a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await several(a, '甲\n乙');
    await leave(a).click();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    a.how = 'ok';
    await box(a).fill('甲\n乙\n丙');
    await a.deaf(false);
    await read(a);
    await pile(a).locator('.good').waitFor();
    ok(`${name}: his words stay, and he is told`, await box(a).inputValue() === '甲\n乙\n丙' && (await pile(a).innerText()).includes('先前记上的那几条不会再记一遍'), await pile(a).innerText());
    if (again) { await a.reload(); await a.waitForSelector('#note-new'); }
    await look();
    await leave(a).click();
    await a.waitForFunction(() => document.getElementById('note-new').value === '');
    const live = (await disk()).filter((x) => x.state === 'new').map((x) => x.text);
    ok(`${name}: only the new line is made`, live.join() === '甲,乙,丙', live.join());
  });
  await tale('it never left', async (own) => {
    const a = await own();
    a.how = 'abort';
    await several(a, '没有出门的\n两件事');
    await leave(a).click();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    await a.reload();
    await a.waitForSelector('#note-new');
    ok('it never left: after a reload the words and the doubt are still there', await box(a).inputValue() === '没有出门的\n两件事' && (await pile(a).innerText()).includes('上次没有等到回音') && await leave(a).innerText() === '再试一次', await pile(a).innerText());
    a.how = 'ok';
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    ok('it never left: the same request, one pile', a.sent[0].request_id === a.sent[1].request_id && (await disk()).filter((x) => x.state === 'new').length === 2);
    a.how = 'abort';
    await box(a).fill('又一件');
    await leave(a).click();
    await pile(a).locator('.bad:not(.hint)').waitFor();
    await box(a).fill('');
    ok('it never left, and he empties the box: both ways are open', await pile(a).getByRole('button', { name: '再试一次' }).isVisible() && await pile(a).getByRole('button', { name: '不留了' }).isVisible());
    await pile(a).getByRole('button', { name: '不留了' }).click();
    ok('it never left: he lets go of it', !(await pile(a).innerText()).includes('存上') && await a.evaluate(() => localStorage.getItem('board.note.try') === null));
  });
  await tale('two tabs', async (own) => {
    const a = await own(), b = await own({ context: a.context() });
    await several(a, '在第一页写的\n第二行');
    await b.waitForFunction(() => document.getElementById('note-new').value.includes('第二行'));
    ok('two tabs: the same words in both, and apart in both', await b.waitForFunction(() => document.getElementById('note-count').innerText === '会记成 2 条').then(() => true, () => false));
    await leave(a).click();
    await pile(a).locator('.good').waitFor();
    await b.waitForFunction(() => document.getElementById('note-new').value === '');
    ok('two tabs: sent once, gone in both', (await disk()).filter((x) => x.state === 'new').length === 2);
  });

  await tale('two tabs, and a save that fails', async (own) => {
    const [id] = await leaves('看看哪家能印贴纸'), a = await own(), b = await own({ context: a.context() });
    const opens = async (p) => { await look(); await button(p, id, '回一句').click(); await p.locator(`#note-say-${id}`).waitFor(); };
    for (const [what, box, send, bad] of [['a new note', '#note-new', leave(a), pile(a).locator('.bad:not(.hint)')],
      ['a reply', `#note-say-${id}`, row(a, id).getByRole('button', { name: '发出去' }), row(a, id).locator('.slot .bad')]]) {
      const area = a.locator(box), name = `two tabs, and a save that fails: ${what}`;
      if (what === 'a reply') { await opens(a); await opens(b); }
      await area.fill('先写的');
      await b.waitForFunction((q) => document.querySelector(q)?.value === '先写的', box);
      let cut;
      const held = new Promise((r) => { cut = r; });
      await a.route(/\/api\/note$/, async (r) => { await held; await r.abort(); });
      await send.click();
      await b.locator(box).fill('先写的，后来又加了一句');
      await sleep(200);
      cut();
      await bad.first().waitFor();
      ok(`${name}, the words he wrote on in the other tab stand here too`, await area.inputValue() === '先写的，后来又加了一句', await area.inputValue());
      await area.press('End');
      await a.keyboard.type('！');
      ok(`${name}, and his next key keeps them`, await b.waitForFunction((q) => document.querySelector(q)?.value === '先写的，后来又加了一句！', box, { timeout: 4000 }).then(() => true, () => false), await b.locator(box).inputValue());
      await a.unroute(/\/api\/note$/);
      await area.fill('');
    }
  });

  // ─── One note ───
  await tale('he answers', async (own) => {
    const [first, id] = await leaves('排在前面的', '看看哪家能印贴纸');
    await lane(id, 'asking', '一家 120 美元三天，一家 80 美元十天，急着要吗？');
    const a = await own(PHONE);
    ok('he answers: it says so, and is counted with the questions and nowhere else', await word(a, id) === '等你回一句' && /^\s*备忘\s*$/.test(await a.locator('#tabs a', { hasText: '备忘' }).innerText()) && /需要你\s*1\s*$/.test(await a.locator('#tabs a', { hasText: '需要你' }).innerText()) && (await a.title()) === '备忘', `${await word(a, id)} ${await a.title()}`);
    ok('he answers: the line on top tells of it on every tab', (await a.locator('#verdict').innerText()) === '1 件事等你。', await a.locator('#verdict').innerText());
    ok('he answers: his words and ours, with the time', /看看哪家能印贴纸[\s\S]*助手 · 问你 · 今天 \d\d:\d\d[\s\S]*急着要吗？/.test(await row(a, id).innerText()), await row(a, id).innerText());
    await look();
    await button(a, id, '回一句').tap();
    ok('he answers: the box opens with the cursor in it', await a.evaluate((i) => document.activeElement?.id === `note-say-${i}`, id));
    await a.keyboard.type('不急，要便宜的');
    a.how = 'lost';
    await a.deaf(true);
    await look();
    await row(a, id).getByRole('button', { name: '发出去' }).tap();
    await row(a, id).locator('.slot .bad').waitFor();
    ok('he answers, the reply is lost: said, and the words stay', (await row(a, id).innerText()).includes('不确定有没有存上') && await a.locator(`#note-say-${id}`).inputValue() === '不急，要便宜的');
    a.how = 'ok';
    await look();
    await row(a, id).locator('.slot').getByRole('button', { name: '再试一次' }).tap();
    await has(a, id, '✓ 已记下');
    const now = (await disk()).find((x) => x.id === id);
    ok('he answers: saved once, and it is ours again', now.thread.filter((e) => e.kind === 'reply').length === 1 && now.state === 'seen' && now.unread, JSON.stringify(now));
    await a.deaf(false);
    ok('he answers: his line stands in the thread, and is not called read', /你 · 今天 \d\d:\d\d\s+不急，要便宜的/.test(await row(a, id).innerText()) && (await row(a, id).innerText()).includes('你说的收到了，还没看') && await stood(a, id) === '排第 2 个', await row(a, id).innerText());
    ok('he answers: the box is shut and empty', await a.locator(`#note-say-${id}`).count() === 0 && await a.evaluate((i) => localStorage.getItem(`board.note.draft.${i}`) === null, id));
    ok('he answers: it stays before his eyes', await row(a, id).evaluate((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }), String(first));
  });
  await tale('a draft of a reply', async (own) => {
    const [id] = await leaves('一件小事'), a = await own();
    await button(a, id, '回一句').click();
    await a.keyboard.type('写了一半');
    await a.keyboard.press('Escape');
    ok('a draft of a reply: shut, and named', await a.locator(`#note-say-${id}`).count() === 0 && (await row(a, id).innerText()).includes('写了还没发'));
    await a.reload();
    await a.waitForSelector(`#notes [data-note="${id}"]`);
    await button(a, id, '回一句').click();
    ok('a draft of a reply: survives a reload', await a.locator(`#note-say-${id}`).inputValue() === '写了一半');
  });
  await tale('this one first', async (own) => {
    const [one, two, three] = await leaves('第一件', '第二件', '第三件'), a = await own(PHONE);
    ok('this one first: the first one has no such button', await button(a, one, '先做这条').count() === 0 && await button(a, three, '先做这条').count() === 1);
    await look();
    await button(a, three, '先做这条').tap();
    await has(a, three, '✓ 已记下');
    const line = (await disk()).filter((x) => x.place).map((x) => x.id);
    ok('this one first: on the disk and on the page', line.join() === [three, one, two].join() && (await row(a, three).innerText()).includes('现在它排第一个') && await stood(a, three) === '排第 1 个' && await stood(a, one) === '排第 2 个', line.join());
    ok('this one first: no row changes its place', await order(a) === [three, two, one].join(), await order(a));
    ok('this one first: he still sees it', await row(a, three).evaluate((n) => { const r = n.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }));
  });
  await tale('not to be done', async (own) => {
    const [one, two] = await leaves('不要了的', '留着的'), a = await own();
    await look();
    await button(a, one, '不用做了').click();
    await has(a, one, '✓ 已记下');
    ok('not to be done: saved, one line, and still in its place', (await disk()).find((x) => x.id === one).state === 'withdrawn' && /不做了/.test(await row(a, one).innerText()) && await word(a, one) === '已了结' && await order(a) === [two, one].join(), `${await row(a, one).innerText()} ${await word(a, one)}`);
    await a.screenshot({ path: path.join(shots, 'dropped.png') });
    await look();
    await button(a, one, '再说一句').click();
    ok('not to be done: the box says that a word opens it again', (await row(a, one).locator('label').innerText()).includes('重新打开'));
    await a.keyboard.type('还是做吧');
    await look();
    await row(a, one).getByRole('button', { name: '发出去' }).click();
    await has(a, one, '你说的收到了，还没看');
    ok('not to be done: a word opens it again', (await disk()).find((x) => x.id === one).state === 'seen' && (await disk()).find((x) => x.id === two).state === 'new');
  });
  await tale('a result', async (own) => {
    const [id, kept] = await leaves('查一下电话费', '记一下门禁');
    await lane(id, 'doing', '在对账单。');
    await lane(id, 'done', '多了两个加急包裹。', '--link', 'https://example.com/bill', '--label', '账单');
    await lane(kept, 'kept', '记在「办公室」那一页了。');
    const a = await own(PHONE);
    ok('a result: both wait for his eyes', await word(a, id) === '有结果了' && await row(a, id).getByRole('link', { name: '账单' }).getAttribute('href') === 'https://example.com/bill' && (await row(a, kept).innerText()).includes('助手 · 记下了'), await row(a, kept).innerText());
    ok('a result: nothing on the line on top asks him', (await a.locator('#verdict').innerText()) === '现在没有事等你。');
    await look();
    await button(a, id, '知道了').tap();
    await has(a, id, '✓ 已记下');
    ok('a result: he has seen it, and it says where it went', (await disk()).find((x) => x.id === id).state === 'closed' && (await row(a, id).innerText()).includes('收进「已了结」'));
    await sleep(8600);
    ok('a result: the line stays as long as he sees it', await a.locator(`#notes .cards [data-note="${id}"]`).count() === 1);
    await a.goto(`${url}#/doing`);
    await sleep(1600); // the page looks every half second, and not while it rolls
    await a.goto(`${url}#/notes`);
    await a.waitForFunction((i) => !document.querySelector(`#notes .cards [data-note="${i}"]`), id);
    await fold(a).locator('> summary').tap();
    await row(a, id).waitFor();
    ok('a result: then it stands folded among those that are over', /^已了结 \d+$/.test((await fold(a).locator('> summary').innerText()).replace(/\s+/g, ' ').trim()));
    await look();
    await button(a, id, '再说一句').tap();
    await a.keyboard.type('这个月也查一下');
    await look();
    await row(a, id).getByRole('button', { name: '发出去' }).tap();
    await a.waitForFunction((i) => document.querySelector(`#notes .cards [data-note="${i}"]`)?.innerText.includes('✓ 已记下'), id);
    ok('a result: a reply opens it again', (await disk()).find((x) => x.id === id).state === 'seen' && await row(a, id).count() === 1 && await stood(a, id) === '排第 1 个', await word(a, id));
  });
  await tale('he signs only for what he has read', async (own) => {
    const [id] = await leaves('查一件事');
    await lane(id, 'done', '第一个答案。');
    const a = await own();
    await a.deaf(true);
    await lane(id, 'done', '更正：第二个答案。');
    await look();
    await button(a, id, '知道了').click();
    await has(a, id, '更正');
    ok('he signs only for what he has read: refused, the new words, and why', (await disk()).find((x) => x.id === id).state === 'done' && (await row(a, id).innerText()).includes('没有记：这一条刚有了新的话'), await row(a, id).innerText());
    await a.deaf(false);
    await sleep(3100);
    await button(a, id, '知道了').click();
    await has(a, id, '✓ 已记下');
    ok('he signs only for what he has read: the next press counts', (await disk()).find((x) => x.id === id).state === 'closed');
    const [other] = await leaves('又一件');
    await lane(other, 'done', '好了。');
    await read(a);
    await has(a, other, '好了。');
    await lane(other, 'done', '不对，是另一个结果。');
    await read(a);
    await has(a, other, '另一个结果');
    await button(a, other, '知道了').click();
    ok('he signs only for what he has read: words that came this moment take no press', (await note(a)).includes('没有记') && (await disk()).find((x) => x.id === other).state === 'done', await note(a));
    await sleep(450); // after that note a button that has moved takes the next press, but the words are still new
    await button(a, other, '知道了').click();
    ok('he signs only for what he has read: nor a second one while they are new', (await note(a)).includes('这一条刚有了新的话') && (await disk()).find((x) => x.id === other).state === 'done', await note(a));
  });
  await tale('a press that is lost', async (own) => {
    const [one, two] = await leaves('一', '二'), a = await own();
    await a.deaf(true);
    a.how = 'abort';
    await look();
    await button(a, two, '不用做了').click();
    await row(a, two).locator('.retry').waitFor();
    ok('a press that is lost: named, unsure, and it is still there', /你点过「不用做了」，不确定有没有存上/.test(await row(a, two).innerText()) && (await disk()).find((x) => x.id === two).state === 'new', await row(a, two).innerText());
    await a.screenshot({ path: path.join(shots, 'press-lost.png') });
    a.how = 'ok';
    counted.news = true; // the line that says 连不上了 has come and moved the page
    await look();
    await row(a, two).locator('.retry').click();
    await has(a, two, '✓ 已记下');
    ok('a press that is lost: again is the same press', JSON.stringify(a.sent[0]) === JSON.stringify(a.sent[1]) && (await disk()).find((x) => x.id === two).state === 'withdrawn');
    await a.deaf(false);
    a.how = 'lost';
    await read(a);
    await look();
    await button(a, one, '不用做了').click();
    await has(a, one, '✓ 已记下');
    ok('a press whose reply is lost: a reading finds it', (await disk()).find((x) => x.id === one).state === 'withdrawn');
  });
  await tale('a lost press that can not count any more', async (own) => {
    const [id] = await leaves('一件事'), a = await own();
    a.how = 'abort';
    await look();
    await button(a, id, '不用做了').click();
    await row(a, id).locator('.retry').waitFor();
    await lane(id, 'done', '已经做好了。');
    await read(a);
    await has(a, id, '没有记上');
    ok('a lost press that can not count any more: said, and no way to send it again', (await row(a, id).innerText()).includes('你点的「不用做了」没有记上：这一条已经有结果了') && await row(a, id).locator('.retry').count() === 0, await row(a, id).innerText());
  });
  await tale('dropped after it was split', async (own) => {
    const whole = '把旧网站删掉，把域名退掉，把合同也停了', [id, lost] = await leaves(whole, '甲事，乙事'), a = await own();
    await a.deaf(true);
    splits(id, '把旧网站删掉', '把域名退掉');
    await look();
    await button(a, id, '不用做了').click();
    await has(a, id, '分成了');
    ok('dropped after it was split: refused, and he sees why', (await disk()).find((x) => x.id === id).state === 'seen' && (await row(a, id).innerText()).includes('没有记：这一条刚分成了几条。看一眼再点。') && !(await row(a, id).innerText()).includes('不做了。'), await row(a, id).innerText());
    a.how = 'abort';
    counted.news = true; // the line that says 连不上了
    await look();
    await button(a, lost, '不用做了').click();
    await row(a, lost).locator('.retry').waitFor();
    splits(lost, '乙事');
    await a.deaf(false);
    await read(a);
    await has(a, lost, '没有记上');
    ok('dropped after it was split: the same for a press that was lost', (await row(a, lost).innerText()).includes('你点的「不用做了」没有记上：这一条刚分成了几条') && await row(a, lost).locator('.retry').count() === 0, await row(a, lost).innerText());
  });
  /** The row stands in the list where he pressed, and he can see the sentence. */
  const told = async (a, id, text) => ({ at: await word(a, id), listed: await a.locator(`#notes .cards [data-note="${id}"]`).count(), says: await row(a, id).locator('.status').innerText().catch(() => ''),
    seen: await row(a, id).locator('.status .bad').evaluate((n) => { const r = n.getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.bottom <= innerHeight; }).catch(() => false), text });
  const all = ({ at, listed, says, seen, text }) => at === '已了结' && listed === 1 && seen && says.includes(text);
  const WHOLE = '删掉旧网站，退掉域名', PARTS = ['删掉旧网站', '退掉域名'];
  for (const [what, tail] of [['不用做了', '不要的话，点它们的「不用做了」。'], ['先做这条', '要先做的话，点它们的「先做这条」。']]) await tale(`split up whole, then ${what}`, async (own) => {
    const [, id] = await leaves('排在前面的', WHOLE), a = await own(PHONE);
    await a.deaf(true);
    splits(id, ...PARTS);
    const parts = (await disk()).find((x) => x.id === id).into;
    a.how = 400;
    await look();
    await button(a, id, what).tap();
    await a.deaf(false);
    await a.waitForFunction((i) => !document.querySelector(`#notes [data-note="${i}"] .busy`), id);
    await sleep(300);
    const text = `没有记：这一条刚分成了 #${parts[0]} #${parts[1]}。${tail}`;
    let now = await told(a, id, text);
    ok(`split up whole, then ${what}: the row stays under his finger and says it`, all(now), JSON.stringify(now));
    await a.screenshot({ path: path.join(shots, `split-whole-${what === '不用做了' ? 'drop' : 'first'}.png`) });
    await read(a);
    await a.waitForSelector(`#notes .cards [data-note="${parts[1]}"]`);
    now = await told(a, id, text);
    ok(`split up whole, then ${what}: also after the next reading, with the new ones beside it`, all(now) && (await row(a, id).innerText()).includes('分成了别的几条'), JSON.stringify(now));
    ok(`split up whole, then ${what}: nothing was written`, (await disk()).filter((x) => parts.includes(x.id)).every((x) => x.state === 'seen') && !(await disk()).find((x) => x.id === id).thread.some((e) => e.by === 'you'));
    await look();
    await row(a, id).locator('.meta').getByRole('link', { name: `#${parts[0]}` }).tap();
    await a.waitForFunction((i) => document.activeElement?.closest('[data-note]')?.dataset.note === String(i), parts[0]);
    ok(`split up whole, then ${what}: the way to a new one`, await button(a, parts[0], what).count() === 1);
  });
  for (const again of [false, true]) await tale(`split up whole after a lost press${again ? ', and the page is loaded again' : ''}`, async (own) => {
    const name = `split up whole after a lost press${again ? ', and the page is loaded again' : ''}`;
    const [, id] = await leaves('排在前面的', WHOLE), a = await own(PHONE);
    a.how = 'abort';
    await a.deaf(true);
    await look();
    await button(a, id, '不用做了').tap();
    await row(a, id).locator('.retry').waitFor();
    splits(id, ...PARTS);
    const parts = (await disk()).find((x) => x.id === id).into;
    await a.deaf(false);
    if (again) { await a.reload(); await a.waitForSelector(`#notes [data-note="${parts[1]}"]`); } else { await read(a); await a.waitForSelector(`#notes .cards [data-note="${parts[1]}"]`); }
    await sleep(200);
    const now = await told(a, id, `你点的「不用做了」没有记上：这一条刚分成了 #${parts[0]} #${parts[1]}。不要的话，点它们的「不用做了」。`);
    ok(`${name}: the row still stands in the line, and says it`, all({ ...now, seen: now.seen || again }) && await row(a, id).locator('.retry').count() === 0, JSON.stringify(now));
    await a.screenshot({ path: path.join(shots, `split-whole-lost${again ? '-again' : ''}.png`) });
  });
  for (const again of [false, true]) await tale(`a lost press, and he is on another part${again ? ', where he loads the page again' : ''}`, async (own) => {
    const name = `a lost press, and he is on another part${again ? ', where he loads the page again' : ''}`;
    const [, id] = await leaves('排在前面的', WHOLE), a = await own(PHONE);
    a.how = 'abort';
    await a.deaf(true);
    await look();
    await button(a, id, '不用做了').tap();
    await row(a, id).locator('.retry').waitFor();
    await a.goto(`${url}#/`);
    splits(id, ...PARTS);
    const parts = (await disk()).find((x) => x.id === id).into;
    await a.deaf(false);
    const heard = () => a.waitForFunction((i) => document.querySelector(`#notes .cards [data-note="${i}"]`), parts[1], { polling: 100 }).catch(() => { throw new Error('the reading never came'); });
    if (again) { await a.reload(); await heard(); await sleep(8600); await a.reload(); await heard(); } else { await read(a); await heard(); await sleep(9200); }
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await sleep(300);
    const now = await told(a, id, `你点的「不用做了」没有记上：这一条刚分成了 #${parts[0]} #${parts[1]}。不要的话，点它们的「不用做了」。`);
    ok(`${name}: the row still stands there, and says it`, all({ ...now, seen: true }), JSON.stringify(now));
  });
  await tale('a lost press, and the note ends before he has read of it', async (own) => {
    const [, id] = await leaves('排在前面的', WHOLE), a = await own(PHONE);
    a.how = 'abort';
    await a.deaf(true);
    await look();
    await button(a, id, '不用做了').tap();
    await row(a, id).locator('.retry').waitFor();
    await a.goto(`${url}#/`);
    await a.deaf(false);
    for (const part of PARTS) {
      splits(id, part);
      const now = (await disk()).find((x) => x.id === id).into.at(-1);
      await read(a);
      await a.waitForFunction((i) => document.querySelector(`#notes .cards [data-note="${i}"]`), now);
    }
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await sleep(300);
    const now = await told(a, id, '你点的「不用做了」没有记上：这一条刚分成了几条');
    ok('a lost press, and the note ends before he has read of it: the row still stands there, and says it', all({ ...now, seen: true }), JSON.stringify(now));
  });
  await tale('a press that did not count, and the rest goes too', async (own) => {
    const [, id] = await leaves('排在前面的', WHOLE), a = await own(DESK);
    await a.deaf(true);
    splits(id, PARTS[0]);
    await look();
    await button(a, id, '不用做了').click();
    await has(a, id, '没有记：这一条刚分成了几条');
    await sleep(1200); // he has had the sentence in sight
    splits(id, PARTS[1]);
    const last = (await disk()).find((x) => x.id === id).into.at(-1);
    await a.deaf(false);
    await read(a);
    await a.waitForSelector(`#notes .cards [data-note="${last}"]`);
    await sleep(300);
    const now = await told(a, id, '没有记：这一条刚分成了几条');
    ok('a press that did not count, and the rest goes too: the row and its sentence stay before his eyes', all(now), JSON.stringify(now));
  });
  await tale('a lost press he has read of', async (own) => {
    const [, id] = await leaves('排在前面的', WHOLE), a = await own(DESK);
    a.how = 'abort';
    await a.deaf(true);
    await look();
    await button(a, id, '不用做了').click();
    await row(a, id).locator('.retry').waitFor();
    splits(id, ...PARTS);
    await a.deaf(false);
    await read(a);
    await has(a, id, '没有记上');
    await sleep(9200);
    ok('a lost press he has read of: it stays while he sees it', await a.locator(`#notes .cards [data-note="${id}"] .status .bad`).count() === 1);
    ok('a lost press he has read of: the try is not kept any more', await a.evaluate((i) => localStorage.getItem(`board.note.press.${i}`) === null, id));
    await a.goto(`${url}#/doing`);
    await sleep(1600);
    await a.goto(`${url}#/notes`);
    ok('a lost press he has read of: then it goes', await a.locator(`#notes .cards [data-note="${id}"]`).count() === 0);
  });
  await tale('split up whole, then 知道了', async (own) => {
    const [id] = await leaves(WHOLE);
    await lane(id, 'done', '都做好了。');
    const a = await own(PHONE);
    await a.deaf(true);
    splits(id, ...PARTS);
    const parts = (await disk()).find((x) => x.id === id).into;
    await look();
    await button(a, id, '知道了').tap();
    await has(a, id, '没有记');
    const now = await told(a, id, `没有记：这一条刚分成了 #${parts[0]} #${parts[1]}。`);
    ok('split up whole, then 知道了: it names the new ones, where he pressed', now.at === '已了结' && now.says.includes(now.text), JSON.stringify(now));
    await a.deaf(false);
  });
  await tale('a lost press that had counted', async (own) => {
    const [, id] = await leaves('一', '二'), a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await look();
    await button(a, id, '先做这条').click();
    await row(a, id).locator('.retry').waitFor();
    await lane(id, 'doing', '在做了。');
    a.how = 'ok';
    counted.news = true;
    await look();
    await row(a, id).locator('.retry').click();
    await has(a, id, '✓ 已记下');
    const said = await row(a, id).innerText();
    ok('a lost press that had counted: begun meanwhile, and not called lost', !said.includes('没有记') && said.includes('你点了「先做这条」') && !said.includes('排第一个'), said);
    await a.deaf(false);
    await read(a);
    await sleep(300);
    ok('a lost press that had counted: nor after the next reading', !(await row(a, id).innerText()).includes('没有记'), await row(a, id).innerText());
  });
  await tale('done elsewhere', async (own) => {
    const [id] = await leaves('在手机上已经划掉的'), a = await own();
    await a.deaf(true);
    await does(id, 'drop');
    await look();
    await button(a, id, '不用做了').click();
    await has(a, id, '不用做了 ·');
    ok('done elsewhere: shown as it is, and no fault', await row(a, id).locator('.bad').count() === 0, await row(a, id).innerText());
    await a.deaf(false);
  });
  await tale('he writes while everything moves', async (own) => {
    const ids = await leaves('一', '二', '三', '四'), a = await own();
    await button(a, ids[3], '回一句').click();
    await a.keyboard.type('我正在');
    await a.evaluate((i) => { window.box = document.getElementById(`note-say-${i}`); window.top0 = window.box.getBoundingClientRect().top; }, ids[3]);
    await lane(ids[0], 'asking', '有个问题要问你。');
    await lane(ids[1], 'done', '好了。');
    await read(a);
    await has(a, ids[1], '好了。');
    await a.keyboard.type('写字');
    const at = await a.evaluate(() => ({ same: document.activeElement === window.box, value: window.box.value, moved: Math.abs(window.box.getBoundingClientRect().top - window.top0), y: scrollY }));
    ok('he writes while everything moves: the box, the words and the place stay', at.same && at.value === '我正在写字' && at.moved < 2, JSON.stringify(at));
    await does(ids[3], 'drop');
    await read(a);
    await has(a, ids[3], '不用做了 ·');
    ok('he writes under a note that is dropped elsewhere: the box stays', await a.evaluate(() => document.activeElement === window.box && window.box.value === '我正在写字'));
  });
  await tale('he writes at the very top', async (own) => {
    const card = ask(), [id] = await leaves('一件事');
    await lane(id, 'asking', '要哪一种？');
    const a = await own({ ...PHONE, height: 664 });
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '2 件事等你。');
    await box(a).tap();
    await a.keyboard.type('我正在写');
    await a.evaluate(() => scrollTo(0, 0));
    const was = await box(a).evaluate((n) => n.getBoundingClientRect().top);
    await lane(id, 'doing', '自己找到了。');
    withdraw(card.id);
    await read(a);
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '现在没有事等你。');
    const now = await box(a).evaluate((n) => n.getBoundingClientRect().top);
    ok('he writes at the very top: his box stays when the line above gets shorter', Math.abs(now - was) < 1 && await a.evaluate(() => scrollY === 0), `${was} ${now}`);
  });
  await tale('the box he opened', async (own) => {
    const ids = await leaves(...Array.from({ length: 6 }, (_, i) => `第 ${i + 1} 件`)), a = await own({ ...PHONE, height: 664 });
    for (const [i, up] of [[2, 70], [3, 110], [4, 160]]) {
      const say = button(a, ids[i], '回一句');
      await say.evaluate((n, d) => scrollBy(0, n.getBoundingClientRect().bottom - (innerHeight - d)), up);
      await look();
      await say.tap();
      await sleep(100);
      const at = await a.evaluate((id) => ({ low: document.querySelector(`#notes [data-note="${id}"] .send .btn`).getBoundingClientRect().bottom, bar: document.getElementById('tabs').getBoundingClientRect().top, in: document.activeElement?.id === `note-say-${id}` }), ids[i]);
      ok(`the box he opened: 发出去 stands above the bar, ${up} px`, at.in && at.low <= at.bar, JSON.stringify(at));
      await a.keyboard.press('Escape');
    }
  });
  await tale('a button that has just moved', async (own) => {
    const [one, two] = await leaves('一', '二'), a = await own();
    await a.evaluate(() => scrollTo(0, 0));
    await sleep(1000);
    await lane(two, 'asking', '问一句。');
    await read(a);
    await has(a, two, '问一句。');
    await button(a, one, '不用做了').click();
    ok('a button that has just moved takes no press, and says so', (await note(a)).includes('页面刚动过') && (await disk()).find((x) => x.id === one).state === 'new', await note(a));
  });

  // ─── A question on 需要你 that a note led to ───
  await tale('a choice', async (own) => {
    const [id] = await leaves('老客户的价格要不要变'), card = ask();
    await lane(id, 'asking', '会动到 14 个老客户的账单，请你选一下。', '--card', card.id);
    const a = await own(PHONE);
    ok('a choice: the frame is on the way to the question', (await framed(a, id)).join() === '去选一下' && await button(a, id, '回一句').isVisible(), (await framed(a, id)).join());
    ok('a choice: the note says so and names the question', (await row(a, id).innerText()).includes('要你选一下') && (await row(a, id).innerText()).includes(card.title));
    ok('a choice: counted once on top, as the question it is', (await a.locator('#verdict').innerText()).trim() === '1 件事等你。', await a.locator('#verdict').innerText());
    const [other] = await leaves('另一件');
    await lane(other, 'asking', '要哪一种？');
    await read(a);
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '2 件事等你。');
    ok('a choice: each says what it waits for', await word(a, other) === '等你回一句' && await word(a, id) === '要你选一下', `${await word(a, other)} ${await word(a, id)}`);
    ok('a choice: a plain question keeps the frame on 回一句', (await framed(a, other)).join() === '回一句');
    await a.screenshot({ path: path.join(shots, 'both-kinds.png') });
    await does(other, 'drop');
    await read(a);
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '1 件事等你。');
    await row(a, id).locator('.links').getByRole('link', { name: card.title }).tap();
    const there = a.locator(`#cards [data-card="${card.id}"]`);
    ok('a choice: the link leads to the question', await there.evaluate((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.top < 200 && location.hash === '#/'; }), await there.evaluate((n) => `${n.getBoundingClientRect().top} ${location.hash}`));
    await there.getByRole('link', { name: `来自备忘 #${id}` }).tap();
    await a.waitForFunction((i) => { const r = document.querySelector(`#notes [data-note="${i}"]`).getBoundingClientRect(); return r.height && r.top >= 0 && r.top < innerHeight - 100; }, id);
    ok('a choice: and back', await a.evaluate((i) => location.hash === `#/notes/${i}`, id));
    await a.goBack();
    await there.waitFor();
    await look();
    await there.locator('[data-choice="yes"]').tap();
    await a.locator('#cards .saved').waitFor();
    await read(a);
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await has(a, id, '你选了「同意」，还没看'); // the choice stands there at once, the rest with the next reading
    ok('a choice: what he chose is said, and that nobody has read it yet', (await row(a, id).innerText()).includes('你选了「同意」，还没看') && await stood(a, id) === '排第 1 个', await row(a, id).innerText());
    ok('a choice: once chosen it is no step any more', !(await framed(a, id)).length, (await framed(a, id)).join());
  });
  await tale('a choice by the button', async (own) => {
    const [id] = await leaves('要不要换一家'), card = ask();
    await lane(id, 'asking', '请你选一下。', '--card', card.id);
    const a = await own(PHONE);
    await look();
    await row(a, id).locator('.acts [data-act="card"]').tap();
    ok('a choice by the button: it leads to the question', await a.locator(`#cards [data-card="${card.id}"]`).evaluate((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.top < 200 && location.hash === '#/'; }));
  });
  await tale('a choice he changes', async (own) => {
    const [id] = await leaves('要不要买打印机'), card = ask();
    await lane(id, 'doing', '在比价。');
    await lane(id, 'asking', '买这台吗？', '--card', card.id);
    await chooses(card.id, 'yes');
    await lane(id, 'doing', '好，在买。');
    await chooses(card.id, 'no');
    const a = await own(PHONE), said = await row(a, id).innerText();
    ok('a choice he changes: each stands at its own time, around ours', /你选了「同意」 · 今天[\s\S]*好，在买。[\s\S]*改选了「不同意」 · 今天/.test(said), said);
    ok('a choice he changes: nobody has read the new one, and it says so', said.includes('你选了「不同意」，还没看'), said);
    await a.screenshot({ path: path.join(shots, 'changed-choice.png') });
    await lane(id, 'doing', '好，停下来了。');
    await read(a);
    await has(a, id, '停下来了');
    ok('a choice he changes: until we have written again', !(await row(a, id).innerText()).includes('还没看'));
  });
  await tale('a choice that a lane takes up on the question', async (own) => {
    const [front, id] = await leaves('排在前面的', '要不要买打印机'), card = ask(), stands = (a) => row(a, id).locator('.stand').innerText();
    await lane(id, 'asking', '买这台吗？', '--card', card.id);
    const answer = await chooses(card.id, 'yes'), a = await own(PHONE);
    ok('a choice that a lane takes up: first nobody has read it', await stands(a) === '你选了「同意」，还没看' && await stood(a, id) === '排第 2 个' && await button(a, id, '先做这条').count() === 1, await stands(a));
    board('take', card.id, '--answer', answer, '--lane', 'demo');
    await read(a);
    await has(a, id, '有人在做了');
    ok('a choice that a lane takes up: taken on the question, and the note says so', await stands(a) === '你选了「同意」，有人在做了', await stands(a));
    ok('a choice that a lane takes up: it stands in no line any more', await button(a, id, '先做这条').count() === 0 && await stood(a, front) === '排第 1 个', await row(a, id).innerText());
    await a.deaf(true);
    const [late] = await leaves('后来的');
    await a.deaf(false);
    await read(a);
    await has(a, late, '排第 2 个');
    await a.deaf(true);
    await a.evaluate((i) => document.querySelector(`#notes [data-note="${i}"]`).scrollIntoView({ block: 'center' }), late);
    await look();
    await button(a, late, '先做这条').tap();
    await has(a, late, '现在它排第一个');
    ok('a choice that a lane takes up: nor after a press on another one', await stands(a) === '你选了「同意」，有人在做了' && (await row(a, late).innerText()).includes('排第 1 个') && (await row(a, front).innerText()).includes('排第 2 个'), await a.locator('#notes .cards.notes').innerText());
    await a.deaf(false);
    await elsewhere({ do: 'reply', note: id, text: '要黑的' });
    await read(a);
    await has(a, id, '你说的收到了，还没看');
    board('done', card.id, '--answer', answer, '--lane', 'demo', '买好了。');
    await read(a);
    await a.locator('#tabs a', { hasText: '需要你' }).tap();
    await a.waitForFunction((i) => document.querySelector(`#decided [data-card="${i}"]`)?.innerText.includes('买好了。'), card.id);
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    ok('a choice that a lane takes up: words of his that nobody has read are still named', (await stands(a)).endsWith('你说的收到了，还没看'), await stands(a));
    const [other] = await leaves('要不要换灯'), more = ask();
    await lane(other, 'asking', '换吗？', '--card', more.id);
    board('done', more.id, '--answer', await chooses(more.id, 'yes'), '--lane', 'demo', '换好了。');
    await read(a);
    await has(a, other, '做完了');
    const said = await row(a, other).locator('.stand').innerText();
    ok('a choice that a lane takes up: done there, and not called unread', said.replace(/\s*→\s*$/, '') === '你选了「同意」，做完了', said);
    ok('a choice that a lane takes up: a finger gets 44 px on the link', await a.evaluate(`(${reach})(document.querySelector('#notes [data-note="${other}"] .stand a'))`) >= 43.5);
    await a.evaluate((i) => document.querySelector(`#notes [data-note="${i}"]`).scrollIntoView({ block: 'center' }), other);
    await a.screenshot({ path: path.join(shots, 'choice-done.png') });
    await look();
    await row(a, other).locator('.stand a').tap();
    ok('a choice that a lane takes up: the link leads to what came of it', await a.locator(`#decided [data-card="${more.id}"]`).evaluate((n) => { const r = n.getBoundingClientRect(); return location.hash === '#/' && r.height > 0 && r.top >= 0 && r.top < innerHeight - 40 && n.innerText.includes('换好了。'); }));
  });
  await tale('a link to an older question', async (own) => {
    const [id] = await leaves('要不要换锁'), card = ask();
    await lane(id, 'asking', '换吗？', '--card', card.id);
    board('done', card.id, '--answer', await chooses(card.id, 'yes'), '--lane', 'demo', '换好了。');
    for (let i = 0; i < 9; i += 1) await chooses(ask().id, 'yes');
    const a = await own(PHONE), old = a.locator(`#decided [data-card="${card.id}"]`);
    ok('a link to an older question: it is not among those shown at first', await a.locator('#decided [data-card]').count() > 0 && await old.count() === 0);
    await look();
    await row(a, id).locator('.stand a').tap();
    ok('a link to an older question: it leads there all the same', await old.count() === 1 && await old.evaluate((n) => { const r = n.getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.top < innerHeight - 40; }));
  });
  await tale('a link to a question that a search hides', async (own) => {
    const [id] = await leaves('要不要换门'), card = ask();
    await lane(id, 'asking', '换吗？', '--card', card.id);
    board('done', card.id, '--answer', await chooses(card.id, 'yes'), '--lane', 'demo', '换好了。');
    for (let i = 0; i < 9; i += 1) await chooses(ask().id, 'yes');
    const a = await own({ ...PHONE, hash: '#/' }), old = a.locator(`#decided [data-card="${card.id}"]`);
    await a.locator('#decided-more').click();
    await a.locator('#find').fill('没有这样的词');
    await a.waitForFunction(() => !document.querySelector('#decided [data-card]'));
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await row(a, id).locator('.stand a').waitFor();
    await look();
    await row(a, id).locator('.stand a').tap();
    ok('a link to a question that a search hides: it leads there, and the search is empty', await old.count() === 1 && await a.locator('#find').inputValue() === '' && await old.evaluate((n) => { const r = n.getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.top < innerHeight - 40; }));
  });
  await tale('a choice, and then words', async (own) => {
    const [id] = await leaves('要不要换窗帘'), card = ask();
    await lane(id, 'asking', '换吗？', '--card', card.id);
    await chooses(card.id, 'yes');
    await sleep(20);
    await elsewhere({ do: 'reply', note: id, text: '要白的' });
    const a = await own(PHONE), said = await row(a, id).locator('.stand').innerText();
    ok('a choice, and then words: the later one is named', said.endsWith('你说的收到了，还没看') && !said.includes('你选了'), said);
  });
  await tale('a question left open', async (own) => {
    const [one, two] = await leaves('续订那个服务', '换个颜色'), first = ask(), second = ask();
    await lane(one, 'asking', '续吗？', '--card', first.id);
    await lane(two, 'asking', '哪个颜色？', '--card', second.id);
    const a = await own({ ...PHONE, hash: '#/' }), says = (id, text) => a.waitForFunction(([i, t]) => document.querySelector(`#cards [data-card="${i}"]`)?.innerText.includes(t), [id, text]).then(() => true, () => false);
    ok('a question left open: the question names the note', await says(first.id, `来自备忘 #${one}`));
    await does(one, 'drop');
    await elsewhere({ do: 'reply', note: two, text: '绿的' });
    await read(a);
    ok('a question left open: it says that he has dropped the note', await says(first.id, `备忘 #${one} 你已经点了「不用做了」`), await a.locator(`#cards [data-card="${first.id}"]`).innerText());
    ok('a question left open: or that he has answered there', await says(second.id, `备忘 #${two} 里你已经回过话`), await a.locator(`#cards [data-card="${second.id}"]`).innerText());
  });
  await tale('a finished one is whole', async (own) => {
    const text = '把去年冬天那几次活动的照片找出来，挑二十张放进相册里，再发一份给上次来帮忙的几个人，顺便问问他们今年还来不来，最晚周五', [id] = await leaves(text);
    await does(id, 'drop');
    for (const width of [390, 320]) {
      const a = await own({ ...PHONE, width, hash: `#/notes/${id}` });
      await row(a, id).waitFor();
      const m = await row(a, id).locator('.what').evaluate((n) => ({ all: n.scrollHeight, shown: n.clientHeight }));
      ok(`a finished one is whole: all of its ${[...text].length} characters at ${width}`, m.all <= m.shown, JSON.stringify(m));
      await a.screenshot({ path: path.join(shots, `finished-${width}.png`) });
    }
  });
  await tale('a link of several lines', async (own) => {
    const card = ask({ title: '示例：老客户的价格要不要跟着新的走，还是先留到明年春天合同到期的时候再一起谈？' }), [id] = await leaves('价格');
    await lane(id, 'asking', '请你选一下。', '--card', card.id, '--link', 'https://example.com/a', '--label', '去年和今年每一个老客户的价格对照表，按合同到期的先后排好，最后一列是差多少钱');
    const a = await own(PHONE);
    const m = await row(a, id).locator('.ours').evaluate((n) => { const low = n.getBoundingClientRect().bottom, range = document.createRange(), last = [...n.querySelectorAll('.links a')].at(-1); range.selectNodeContents(last); return { room: low - range.getBoundingClientRect().bottom, lines: Math.round(range.getBoundingClientRect().height / 21), high: [...n.querySelectorAll('.links a')].map((l) => l.getBoundingClientRect().height) }; });
    ok('a link of several lines: 12 px under the last one', m.lines > 1 && m.room >= 11 && m.high.every((x) => x >= 44), JSON.stringify(m));
    await a.screenshot({ path: path.join(shots, 'long-link.png') });
  });

  // ─── Finding, and the way there ───
  await tale('search', async (own) => {
    const [live, old] = await leaves('活着的一条：长颈鹿', '了结的一条：河马');
    await lane(old, 'done', '河马住在动物园。');
    await does(old, 'ok');
    const a = await own();
    await fold(a).locator('> summary').click();
    const find = a.locator('#note-find');
    for (const [word, id] of [['河马住在', old], ['长颈鹿', live], [`#${old}`, old]]) {
      await find.fill(word);
      const hits = await fold(a).locator('.rows > li').allInnerTexts();
      ok(`search: ${word} finds the one`, hits.length === 1 && hits[0].includes(`#${id}`), JSON.stringify(hits));
    }
    await find.fill('长颈鹿');
    ok('search: one that is not over says where it stands', (await fold(a).locator('.rows > li').innerText()).includes('排第 1 个'));
    await fold(a).locator('.rows a').click();
    await sleep(200);
    ok('search: and leads there', await a.evaluate((i) => location.hash === `#/notes/${i}` && document.activeElement.closest('[data-note]')?.dataset.note === String(i), live));
    await find.fill('没有这样的词');
    ok('search: nothing found is said', (await fold(a).innerText()).includes('没有找到「没有这样的词」。'));
    const b = await own({ hash: `#/notes/${old}` });
    await b.waitForFunction((i) => { const r = document.querySelector(`#notes [data-note="${i}"]`)?.getBoundingClientRect(); return r?.height && r.top >= 0 && r.bottom <= innerHeight; }, old);
    ok('the address of a note that is over opens it', (await row(b, old).innerText()).includes('河马住在动物园'));
  });
  await tale('a long line', async (own) => {
    const ids = await leaves(...Array.from({ length: 14 }, (_, i) => `第 ${i + 1} 件`)), a = await own(PHONE);
    ok('a long line: the newest twelve, and the rest counted', await order(a) === ids.slice(2).reverse().join() && await a.getByRole('button', { name: '再看更早的 2 条' }).isVisible() && await stood(a, ids[7]) === '排第 8 个');
    await a.getByRole('button', { name: '再看更早的 2 条' }).tap();
    ok('a long line: all of them', await a.locator('#notes .cards [data-note]').count() === 14 && await a.getByRole('button', { name: '收起' }).isVisible());
    const b = await own({ ...PHONE, hash: `#/notes/${ids[0]}` });
    await b.waitForFunction((i) => { const r = document.querySelector(`#notes [data-note="${i}"]`)?.getBoundingClientRect(); return r?.height && r.top >= 0 && r.top < innerHeight - 100; }, ids[0]);
    ok('a long line: the address of one far down leads there', await b.locator('#notes .cards [data-note]').count() === 13);
  });
  // What he reads must not jump about while others write.
  await tale('he reads while we write on every note', async (own) => {
    const ids = await leaves('第一件', '第二件', '第三件', '第四件', '第五件');
    for (const id of ids) await lane(id, 'seen', '看过了，等一下。');
    const a = await own(), was = await order(a);
    ok('he reads while we write on every note: the newest first', was === [...ids].reverse().join(), was);
    // What stands above a row may grow by the words that are new there, never by a row that came or went.
    const kept = async (what) => ok(`he reads while we write on every note: no row changes its place, ${what}`, await order(a) === was, await order(a));
    const at = async (id) => row(a, id).evaluate((n) => n.getBoundingClientRect().top);
    await row(a, ids[2]).scrollIntoViewIfNeeded();
    const sees = await a.evaluate(() => [...document.querySelectorAll('#notes .cards.notes > [data-note]')].find((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }).dataset.note), y = await at(sees);
    for (const [id, to, text] of [[ids[4], 'doing', '在做了。'], [ids[1], 'asking', '要哪一种？'], [ids[3], 'done', '做好了。'], [ids[0], 'kept', '记下了。'], [ids[2], 'asking', '几点？']]) {
      await lane(id, to, text);
      await read(a);
      await has(a, id, text);
      await kept(`we wrote ${to}`);
    }
    ok('he reads while we write on every note: the first whole row he sees stays at its height', Math.abs(await at(sees) - y) <= 1, `${y} ${await at(sees)}`);
    ok('he reads while we write on every note: the line above counts them', /^等你回一句 2 有结果了 2\s*看下一条/.test((await a.locator('#notes .waits').innerText()).replace(/\s+/g, ' ')), await a.locator('#notes .waits').innerText());
    for (const [id, text] of [[ids[1], '大的'], [ids[2], '九点']]) {
      await look();
      await button(a, id, '回一句').click();
      await a.keyboard.type(text);
      await look();
      const before = await at(id);
      await a.keyboard.press('Control+Enter');
      await has(a, id, '✓ 已记下');
      await kept(`he answered ${text}`);
      ok(`he reads while we write on every note: the one he answered stays before him, ${text}`, Math.abs(await at(id) - before) <= 1, `${before} ${await at(id)}`);
    }
    const all = a.locator('#notes .waits a');
    await look();
    await all.click();
    const first = await a.evaluate(() => location.hash);
    await all.click();
    ok('he reads while we write on every note: the one link leads to each that waits in turn', new Set([first, await a.evaluate(() => location.hash)]).size === 2 && await order(a) === was, first);
  });
  for (const typing of [false, true]) await tale(`we write above the window, ${typing ? 'he types in the box beside the list' : 'he only reads'}`, async (own) => {
    const what = `we write above the window, ${typing ? 'he types in the box beside the list' : 'he only reads'}`;
    const ids = await leaves(...Array.from({ length: 9 }, (_, i) => `第 ${i + 1} 件\n还有一行`)), a = await own();
    if (typing) { await box(a).click(); await a.keyboard.type('我正在写'); }
    await a.evaluate((i) => scrollBy(0, document.querySelector(`#notes [data-note="${i}"]`).getBoundingClientRect().top - 120), ids[3]);
    await sleep(100);
    const top = (id) => row(a, id).evaluate((n) => n.getBoundingClientRect().top), was = await top(ids[3]), above = await row(a, ids[8]).evaluate((n) => n.getBoundingClientRect().bottom);
    await lane(ids[8], 'doing', '一行\n两行\n三行\n四行');
    await read(a);
    await has(a, ids[8], '四行');
    ok(`${what}: the row he sees stays`, above < 0 && Math.abs(await top(ids[3]) - was) <= 1, `${was} ${await top(ids[3])}, the other ended at ${above}`);
    if (typing) ok(`${what}: and the cursor stays in his box`, await a.evaluate(() => document.activeElement.id === 'note-new' && document.activeElement.value === '我正在写'));
  });
  await tale('the word at the right of a row', async (own) => {
    const card = ask(), ids = await leaves('一', '二', '三', '四', '五');
    await lane(ids[0], 'asking', '几点？');
    await lane(ids[1], 'asking', '选一个。', '--card', card.id);
    await lane(ids[2], 'done', '好了。');
    await lane(ids[3], 'doing', '在做。');
    for (const [where, size] of [['desk', DESK], ['phone', PHONE]]) {
      const a = await own(size), marks = await a.evaluate(() => [...document.querySelectorAll('#notes .at')].map((n) => { const r = document.createRange(); r.selectNodeContents(n); const text = r.getBoundingClientRect(), b = getComputedStyle(n, '::before'); return { is: n.dataset.is, high: n.getBoundingClientRect().height, gap: text.left - n.getBoundingClientRect().left, position: b.position, display: getComputedStyle(n).display }; }));
      ok(`the word at the right of a row, ${where}: the same in every state, its mark before it on one line`, new Set(marks.map((m) => m.is)).size === 5 && marks.every((m) => m.high === 20 && m.position === 'static' && m.display === 'block'), JSON.stringify(marks));
    }
  });
  await tale('what waits for him stands first when he opens the page', async (own) => {
    const [done, plain, asked, chosen, begun, fresh] = await leaves('查电话费', '买咖啡', '印贴纸', '换打印机', '写周报', '订机票'), card = ask();
    await lane(done, 'done', '多了两个加急包裹。');
    await lane(asked, 'asking', '急着要吗？');
    await lane(chosen, 'asking', '选一台。', '--card', card.id);
    const a = await own(), was = [asked, chosen, done, fresh, begun, plain].join(), later = (m) => a.evaluate((x) => { const real = Date.now.bind(Date); Date.now = () => real() + x * 60000; }, m);
    const hides = (yes) => a.evaluate((h) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h }); document.dispatchEvent(new Event('visibilitychange')); }, yes);
    const visit = async (hash) => { await a.evaluate((h) => { location.hash = h; }, hash); await sleep(150); };
    const stays = async (what) => ok(`what waits for him stands first: nothing changes its place, ${what}`, await order(a) === was, `${was} ${await order(a)}`);
    ok('what waits for him stands first: his words, his choice, what has come, then the newest', await order(a) === was, `${was} ${await order(a)}`);
    for (const [id, says] of [[asked, '急着要吗？'], [chosen, '选一台。'], [done, '多了两个加急包裹。']]) ok(`what waits for him stands first: our last words are there to read, ${says}`, await row(a, id).getByText(says, { exact: true }).isVisible());
    await lane(plain, 'asking', '几包？');
    await read(a);
    await has(a, plain, '几包？');
    await stays('one begins to wait');
    ok('what waits for him stands first: the line above counts it', /等你回一句 2/.test((await a.locator('#notes .waits').innerText()).replace(/\s+/g, ' ')), await a.locator('#notes .waits').innerText());
    await look();
    await button(a, asked, '回一句').click();
    await a.keyboard.type('不急');
    await look();
    await a.keyboard.press('Control+Enter');
    await has(a, asked, '✓ 已记下');
    await stays('he answers');
    await visit('#/doing');
    await visit('#/notes');
    await stays('he looks at another part and comes back');
    await hides(true);
    await hides(false);
    await read(a);
    await sleep(200);
    await stays('he looks at another window and comes back');
    await visit('#/doing');
    await later(11);
    await visit('#/notes');
    const now = [plain, chosen, done, fresh, begun, asked].join();
    ok('what waits for him stands first: opened again after 11 minutes, it is the order of now', await order(a) === now, `${now} ${await order(a)}`);
    await hides(true);
    await later(11);
    await lane(begun, 'asking', '几页？');
    await hides(false);
    await a.evaluate(() => dispatchEvent(new StorageEvent('storage', { key: 'board.note.apart', newValue: '' }))); // another tab writes: the page is drawn before the news is there
    await has(a, begun, '几页？');
    await sleep(200);
    const then = [begun, plain, chosen, done, fresh, asked].join();
    ok('what waits for him stands first: a window that comes back after 11 minutes asks for the news before it makes the order', await order(a) === then, `${then} ${await order(a)}`);
    // Back, and the news comes late: he reads the list that is there, and it stays.
    const late = async (what, away, wait, touch) => {
      await a.deaf(true);
      await hides(true);
      await later(away);
      if (touch === 'at once') await a.evaluate(() => { const runs = Date.now, at = runs(); Date.now = () => at; window.goOn = () => { Date.now = runs; }; });
      await hides(false);
      if (touch === 'later') await sleep(20);
      if (touch) await a.keyboard.press('Shift');
      if (touch === 'at once') await a.evaluate(() => goOn());
      await later(wait);
      await a.deaf(false);
      await read(a);
      await sleep(200);
      ok(`what waits for him stands first: the news comes late, ${what}`, await order(a) === then, `${then} ${await order(a)}`);
    };
    await lane(fresh, 'asking', '哪一天？');
    await late('2 minutes away and 9 without a reply are not 11 away', 2, 9);
    await late('11 minutes away, and he has touched the list since', 11, 1, 'later');
    await late('11 minutes away, and he touches the list in the very millisecond he is back', 11, 1, 'at once');
  });
  await tale('what waits is never behind the button', async (own) => {
    const ids = await leaves(...Array.from({ length: 15 }, (_, i) => `旧的第 ${i + 1} 件`)), a = await own();
    await lane(ids[0], 'asking', '还要吗？');
    await read(a);
    await a.locator(`#notes .cards [data-note="${ids[0]}"]`).waitFor({ timeout: 4000 }).catch(() => {});
    ok('what waits is never behind the button: it comes in at its own place', (await order(a)).split(',').at(-1) === String(ids[0]), await order(a));
    const b = await own({ hash: `#/notes/${ids[0]}` });
    await sleep(300);
    ok('what waits is never behind the button: opened anew it is the first, and a link still leads to it', (await order(b)).split(',')[0] === String(ids[0]) && await row(b, ids[0]).evaluate((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }), await order(b));
  });
  await tale('a quiet row is a low one', async (own) => {
    const ids = await leaves('买咖啡', '换灯泡', '示例：这一条写得长一些，在手机上和在电脑上都要两行才放得下，按钮还在第一行。'), [seen, , long] = ids;
    await lane(seen, 'seen');
    for (const [where, size, most] of [['desk', DESK, 84], ['phone', PHONE, 128]]) {
      const a = await own(size), at = (id) => row(a, id).evaluate((n) => { const b = (q) => { const r = n.querySelector(q).getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, middle: (r.top + r.bottom) / 2 }; }, r = n.getBoundingClientRect(); return { high: r.height, right: r.right, at: b('.at'), what: b('.what'), press: b('.acts [data-act]'), last: b('.acts [data-act]:last-child') }; });
      const one = await at(seen), two = await at(long);
      ok(`a quiet row is a low one, ${where}: number and state, words, presses`, one.high <= most, JSON.stringify(one));
      ok(`a quiet row is a low one, ${where}: where it stands is at the right edge of each row`, [one, two].every((x) => Math.abs(x.at.right - x.right) < 1), JSON.stringify([one, two]));
      if (where === 'desk') ok('a quiet row is a low one, desk: the presses stand level with the first line of his words, at the right', [one, two].every((x) => Math.abs(x.press.middle - x.what.top - 13) < 2 && x.press.left > x.what.right && Math.abs(x.last.right - 17 - x.right) < 1), JSON.stringify([one, two]));
      ok(`a quiet row is a low one, ${where}: whether we have seen it is said once`, await word(a, seen) === '看过了，排第 1 个' && (await row(a, seen).innerText()).match(/看过了/g).length === 1 && await word(a, long) === '还没看，排第 3 个', await row(a, seen).innerText());
      ok(`a quiet row is a low one, ${where}: a finger gets 44 px`, (await a.evaluate(`(${reach})(document.querySelector('#notes [data-note="${seen}"] [data-act="reply"]'))`)) >= 43.5);
    }
    const a = await own(), first = button(a, long, '先做这条'), was = await first.boundingBox();
    await look();
    await first.click();
    await has(a, long, '✓ 已记下');
    const now = await button(a, long, '回一句').boundingBox();
    ok('a quiet row is a low one: his press does not send the others away', Math.abs(now.y - was.y) < 1, JSON.stringify([was, now]));
    await lane(ids[1], 'done', '换好了。');
    await read(a);
    await has(a, ids[1], '换好了');
    const air = await row(a, ids[1]).evaluate((n) => n.getBoundingClientRect().bottom - n.querySelector('.acts .btn:not(.ghost)').getBoundingClientRect().bottom);
    ok('a framed button keeps its distance from the line under it', air >= 19 && air <= 24, String(air));
  });
  await tale('a part stands under its note', async (own) => {
    const [one, two, three] = await leaves('一', '二，还有三', '四'), a = await own();
    splits(two, '还有三');
    await read(a);
    const part = (await disk()).find((x) => x.id === two).into[0];
    await a.waitForSelector(`#notes .cards [data-note="${part}"]`);
    ok('a part stands under its note, not on top', (await order(a)).split(',').filter((n) => n !== String(two)).join() === [three, part, one].join(), await order(a));
  });

  await tale('a note ends under his eyes', async (own) => {
    const ids = await leaves(...Array.from({ length: 12 }, (_, n) => `第 ${n + 1} 件\n还有一行`)), a = await own(PHONE);
    await a.evaluate((i) => scrollBy(0, document.querySelector(`#notes [data-note="${i}"]`).getBoundingClientRect().top - 60), ids[6]);
    await sleep(100);
    const was = await order(a), top = (id) => row(a, id).evaluate((n) => n.getBoundingClientRect().top), next = await top(ids[5]);
    await does(ids[6], 'drop'); // on his other device
    await read(a);
    await has(a, ids[6], '不用做了 ·');
    await sleep(9000); // longer than a line of ours stays
    ok('a note ends under his eyes: it stands where it stood, and nothing under it moves', await order(a) === was && Math.abs(await top(ids[5]) - next) <= 1, `${next} ${await top(ids[5])} ${await order(a)}`);
    ok('a note ends under his eyes: its word says that it is over', /^不用做了 · 今天 \d\d:\d\d$/.test(await word(a, ids[6])) && (await row(a, ids[6]).innerText()).match(/不用做了/g).length === 1, await row(a, ids[6]).innerText());
    await a.evaluate((i) => scrollBy(0, document.querySelector(`#notes [data-note="${i}"]`).getBoundingClientRect().bottom + 10), ids[6]);
    const at = await top(ids[5]);
    await a.waitForFunction((i) => !document.querySelector(`#notes .cards.notes > [data-note="${i}"]`), ids[6], { timeout: 12000 }).catch(() => {});
    ok('a note ends under his eyes: it leaves when he does not see it', !(await order(a)).split(',').includes(String(ids[6])) && Math.abs(await top(ids[5]) - at) <= 1, `${at} ${await top(ids[5])} ${await order(a)}`);
    await does(ids[11], 'drop'); // above the window
    await read(a);
    await a.waitForFunction((i) => !document.querySelector(`#notes .cards.notes > [data-note="${i}"]`), ids[11], { timeout: 4000 }).catch(() => {});
    ok('a note ends under his eyes: one that he does not see leaves at once', !(await order(a)).split(',').includes(String(ids[11])) && Math.abs(await top(ids[5]) - at) <= 1, await order(a));
  });
  await tale('a note ends under his eyes, with a result', async (own) => {
    const [under, result, begun] = await leaves('买咖啡', '查电话费', '写周报'), a = await own(PHONE), top = () => row(a, under).evaluate((n) => n.getBoundingClientRect().top);
    await lane(result, 'done', '多了两个加急包裹。');
    await lane(begun, 'doing', '在写了。');
    await read(a);
    await has(a, result, '多了两个');
    await has(a, begun, '开始做的');
    const was = await top();
    await does(result, 'ok'); // on his other device
    await does(begun, 'drop');
    await read(a);
    await has(a, result, '知道了 ·');
    await has(a, begun, '不用做了 ·');
    ok('a note ends under his eyes, with a result: nothing under the two moves', Math.abs(await top() - was) <= 1, `${was} ${await top()}`);
  });
  await tale('parts far down', async (own) => {
    const ids = await leaves(...Array.from({ length: 15 }, (_, i) => `第 ${i + 1} 件，还有一件`)), a = await own(PHONE), last = ids[3]; // the twelfth from the top
    splits(last, '第 4 件', '还有一件');
    await read(a);
    const parts = (await disk()).find((x) => x.id === last).into;
    await a.waitForSelector(`#notes .cards [data-note="${parts[0]}"]`, { timeout: 4000 }).catch(() => {});
    const now = (await order(a)).split(',').map(Number);
    ok('parts far down: they stand behind their note, not behind the button', parts.length === 2 && parts.every((p) => now.includes(p)) && now.indexOf(parts[1]) === now.indexOf(parts[0]) + 1, now.join());
    ok('parts far down: the button counts the others only', await a.getByRole('button', { name: '再看更早的 3 条' }).isVisible());
  });
  await tale('the one link goes on', async (own) => {
    const ids = await leaves('一', '二', '三'), a = await own();
    for (const id of ids) await lane(id, 'done', '好了。');
    await read(a);
    await has(a, ids[2], '好了。');
    const link = a.locator('#notes .waits a'), at = () => a.evaluate(() => Number(location.hash.split('/').at(-1)));
    await look();
    await link.click();
    await link.click();
    const second = await at();
    await look();
    await button(a, second, '知道了').click();
    await has(a, second, '✓ 已记下');
    await link.click();
    const third = await at();
    ok('the one link goes on: after the one he has just done, not back at the first', new Set([second, third]).size === 2 && third === ids[0], `${second} ${third} of ${ids}`);
  });

  // ─── The same question under Needs you ───
  await tale('we ask again while he answers', async (own) => {
    const [id, other] = await leaves('买一个架子', '订会议室');
    await lane(id, 'asking', '急着要吗？');
    await sleep(20);
    await lane(other, 'asking', '几点？');
    const a = await own({ ...PHONE, hash: '#/' }), here = (n) => a.locator(`#asks [data-note="${n}"]`), line = () => a.locator('#asks > [data-note]').evaluateAll((l) => l.map((n) => Number(n.dataset.note)).join());
    await here(id).waitFor();
    const was = await line();
    await here(id).scrollIntoViewIfNeeded();
    await look();
    await here(id).locator('[data-act="reply"]').tap();
    await a.keyboard.type('不急');
    await lane(id, 'asking', '要大的还是小的？');
    await read(a);
    await a.waitForFunction((n) => document.querySelector(`#asks [data-note="${n}"]`).innerText.includes('要大的还是小的？'), id);
    ok('we ask again while he answers: both questions stand there, the row where it was', was === [id, other].join() && await line() === was && (await here(id).innerText()).includes('急着要吗？'), `${was} ${await line()} ${await here(id).innerText()}`);
    const sent = a.sent.length;
    await a.keyboard.press('Control+Enter');
    await sleep(300);
    ok('we ask again while he answers: his words do not go out as the answer to what he has not read', a.sent.length === sent && (await note(a)).includes('这一条刚有了新的话') && await a.evaluate(() => document.activeElement.value) === '不急', `${a.sent.length - sent} ${await note(a)}`);
    await sleep(3000);
    await a.keyboard.press('Control+Enter');
    await a.waitForFunction((n) => document.querySelector(`#asks [data-note="${n}"]`)?.innerText.includes('✓ 已记下'), id);
    const says = await here(id).innerText();
    ok('we ask again while he answers: then they do, and he can say more', says.includes('你已经回过了') && says.includes('急着要吗？') && await here(id).locator('[data-act="reply"]').innerText() === '再说一句' && (await disk()).find((x) => x.id === id).thread.at(-1).text === '不急', says);
    await read(a);
    ok('we ask again while he answers: answered, its row does not go behind the other one', await line() === was, `${was} ${await line()}`);
  });
  await tale('we found the first answer ourselves', async (own) => {
    ask(); // the list on top is drawn from two titles on
    const [id] = await leaves('买一个架子');
    await lane(id, 'asking', '放在哪个房间？');
    await lane(id, 'doing', '查到了，放书房。');
    await lane(id, 'asking', '要大的还是小的？');
    const a = await own({ ...PHONE, hash: '#/' }), here = a.locator(`#asks [data-note="${id}"]`);
    await here.waitFor();
    const says = await here.innerText(), top = await a.locator('#toc').innerText();
    ok('we found the first answer ourselves: only the second question stands, in the row and on top', says.includes('要大的还是小的？') && top.includes('要大的还是小的？') && !`${says} ${top}`.includes('放在哪个房间'), `${says} | ${top}`);
  });
  await tale('a question that he need not answer any more', async (own) => {
    const card = ask(), [taken, moved] = await leaves('换灯泡', '选颜色');
    await lane(taken, 'asking', '白的吗？');
    await lane(moved, 'asking', '哪个颜色？');
    const a = await own({ ...PHONE, hash: '#/' }), here = (n) => a.locator(`#asks [data-note="${n}"]`), says = (n, t) => a.waitForFunction(([i, x]) => document.querySelector(`#asks [data-note="${i}"]`)?.innerText.includes(x), [n, t], { timeout: 4000 }).then(() => true, () => false);
    await here(taken).waitFor();
    await here(taken).locator('[data-act="reply"]').tap();
    await a.keyboard.type('暖一点的');
    await look();
    await here(taken).getByRole('button', { name: '不写了' }).tap();
    await lane(taken, 'doing', '有现成的，不用问了。');
    await lane(moved, 'asking', '请你选一下。', '--card', card.id);
    await read(a);
    ok('a question that he need not answer any more: it says so', await says(taken, '这一条现在不用你回') && await says(moved, '现在要你在卡片上选'), `${await here(taken).innerText()} | ${await here(moved).innerText()}`);
    ok('a question that he need not answer any more: no title says that he has answered', !(await a.locator('#toc').innerText()).includes('✓') && (await a.locator('#verdict').innerText()) === '1 件事等你。', await a.locator('#toc').innerText());
    ok('a question that he need not answer any more: a draft of his keeps its way back', await here(taken).locator('[data-act="reply"]').isVisible() && (await here(taken).innerText()).includes('写了还没发'), await here(taken).innerText());
  });
  await tale('a note that asks stands with the questions', async (own) => {
    const card = ask(), [id, other] = await leaves('看看哪家能印贴纸', '订会议室');
    await lane(id, 'asking', '一家 120 美元三天，一家 80 美元十天。急着要吗？');
    await lane(other, 'asking', '几点？');
    const a = await own({ ...PHONE, hash: '#/' }), here = (n) => a.locator(`#asks [data-note="${n}"]`), says = (n) => here(n).innerText();
    await here(id).waitFor();
    ok('a note that asks stands with the questions: counted once with them', (await a.locator('#verdict').innerText()) === '3 件事等你。' && (await a.title()) === '(3) 需要你' && /需要你\s*3\s*$/.test(await a.locator('#tabs a', { hasText: '需要你' }).innerText()) && /^\s*备忘\s*$/.test(await a.locator('#tabs a', { hasText: '备忘' }).innerText()), `${await a.locator('#verdict').innerText()} ${await a.locator('#tabs').innerText()}`);
    ok('a note that asks stands with the questions: what we ask, and what he had written', (await says(id)).includes('急着要吗？') && (await says(id)).includes('看看哪家能印贴纸'), await says(id));
    ok('a note that asks stands with the questions: under a name and a number of its own', (await a.locator('#asks > .group').innerText()).replace(/\s+/g, ' ').trim() === '备忘 2', JSON.stringify(await a.locator('#asks > .group').innerText()));
    ok('a note that asks stands with the questions: its title is on the list on top', await a.locator('#toc a', { hasText: '急着要吗？' }).count() === 1);
    await here(id).scrollIntoViewIfNeeded();
    await look();
    await here(id).locator('[data-act="reply"]').tap();
    await a.keyboard.type('不急');
    await look();
    await here(id).getByRole('button', { name: '发出去' }).tap();
    await a.waitForFunction((n) => document.querySelector(`#asks [data-note="${n}"]`)?.innerText.includes('✓ 已记下'), id);
    ok('a note that asks stands with the questions: answered here, saved on the note', (await disk()).find((x) => x.id === id).thread.at(-1).text === '不急' && (await a.locator('#verdict').innerText()) === '2 件事等你。', await a.locator('#verdict').innerText());
    ok('a note that asks stands with the questions: one button is left, to say more', (await here(id).locator('.acts > *').allInnerTexts()).join() === '再说一句');
    await elsewhere({ do: 'reply', note: other, text: '十点' });
    await a.evaluate(() => scrollTo(0, 0));
    await read(a);
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '1 件事等你。');
    ok('a note that asks stands with the questions: answered elsewhere, counted no more', true);
    await a.goto(`${url}#/notes`);
    await a.waitForSelector(`#notes [data-note="${id}"]`);
    ok('a note that asks stands with the questions: his answer stands in 备忘', (await a.locator(`#notes [data-note="${id}"]`).innerText()).includes('不急'));
    await a.goto(`${url}#/`);
    await a.locator('.view[data-view="need"]:not([hidden])').waitFor();
    ok('a note that asks stands with the questions: gone when he comes back', await a.locator('#asks [data-note]').count() === 0 && await a.locator(`#cards [data-card="${card.id}"]`).count() === 1);
  });
  await tale('a note with a choice is one thing', async (own) => {
    const card = ask(), [id] = await leaves('老客户的价格');
    await lane(id, 'asking', '请你选一下。', '--card', card.id);
    const a = await own({ hash: '#/' });
    await a.locator(`#cards [data-card="${card.id}"]`).waitFor();
    ok('a note with a choice is one thing: the question stands once', await a.locator('#asks [data-note]').count() === 0 && (await a.locator('#verdict').innerText()) === '1 件事等你。');
  });
  await tale('from another part', async (own) => {
    const a = await own({ ...PHONE, hash: '#/next' });
    await a.locator('.view[data-view="next"]:not([hidden])').waitFor();
    await a.screenshot({ path: path.join(shots, 'jot-390.png') });
    await a.locator('#jot').tap();
    ok('from another part: 记一条 leads to the box, and the cursor is in it', await a.evaluate(() => location.hash === '#/notes' && document.activeElement?.id === 'note-new' && scrollY === 0));
    await sleep(300);
    ok('from another part: it stays there', await a.evaluate(() => document.activeElement?.id === 'note-new') && !await a.locator('#jot').isVisible());
    await a.keyboard.type('马上记下');
    await a.goBack();
    await a.locator('.view[data-view="next"]:not([hidden])').waitFor();
    ok('from another part: back is where he was', await a.locator('#jot').isVisible());
  });
  await tale('keyboard only', async (own) => {
    const [one, two] = await leaves('一件', '两件'), a = await own({ ...DESK, hash: '#/' });
    const to = async (what) => { for (let i = 0; i < 60; i += 1) { if (await a.evaluate((q) => document.activeElement?.matches(q), what)) return true; await a.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab'); } return false; };
    ok('keyboard only: 记一条', await to('#jot'));
    await a.keyboard.press('Enter');
    await a.keyboard.type('键盘写的');
    await a.keyboard.press('Enter');
    await a.keyboard.type('第二行');
    ok('keyboard only: the button is next', await to('.pile .btn.primary'));
    await a.keyboard.press('Enter');
    await pile(a).locator('.good').waitFor();
    await sleep(100);
    ok('keyboard only: Enter makes a new line, both lines are one note, and he can go on writing', await a.evaluate(() => document.activeElement?.id === 'note-new') && (await disk()).filter((x) => x.state === 'new').length === 3 && (await disk()).some((x) => x.state === 'new' && x.text === '键盘写的\n第二行'));
    ok('keyboard only: to a note', await to(`#notes [data-note="${one}"] [data-act="reply"]`));
    await a.keyboard.press('Enter');
    await a.keyboard.type('多说一句');
    ok('keyboard only: send it', await to(`#notes [data-note="${one}"] .slot .btn`));
    await a.keyboard.press('Enter');
    await has(a, one, '✓ 已记下');
    await sleep(100);
    ok('keyboard only: back on the button that opened the box', await a.evaluate((i) => document.activeElement?.closest('[data-note]')?.dataset.note === String(i) && document.activeElement.dataset.act === 'reply', one), await a.evaluate(() => document.activeElement?.outerHTML.slice(0, 200)));
    ok('keyboard only: drop another', await to(`#notes [data-note="${two}"] [data-act="drop"]`));
    await sleep(700);
    await a.keyboard.press('Enter');
    await has(a, two, '✓ 已记下');
    await sleep(100);
    ok('keyboard only: the keyboard stays with the note', await a.evaluate((i) => document.activeElement?.closest('[data-note]')?.dataset.note === String(i), two), await a.evaluate(() => document.activeElement?.outerHTML.slice(0, 200)));
  });
  // ─── Enter is a line, Cmd+Enter sends ───
  const PASTED = '“两盆罗勒，一盆薄荷\n每天早上浇水\n不要晒到中午的太阳”';
  const fresh = async () => (await disk()).filter((x) => x.state === 'new').map((x) => x.text);
  for (const held of ['Meta', 'Control']) await tale(`a pasted text, sent with ${held}+Enter`, async (own) => {
    const a = await own();
    await box(a).focus();
    await a.keyboard.insertText(PASTED); // all of it at once, as a paste does
    ok(`a pasted text, ${held}: three lines are one note, and it says so`, (await a.locator('#note-count').innerText()) === '会记成 1 条', await a.locator('#note-count').innerText());
    await a.keyboard.press(`${held}+Enter`);
    await pile(a).locator('.good').waitFor();
    ok(`a pasted text, ${held}: one note, word for word, with one request`, JSON.stringify(await fresh()) === JSON.stringify([PASTED]) && a.sent.length === 1, JSON.stringify(await fresh()));
    ok(`a pasted text, ${held}: the box is empty and he can go on`, await box(a).inputValue() === '' && await a.evaluate(() => document.activeElement?.id === 'note-new'));
  });
  await tale('Enter alone is a new line', async (own) => {
    const a = await own();
    await box(a).focus();
    await a.keyboard.type('一');
    for (const key of ['Enter', 'Shift+Enter']) await a.keyboard.press(key);
    await a.keyboard.type('二');
    await sleep(300);
    ok('Enter alone is a new line: nothing goes out', !a.sent.length && await box(a).inputValue() === '一\n\n二', JSON.stringify([a.sent.length, await box(a).inputValue()]));
  });
  await tale('Cmd+Enter that is no press', async (own) => {
    const a = await own(), key = (more) => box(a).evaluate((t, o) => {
      const e = new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true, cancelable: true, ...o });
      if (o.keyCode) Object.defineProperty(e, 'keyCode', { value: o.keyCode });
      t.dispatchEvent(e);
      return e.defaultPrevented;
    }, more);
    await box(a).focus();
    await a.keyboard.press('Control+Enter');
    ok('Cmd+Enter that is no press: an empty box sends nothing and gets no line', !a.sent.length && await box(a).inputValue() === '');
    await box(a).fill('还在打字');
    ok('Cmd+Enter that is no press: while a word is put together the key is left to it', !await key({ isComposing: true }) && !await key({ keyCode: 229 }));
    const held = await key({ repeat: true });
    await sleep(300);
    ok('Cmd+Enter that is no press: none of these was sent', !a.sent.length && await box(a).inputValue() === '还在打字', JSON.stringify(a.sent));
    ok('Cmd+Enter that is no press: the key is the page\'s own, the browser makes no line of it', held && await key({}));
    await pile(a).locator('.good').waitFor();
    ok('Cmd+Enter that is no press: the same key without all that is one', a.sent.length === 1);
  });
  await tale('Cmd+Enter held down, on a slow line', async (own) => {
    const a = await own();
    await box(a).fill('只一次');
    a.how = 600;
    await box(a).focus();
    await a.keyboard.down('Control');
    for (let i = 0; i < 4; i += 1) await a.keyboard.down('Enter');
    await a.keyboard.up('Enter');
    await a.keyboard.press('Enter');
    await a.keyboard.up('Control');
    await pile(a).locator('.good').waitFor();
    ok('Cmd+Enter held down, on a slow line: one request, one note, no empty lines', a.sent.length === 1 && (await fresh()).join() === '只一次' && await box(a).inputValue() === '', JSON.stringify([a.sent.length, await fresh(), await box(a).inputValue()]));
  });
  await tale('Cmd+Enter after a lost reply', async (own) => {
    const a = await own();
    await a.deaf(true);
    a.how = 'lost';
    await box(a).fill('一行\n又一行');
    await box(a).press('Control+Enter');
    await pile(a).locator('.bad:not(.hint)').waitFor();
    a.how = 'ok';
    await look();
    await box(a).press('Control+Enter');
    await pile(a).locator('.good').waitFor();
    ok('Cmd+Enter after a lost reply: the same request again, and one note', a.sent.length === 2 && JSON.stringify(a.sent[0]) === JSON.stringify(a.sent[1]) && (await fresh()).length === 1, JSON.stringify(a.sent));
    await a.deaf(false);
  });
  await tale('Cmd+Enter in a reply', async (own) => {
    const [id] = await leaves('一件'), a = await own();
    await button(a, id, '回一句').click();
    const say = a.locator(`#note-say-${id}`);
    await say.press('Control+Enter');
    ok('Cmd+Enter in a reply: nothing written, nothing sent', !a.sent.length);
    await say.pressSequentially('补一句');
    await say.press('Enter');
    await say.pressSequentially('第二行');
    await say.press('Control+Enter');
    await has(a, id, '✓ 已记下');
    const said = (await disk()).find((x) => x.id === id).thread.filter((e) => e.kind === 'reply').map((e) => e.text);
    ok('Cmd+Enter in a reply: both lines as one reply', said.length === 1 && said[0] === '补一句\n第二行' && a.sent.length === 1, JSON.stringify(said));
  });
  await tale('the keys are named where there is a keyboard', async (own) => {
    const desk = await own(), phone = await own(PHONE), sign = (a) => pile(a).locator('.keys');
    ok('the keys are named where there is a keyboard: beside the button, and for a screen reader on it', await sign(desk).isVisible() && /^(⌘|Ctrl) ↵$/.test(await sign(desk).innerText()) && (await leave(desk).getAttribute('aria-keyshortcuts')) === 'Meta+Enter Control+Enter', await sign(desk).textContent());
    ok('the keys are named where there is a keyboard: not on a phone', !await sign(phone).isVisible());
    for (const [name, userAgent, want] of [['a Mac', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.0 Safari/605.1.15', '⌘ ↵'], ['Windows', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36', 'Ctrl ↵']]) {
      const a = await own({ userAgent });
      ok(`the keys are named where there is a keyboard: ${name}`, await sign(a).innerText() === want, await sign(a).innerText());
    }
  });
  await tale('his words are words', async (own) => {
    const [id] = await leaves('<img src=x onerror="window.hit=1"><b>粗</b>'), a = await own();
    ok('his words are words, never a part of the page', (await row(a, id).innerText()).includes('<b>粗</b>') && await a.evaluate(() => !window.hit && !document.querySelector('.note img, .note .what b')));
  });

  // ─── Who else reads ───
  await story('a reader', async () => {
    const [id] = await leaves('只有他能看的');
    for (const login of ['lee', 'sam', 'pat']) {
      const a = await open({ login, hash: `#/notes/${id}` });
      const text = await a.locator('body').innerText();
      ok(`${login}: no tab, no way in, no words`, !text.includes('备忘') && !text.includes('只有他能看的') && !await a.locator('#jot').isVisible() && await a.locator('#tabs a[href="#/notes"]').count() === 0 && await a.locator('.view[data-view="need"]').isVisible(), text.slice(0, 200));
      ok(`${login}: the service tells nothing either`, !('notes' in await state(login)));
      await a.context().close();
    }
  });

  await tale('a very small phone', async (own) => {
    const card = ask(), [id, other] = await leaves(`一件事 https://example.com/${'long'.repeat(30)}`, '两件事');
    await lane(id, 'asking', '要哪一种？');
    await lane(other, 'asking', '在那里选。', '--card', card.id);
    const a = await own({ ...PHONE, width: 320, height: 568 });
    await several(a, '一\n二');
    for (const hash of ['#/notes', '#/']) {
      await a.goto(url + hash);
      await a.waitForSelector(hash === '#/' ? '#cards [data-card]' : '#notes .note');
      await a.evaluate(() => document.fonts.ready.then(() => true));
      const out = await a.evaluate(() => [...document.querySelectorAll('.page *')].filter((n) => n.getClientRects().length && !n.closest('.sr,.skip') && n.getBoundingClientRect().right > innerWidth + 0.5).map((n) => n.className || n.tagName));
      ok(`a very small phone: nothing sticks out on ${hash}`, !out.length && await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth), out.join());
      await a.screenshot({ path: path.join(shots, `small-${hash === '#/' ? 'need' : 'notes'}.png`) });
    }
  });

  // ─── How it looks, in every state ───
  await tale('pictures', async () => {
    const card = ask({ title: '示例：老客户的价格，要不要跟着新的走？' });
    const ids = JSON.parse(seed('notes', card.id));
    for (const colorScheme of ['light', 'dark']) {
      for (const [name, size] of [['390', PHONE], ['1280', { width: 1280, height: 800 }], ['1440', { width: 1440, height: 900 }]]) {
        const a = await open({ ...size, colorScheme, hash: '#/notes' });
        await a.waitForSelector(`#notes [data-note="${ids.asking}"]`);
        await a.evaluate(() => document.fonts.ready.then(() => true));
        const file = path.join(shots, `notes-${name}-${colorScheme}`);
        await a.screenshot({ path: `${file}-fold.png` });
        await fold(a).locator('> summary').click();
        await a.locator(`#notes [data-note="${ids.asking}"] [data-act="reply"]`).click();
        await a.screenshot({ path: `${file}.png`, fullPage: true });
        await a.evaluate(`window.reach = ${reach}`);
        const m = await a.evaluate(() => {
          const seen = (n) => n.getClientRects().length && !n.closest('.sr,.skip');
          for (const d of document.querySelectorAll('details')) d.open = true;
          const small = [...document.querySelectorAll('.view:not([hidden]) :is(button,a,summary,textarea,input)')].filter(seen).filter((n) => n.getBoundingClientRect().height < 43.5 && window.reach(n) < 43.5).map((n) => `${n.tagName} ${n.textContent.slice(0, 20)} ${n.getBoundingClientRect().height}`);
          const out = [...document.querySelectorAll('.page *')].filter(seen).filter((n) => n.getBoundingClientRect().right > innerWidth + 0.5).map((n) => n.className || n.tagName);
          return { small, out, wide: document.documentElement.scrollWidth > innerWidth, primary: document.querySelectorAll('.view:not([hidden]) .btn.primary').length, sizes: [...new Set([...document.querySelectorAll('.view:not([hidden]) *')].filter(seen).filter((n) => [...n.childNodes].some((t) => t.nodeType === 3 && t.data.trim())).map((n) => getComputedStyle(n).fontSize))] };
        });
        ok(`${name} ${colorScheme}: nothing sticks out`, !m.wide && !m.out.length, JSON.stringify(m.out));
        ok(`${name} ${colorScheme}: every target is 44 px high`, !m.small.length, JSON.stringify(m.small));
        ok(`${name} ${colorScheme}: one primary button`, m.primary === 1);
        console.log(`     sizes ${m.sizes.join(' ')}`);
        await a.goto(`${url}#/`);
        await a.waitForSelector('.view[data-view="need"]:not([hidden])');
        await a.screenshot({ path: path.join(shots, `need-${name}-${colorScheme}.png`) });
        const high = await a.evaluate(`(${reach})(document.getElementById('jot'))`);
        ok(`${name} ${colorScheme}: 记一条 is 44 px high for a finger`, high >= 43.5, String(high));
        await a.context().close();
      }
    }
  });
  ok('no script error and nothing the CSP refused', !counted.problems.length && counted.styles <= (engine === 'webkit' ? counted.pictures : 0), `${counted.styles} styles refused, ${counted.pictures} pictures\n${counted.problems.join('\n')}`);
  await finish();
} catch (e) { await finish(e); }
