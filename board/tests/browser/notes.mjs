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
const fold = (a) => a.locator('#mail-list [data-group="finished"]');
const entry = (a, id) => a.locator('#mail-list a[data-id="' + id + '"]');
const select = async (a, id) => {
  if (!await entry(a, id).isVisible() && await row(a, id).isVisible()) return;
  if (await a.locator('.mail-back').isVisible()) await a.locator('.mail-back').click();
  await entry(a, id).click();
  await row(a, id).waitFor();
};
const row = (a, id) => a.locator(`#notes [data-note="${id}"]`);
const button = (a, id, name) => row(a, id).locator('.acts').getByRole('button', { name, exact: true });
const has = (a, id, text) => a.waitForFunction(([i, t]) => document.querySelector(`#notes [data-note="${i}"]`)?.innerText.includes(t), [id, text])
  .catch(async () => { throw new Error(`#${id} never said "${text}": ${JSON.stringify([await row(a, id).allInnerTexts(), await note(a), a.sent.length])}`); });
/** Where it stands, the word at the right of its row. */
const word = async (a, id) => (await (await row(a, id).isVisible() ? row(a, id).locator('.at') : entry(a, id).locator('.mail-state')).textContent()).replace(/\s+/g, ' ').trim();
/** The same without what it says about our having seen it. */
const stood = async (a, id) => (await word(a, id)).replace(/^(还没看|看过了)，/, '');
const order = (a) => a.locator('#mail-list [data-id]').evaluateAll((rows) => rows.map((n) => n.dataset.id).join());
const note = (a) => a.evaluate(() => { const n = document.getElementById('toast'); return n.hidden ? '' : n.innerText; });
const SIX = '- 查一下域名哪天到期\n- 给 Lee 回信\n   他问的是合同那一页\n\n1. 订会议室\n2、看看新的打印机\n• 把上周的数字发我\n（3）记得买牛奶';
const SPLIT = ['- 查一下域名哪天到期', '- 给 Lee 回信\n   他问的是合同那一页', '1. 订会议室', '2、看看新的打印机', '• 把上周的数字发我', '（3）记得买牛奶'];
const DESK = { viewport: { width: 1440, height: 900 } };
/** A story that starts and ends without live notes. */
const tale = (name, tell) => story(name, async (own) => {
  for (const x of await disk()) if (!['closed', 'withdrawn'].includes(x.state)) await elsewhere({ do: x.can.includes('ok') ? 'ok' : 'drop', note: x.id, seen: x.last });
  await tell(async (o = DESK) => {
    const newest = Math.max(0, ...(await disk()).filter((x) => !['closed', 'withdrawn'].includes(x.state)).map((x) => x.id));
    const a = await own({ hash: 'notes/' + (newest || 'new'), ...o });
    if (!o.hash) await a.waitForSelector(newest ? '#note-say-' + newest : '#note-new');
    return a;
  });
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
      ok(`a pile of six, ${where}: each stands alone, and is not called read`, await word(a, items[5].id) === '还没看，排第 6 个', await entry(a, items[5].id).textContent());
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
    await select(a, live[0].id);
    await row(a, live[0].id).locator('textarea').click();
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
    const [id] = await leaves('看看哪家能印贴纸'), a = await own({ hash: 'notes/new' }), b = await own({ hash: 'notes/new', context: a.context() });
    const opens = async (p) => { await select(p, id); await p.locator('#note-say-' + id).waitFor(); };
    for (const [what, box, send, bad] of [['a new note', '#note-new', leave(a), pile(a).locator('.bad:not(.hint)')],
      ['a reply', `#note-say-${id}`, row(a, id).getByRole('button', { name: '发出去' }), row(a, id).locator('.slot .bad')]]) {
      const area = a.locator(box), name = `two tabs, and a save that fails: ${what}`;
      if (what === 'a reply') { await opens(a); await opens(b); }
      await area.fill('先写的');
      await b.waitForFunction((q) => document.querySelector(q)?.value === '先写的', box);
      let cut;
      const held = new Promise((r) => { cut = r; });
      await a.route(/\/api\/note$/, async (r) => { await held; await r.abort(); });
      await look(); // the reply button moved into place when he opened the thread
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
    await row(a, id).locator('textarea').tap();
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
    ok('he answers: the reply box is ready and empty', await a.locator(`#note-say-${id}`).inputValue() === '' && await a.evaluate((i) => localStorage.getItem(`board.note.draft.${i}`) === null, id));
    ok('he answers: it stays before his eyes', await row(a, id).evaluate((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }), String(first));
  });
  await tale('a draft of a reply', async (own) => {
    const [id] = await leaves('一件小事'), a = await own();
    await row(a, id).locator('textarea').click();
    await a.keyboard.type('写了一半');
    await a.keyboard.press('Escape');
    ok('a draft of a reply: Esc returns to its row', await entry(a, id).evaluate((n) => document.activeElement === n));
    await a.reload();
    await a.waitForSelector(`#notes [data-note="${id}"]`);
    await row(a, id).locator('textarea').click();
    ok('a draft of a reply: survives a reload', await a.locator(`#note-say-${id}`).inputValue() === '写了一半');
  });
  await tale('this one first', async (own) => {
    const [one, two, three] = await leaves('第一件', '第二件', '第三件'), a = await own(PHONE);
    await select(a, one);
    ok('this one first: the first one has no such button', !await button(a, one, '先做这条').count());
    await select(a, three);
    ok('this one first: the third one has the button', await button(a, three, '先做这条').count() === 1);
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
    await select(a, one);
    await look();
    await button(a, one, '不用做了').click();
    await has(a, one, '✓ 已记下');
    ok('not to be done: saved and still open beside the list', (await disk()).find((x) => x.id === one).state === 'withdrawn' && /不做了/.test(await row(a, one).innerText()) && await word(a, one) === '已了结' && await order(a) === String(two) && await row(a, one).isVisible(), `${await row(a, one).innerText()} ${await word(a, one)}`);
    await a.screenshot({ path: path.join(shots, 'dropped.png') });
    await look();
    await row(a, one).locator('textarea').click();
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
    ok('a result: the kept note has its outcome', (await row(a, kept).innerText()).includes('助手 · 记下了'));
    await select(a, id);
    ok('a result: both wait for his eyes', await word(a, id) === '有结果了' && await row(a, id).getByRole('link', { name: '账单' }).getAttribute('href') === 'https://example.com/bill', await row(a, id).innerText());
    ok('a result: nothing on the line on top asks him', (await a.locator('#verdict').innerText()) === '现在没有事等你。');
    await look();
    await button(a, id, '知道了').tap();
    await has(a, id, '✓ 已记下');
    ok('a result: he has seen it, and it says where it went', (await disk()).find((x) => x.id === id).state === 'closed' && (await row(a, id).innerText()).includes('收进「已了结」'));
    await sleep(8600);
    ok('a result: the line stays as long as he sees it', await a.locator(`#notes .mail-talk [data-note="${id}"]`).count() === 1);
    await a.goto(`${url}#/doing`);
    await sleep(1600); // the page looks every half second, and not while it rolls
    await a.goto(`${url}#/notes`);
    await a.waitForFunction((i) => !document.querySelector(`#notes .mail-talk [data-note="${i}"]`), id);
    ok('a result: then it stands folded among those that are over', (await fold(a).locator('button').innerText()).includes('已完成') && !await entry(a, id).count());
    await fold(a).locator('button').tap();
    await select(a, id);
    await look();
    await row(a, id).locator('textarea').tap();
    await a.keyboard.type('这个月也查一下');
    await look();
    await row(a, id).getByRole('button', { name: '发出去' }).tap();
    await a.waitForFunction((i) => document.querySelector(`#notes .mail-talk [data-note="${i}"]`)?.innerText.includes('✓ 已记下'), id);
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
    await select(a, other);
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
    await select(a, one); await look();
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
    await select(a, id);
    await a.deaf(true);
    splits(id, '把旧网站删掉', '把域名退掉');
    await look();
    await button(a, id, '不用做了').click();
    await has(a, id, '分成了');
    ok('dropped after it was split: refused, and he sees why', (await disk()).find((x) => x.id === id).state === 'seen' && (await row(a, id).innerText()).includes('没有记：这一条刚分成了几条。看一眼再点。') && !(await row(a, id).innerText()).includes('不做了。'), await row(a, id).innerText());
    a.how = 'abort';
    counted.news = true; // the line that says 连不上了
    await select(a, lost);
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
  const told = async (a, id, text) => ({ at: await word(a, id), listed: await a.locator(`#notes .mail-talk [data-note="${id}"]`).count(), says: await row(a, id).locator(':scope > .status').innerText().catch(() => ''),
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
    await entry(a, parts[1]).waitFor({ state: 'attached' });
    now = await told(a, id, text);
    ok(`split up whole, then ${what}: also after the next reading, with the new ones beside it`, all(now) && (await row(a, id).innerText()).includes('分成了别的几条'), JSON.stringify(now));
    ok(`split up whole, then ${what}: nothing was written`, (await disk()).filter((x) => parts.includes(x.id)).every((x) => x.state === 'seen') && !(await disk()).find((x) => x.id === id).thread.some((e) => e.by === 'you'));
    await look();
    await row(a, id).locator('.meta').getByRole('link', { name: `#${parts[0]}` }).tap();
    await row(a, parts[0]).waitFor();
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
    if (again) { await a.reload(); await entry(a, parts[1]).waitFor({ state: 'attached' }); } else { await read(a); await entry(a, parts[1]).waitFor({ state: 'attached' }); }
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
    const heard = () => a.waitForFunction(() => document.querySelector('#rest span'));
    if (again) { await a.reload(); await heard(); await sleep(8600); await a.reload(); await heard(); } else { await read(a); await heard(); await sleep(9200); }
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await entry(a, id).click(); // the warning is visible even for a finished note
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
      const reading = a.waitForResponse((r) => r.url().endsWith('/api/state') && r.status() === 200);
      await read(a);
      ok('the new part is in the reading', (await (await reading).json()).notes.items.some((x) => x.id === now));
    }
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await entry(a, id).click(); // the warning is visible even for a finished note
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
    await entry(a, last).waitFor({ state: 'attached' });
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
    ok('a lost press he has read of: it stays while he sees it', await a.locator(`#notes .mail-talk [data-note="${id}"] .status .bad`).count() === 1);
    ok('a lost press he has read of: the try is not kept any more', await a.evaluate((i) => localStorage.getItem(`board.note.press.${i}`) === null, id));
    await a.goto(`${url}#/doing`);
    await sleep(1600);
    await a.goto(`${url}#/notes`);
    ok('a lost press he has read of: then it goes', await a.locator(`#notes .mail-talk [data-note="${id}"]`).count() === 0);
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
    await row(a, ids[3]).locator('textarea').click();
    await a.keyboard.type('我正在');
    await a.evaluate((i) => { window.box = document.getElementById(`note-say-${i}`); window.top0 = window.box.getBoundingClientRect().top; }, ids[3]);
    await lane(ids[0], 'asking', '有个问题要问你。');
    await lane(ids[1], 'done', '好了。');
    await read(a);
    await entry(a, ids[1]).getByText('助手：好了。').waitFor();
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
    const a = await own({ ...PHONE, height: 664, hash: 'notes/new' });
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
    const ids = await leaves(...Array.from({ length: 6 }, (_, i) => `第 ${i + 1} 件`)), a = await own({ ...PHONE, height: 664, hash: '#/notes' });
    for (const [i, up] of [[2, 70], [3, 110], [4, 160]]) {
      await entry(a, ids[i]).evaluate((n, d) => { const list = n.closest('#mail-list'); list.scrollTop += n.getBoundingClientRect().bottom - (innerHeight - d); }, up);
      await select(a, ids[i]);
      await row(a, ids[i]).locator('textarea').tap();
      await sleep(100);
      const at = await a.evaluate((id) => ({ low: document.querySelector(`#notes [data-note="${id}"] .send .btn`).getBoundingClientRect().bottom, bar: document.getElementById('tabs').getBoundingClientRect().top, in: document.activeElement?.id === `note-say-${id}` }), ids[i]);
      ok(`the box he opened: 发出去 stands above the bar, ${up} px`, at.in && at.low <= at.bar, JSON.stringify(at));
      await a.keyboard.press('Escape');
    }
  });
  await tale('a button that has just moved', async (own) => {
    const [, id] = await leaves('一', '二'), a = await own();
    const drop = button(a, id, '不用做了'), before = await drop.boundingBox();
    await sleep(1000);
    await lane(id, 'asking', '问一句。');
    await read(a);
    await has(a, id, '问一句。');
    ok('a button that has just moved: no more promotion button', Math.abs((await drop.boundingBox()).x - before.x) > 4);
    await drop.click();
    ok('a button that has just moved takes no press, and says so', (await note(a)).includes('页面刚动过') && (await disk()).find((x) => x.id === id).state === 'asking', await note(a));
  });

  // ─── A question on 需要你 that a note led to ───
  await tale('a choice', async (own) => {
    const [id] = await leaves('老客户的价格要不要变'), card = ask();
    await lane(id, 'asking', '会动到 14 个老客户的账单，请你选一下。', '--card', card.id);
    const a = await own(PHONE);
    ok('a choice: the frame is on the way to the question', (await framed(a, id)).join() === '去选一下' && await row(a, id).locator('textarea').isVisible(), (await framed(a, id)).join());
    ok('a choice: the note says so and names the question', (await row(a, id).innerText()).includes('要你选一下') && (await row(a, id).innerText()).includes(card.title));
    ok('a choice: counted once on top, as the question it is', (await a.locator('#verdict').innerText()).trim() === '1 件事等你。', await a.locator('#verdict').innerText());
    const [other] = await leaves('另一件');
    await lane(other, 'asking', '要哪一种？');
    await read(a);
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '2 件事等你。');
    ok('a choice: each says what it waits for', await word(a, other) === '等你回一句' && await word(a, id) === '要你选一下', `${await word(a, other)} ${await word(a, id)}`);
    await select(a, other);
    ok('a choice: a plain question has a reply box', await row(a, other).locator('textarea').isVisible());
    await select(a, id);
    await a.screenshot({ path: path.join(shots, 'both-kinds.png') });
    await does(other, 'drop');
    await read(a);
    await a.waitForFunction(() => document.getElementById('verdict').innerText.trim() === '1 件事等你。');
    await row(a, id).locator('.links').getByRole('link', { name: card.title }).tap();
    const there = a.locator(`#cards [data-card="${card.id}"]`);
    ok('a choice: the link leads to the question', await there.evaluate((n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.top < 200 && location.hash === '#/'; }), await there.evaluate((n) => `${n.getBoundingClientRect().top} ${location.hash}`));
    await there.getByRole('link', { name: `来自备忘 #${id}` }).tap();
    await a.waitForFunction((i) => { const r = document.querySelector(`#notes [data-note="${i}"]`).getBoundingClientRect(); return r.height && r.top >= 0 && r.top < innerHeight - 100; }, id);
    ok('a choice: and back', await a.evaluate((i) => location.pathname === `/notes/${i}`, id));
    await a.goBack();
    await there.waitFor();
    await look();
    await there.locator('[data-choice="yes"]').tap();
    await a.locator('#cards .saved').waitFor();
    await read(a);
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await select(a, id);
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
    await select(a, late);
    await has(a, late, '排第 2 个');
    await a.deaf(true);
    await a.evaluate((i) => document.querySelector(`#notes [data-note="${i}"]`).scrollIntoView({ block: 'center' }), late);
    await look();
    await button(a, late, '先做这条').tap();
    await has(a, late, '现在它排第一个');
    ok('a choice that a lane takes up: a press on another one still works', await stood(a, late) === '排第 1 个' && await stood(a, front) === '排第 2 个');
    await select(a, id);
    ok('a choice that a lane takes up: nor after a press on another one', await stands(a) === '你选了「同意」，有人在做了');
    await a.deaf(false);
    await elsewhere({ do: 'reply', note: id, text: '要黑的' });
    await read(a);
    await has(a, id, '你说的收到了，还没看');
    board('done', card.id, '--answer', answer, '--lane', 'demo', '买好了。');
    await read(a);
    await a.locator('#tabs a', { hasText: '需要你' }).tap();
    await a.waitForFunction((i) => document.querySelector(`#decided [data-card="${i}"]`)?.innerText.includes('买好了。'), card.id);
    await a.locator('#tabs a', { hasText: '备忘' }).tap();
    await select(a, id);
    ok('a choice that a lane takes up: words of his that nobody has read are still named', (await stands(a)).endsWith('你说的收到了，还没看'), await stands(a));
    const [other] = await leaves('要不要换灯'), more = ask();
    await lane(other, 'asking', '换吗？', '--card', more.id);
    board('done', more.id, '--answer', await chooses(more.id, 'yes'), '--lane', 'demo', '换好了。');
    await read(a);
    await select(a, other);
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
    await select(a, id);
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
    ok('search: the finished section starts folded', !await entry(a, old).count());
    const find = a.locator('#note-find');
    for (const [word, id] of [['河马住在', old], ['长颈鹿', live], [`#${old}`, old]]) {
      await find.fill(word);
      const hits = await a.locator('#mail-list [data-id]').evaluateAll((l) => l.map((n) => Number(n.dataset.id)));
      ok(`search: ${word} finds the one`, hits.length === 1 && hits[0] === id, JSON.stringify(hits));
    }
    await find.fill('长颈鹿');
    ok('search: one that is not over says where it stands', (await entry(a, live).innerText()).includes('排第 1 个'));
    await entry(a, live).click();
    await sleep(200);
    ok('search: and leads there', new URL(a.url()).pathname === '/notes/' + live && await row(a, live).isVisible());
    await find.fill('没有这样的词');
    ok('search: nothing found is said', (await a.locator('#mail-list').innerText()).includes('没有找到「没有这样的词」。'));
    const b = await own({ hash: `#/notes/${old}` });
    await b.waitForFunction((i) => { const r = document.querySelector(`#notes [data-note="${i}"]`)?.getBoundingClientRect(); return r?.height && r.top >= 0 && r.bottom <= innerHeight; }, old);
    ok('the address of a note that is over opens it', (await row(b, old).innerText()).includes('河马住在动物园'));
  });
  await tale('a long line', async (own) => {
    const ids = await leaves(...Array.from({ length: 18 }, (_, i) => '第 ' + i + ' 件')), a = await own({ hash: '#/notes' });
    ok('a long line: every title is in reach in newest order', await order(a) === ids.slice().reverse().join(), await order(a));
    ok('a long line: only one conversation is mounted', await a.locator('#notes [data-note]').count() === 1);
    await select(a, ids[0]);
    ok('a long line: the oldest has its own address', new URL(a.url()).pathname === '/notes/' + ids[0]);
    const b = await own({ hash: '#/notes/' + ids[0] });
    ok('a long line: its original link still opens it', await row(b, ids[0]).isVisible());
  });
  for (const typing of [false, true]) await tale('he reads while we write on every note, typing ' + typing, async (own) => {
    const ids = await leaves(...Array.from({ length: 16 }, (_, i) => '问题 ' + i)), a = await own();
    const was = await order(a), one = ids[5], top = () => entry(a, one).evaluate((n) => n.getBoundingClientRect().top);
    await select(a, one);
    if (typing) await row(a, one).locator('textarea').fill('刚才还在写');
    const before = await top();
    for (const id of ids.slice(-4)) await lane(id, 'doing', '刚写的。'.repeat(30));
    await read(a);
    await a.locator('#mail-refresh').waitFor();
    ok('he reads while we write: every row stays at the same height and in its place', await order(a) === was && Math.abs(await top() - before) < 1);
    if (typing) ok('he reads while we write: the cursor and draft stay', await a.evaluate(() => document.activeElement.value === '刚才还在写'));
    await lane(ids[0], 'asking', '要哪一种？');
    await read(a);
    await a.waitForFunction((i) => document.querySelector('#mail-list a[data-id="' + i + '"]').innerText.includes('要哪一种'), ids[0]);
    ok('he reads while we write: an incoming question never moves the list', await order(a) === was && Math.abs(await top() - before) < 1);
    await a.locator('#mail-refresh').click();
    ok('he reads while we write: refresh brings the new question to the front', (await order(a)).split(',')[0] === String(ids[0]));
  });
  await tale('a mailbox distinguishes a reply he wrote from incoming mail', async (own) => {
    const [id] = await leaves('已经选过的事还要不要再看一遍才算结束呢');
    await lane(id, 'asking', '还要继续吗？');
    const a = await own({ viewport: { width: 1024, height: 720 }, hash: '#/notes' });
    const news = a.locator('#mail-refresh');
    ok('a shortened subject ends with an ellipsis', (await entry(a, id).locator('.mail-subject').textContent()).endsWith('…'));
    const gap = await entry(a, id).evaluate((r) =>
      r.querySelector('time').getBoundingClientRect().left - r.querySelector('.mail-subject').getBoundingClientRect().right);
    ok('a subject can use all of the first line before the time', gap <= 10, gap);
    await select(a, id);
    await row(a, id).locator('textarea').fill('继续吧。');
    await look();
    await row(a, id).locator('.slot textarea').press('Meta+Enter');
    await has(a, id, '✓ 已记下');
    await read(a);
    ok('his own reply does not announce new mail', !await news.isVisible());
    if (await news.isVisible()) await news.click();
    await a.locator('#notes a[href="/notes/new"]').click();
    await box(a).fill('再买两卷胶带');
    await look();
    await box(a).press('Meta+Enter');
    await pile(a).locator('.good').waitFor();
    await read(a);
    ok('his new note does not announce new mail', !await news.isVisible());
  });
  await tale('what waits for him stands first when he opens the page', async (own) => {
    const [old, fresh, done, card, words] = await leaves('旧的', '新的', '做好了', '选择', '急吗'), c = ask();
    await lane(words, 'asking', '急着要吗？');
    await lane(card, 'asking', '选一台。', '--card', c.id);
    await lane(done, 'done', '有结果了。');
    await lane(old, 'doing', '旧事有了进展。');
    const a = await own({ hash: '#/notes' });
    ok('what waits: one section for both kinds, latest activity first', await order(a) === [card, words, done, old, fresh].join(), await order(a));
    const result = a.locator('[data-group="results"]');
    ok('the number on Notes names the results awaiting OK', await result.isVisible() &&
      await result.locator('.px').textContent() === '1' && await result.locator('a[data-id="' + done + '"]').count() === 1 &&
      /备忘\s*1$/.test((await a.locator('#tabs a[href="#/notes"]').innerText()).trim()));
    const count = () => a.locator('[data-group="wait"] .px').textContent();
    ok('what waits: only a card and a question', await count() === '2');
    await elsewhere({ do: 'reply', note: words, text: '不急。' });
    await read(a);
    await a.waitForFunction(() => document.querySelector('[data-group="wait"] .px')?.textContent === '1');
    ok('what waits: his words end one request', await count() === '1');
    withdraw(c.id);
    await read(a);
    await has(a, card, '不用选了');
    ok('a question withdrawn by the lane announces a change', await a.locator('#mail-refresh').isVisible());
    ok('what waits: a closed card has no button or pending question', await count() === '0' && !await row(a, card).locator('[data-act="card"]').count());
    await a.locator('#tabs a[href="#/doing"]').click();
    await a.locator('#tabs a[href="#/notes"]').click();
    await a.locator('#mail-list').waitFor();
    ok('what waits: opening the page again sorts each group once', (await order(a)).split(',').slice(0, 2).join() === [done, words].join(), await order(a));
  });
  await tale('the word at the right of a row', async (own) => {
    const [one, two, three] = await leaves('一句很长的话。'.repeat(80), '两句', '三句');
    await lane(two, 'doing', '在办了');
    await lane(three, 'asking', '在哪儿？');
    for (const size of [DESK, PHONE]) {
      const a = await own({ ...size, hash: '#/notes' });
      const marks = await a.locator('#mail-list a[data-id]').evaluateAll((nodes) => nodes.map((n) => {
        const r = n.getBoundingClientRect(), state = n.querySelector('.mail-state').getBoundingClientRect();
        return { height: r.height, inset: r.right - state.right, width: state.width };
      }));
      ok('all states: two lines, a 44 px target and the same right edge', marks.length === 3 && marks.every((m) => m.height >= 44 && m.height <= 76 && m.width && m.inset === marks[0].inset), JSON.stringify(marks));
      await select(a, one);
      const first = button(a, one, '不用做了');
      const hit = await first.evaluate(reach), rect = await first.boundingBox();
      ok('a quiet row: the action has a full target', rect.height >= 44 && hit >= 43.5, JSON.stringify({ hit, rect }));
      const was = await first.boundingBox();
      await lane(two, 'asking', '几点？');
      await read(a);
      await a.waitForFunction((id) => document.querySelector('#mail-list a[data-id="' + id + '"]').textContent.includes('几点'), two);
      ok('a quiet row: another question does not move his action', Math.abs((await first.boundingBox()).y - was.y) < 1);
    }
  });
  await tale('parts far down', async (own) => {
    const ids = await leaves(...Array.from({ length: 14 }, (_, i) => '第 ' + i + ' 件，还有一件')), a = await own();
    const id = ids[0];
    await select(a, id);
    splits(id, '第 0 件', '还有一件');
    const parts = (await disk()).find((x) => x.id === id).into;
    await read(a);
    await entry(a, parts[1]).waitFor();
    ok('parts far down: both parts have rows, and the original stays open', parts.length === 2 && await entry(a, parts[0]).isVisible() && await row(a, id).isVisible());
    await row(a, id).getByRole('link', { name: '#' + parts[0], exact: true }).click();
    ok('a part points back to its original', await row(a, parts[0]).getByRole('link', { name: '#' + id, exact: true }).isVisible());
  });
  await tale('a note ends under his eyes, with a result', async (own) => {
    const [other, id] = await leaves('另外一件', '看看电话费');
    await lane(id, 'done', '对过了。');
    const a = await own(PHONE);
    await row(a, id).locator('textarea').fill('还在看');
    const top = await row(a, id).boundingBox();
    await does(id, 'ok');
    await read(a);
    await has(a, id, '知道了');
    ok('a note ends under his eyes: the conversation stays open', (await row(a, id).boundingBox()).y === top.y && await row(a, id).locator('textarea').inputValue() === '还在看');
    await a.locator('.mail-back').tap();
    ok('a note ends under his eyes: it goes into Finished when he leaves it', await entry(a, other).isVisible() && !await entry(a, id).count());
    await fold(a).locator('button').tap();
    ok('a note ends under his eyes: it is still in reach', await entry(a, id).isVisible());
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
    await select(a, id);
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
    ok('from another part: 记一条 leads to the box, and the cursor is in it', await a.evaluate(() => location.pathname === '/notes/new' && document.activeElement?.id === 'note-new' && scrollY === 0));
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
    await a.keyboard.press('Escape');
    ok('keyboard only: to a note', await to('#mail-list a[data-id="' + one + '"]'));
    await a.keyboard.press('Enter');
    ok('keyboard only: into its box', await to('#note-say-' + one));
    await a.keyboard.type('多说一句');
    ok('keyboard only: send it', await to(`#notes [data-note="${one}"] .slot .btn`));
    await a.keyboard.press('Enter');
    await has(a, one, '✓ 已记下');
    await sleep(100);
    ok('keyboard only: the reply box keeps the keyboard', await a.evaluate((i) => document.activeElement.id === 'note-say-' + i, one));
    await a.keyboard.press('Escape');
    await a.keyboard.press('ArrowUp');
    await a.keyboard.press('Enter');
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
    await row(a, id).locator('textarea').click();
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
    const a = await own({ ...PHONE, width: 320, height: 568, hash: 'notes/new' });
    await several(a, '一\n二');
    for (const hash of ['#/notes', 'notes/' + id, 'notes/' + other, '#/']) {
      await a.goto(url + hash);
      await a.waitForSelector(hash === '#/' ? '#cards [data-card]' : hash === '#/notes' ? '#mail-list' : '#notes .note');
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
        await entry(a, ids.asking).waitFor();
        await a.evaluate(() => document.fonts.ready.then(() => true));
        const file = path.join(shots, `notes-${name}-${colorScheme}`);
        await a.screenshot({ path: `${file}-fold.png` });
        await fold(a).locator('button').click();
        await select(a, ids.asking);
        await row(a, ids.asking).locator('textarea').click();
        await a.screenshot({ path: `${file}.png`, fullPage: true });
        await a.evaluate(`window.reach = ${reach}`);
        const m = await a.evaluate(() => {
          const seen = (n) => n.getClientRects().length && !n.closest('.sr,.skip');
          for (const d of document.querySelectorAll('details')) d.open = true;
          const small = [...document.querySelectorAll('.view:not([hidden]) :is(button,a,summary,textarea,input)')].filter(seen).filter((n) => n.getBoundingClientRect().height < 43.5 && window.reach(n) < 43.5).map((n) => `${n.tagName} ${n.textContent.slice(0, 20)} ${n.getBoundingClientRect().height}`);
          const out = [...document.querySelectorAll('.page *')].filter(seen).filter((n) => n.getBoundingClientRect().right > innerWidth + 0.5).map((n) => n.className || n.tagName);
          return { small, out, wide: document.documentElement.scrollWidth > innerWidth, primary: [...document.querySelectorAll('.view:not([hidden]) .btn.primary')].filter(seen).length, sizes: [...new Set([...document.querySelectorAll('.view:not([hidden]) *')].filter(seen).filter((n) => [...n.childNodes].some((t) => t.nodeType === 3 && t.data.trim())).map((n) => getComputedStyle(n).fontSize))] };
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
