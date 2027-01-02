// Real service, isolated notes. The last check times opening an already downloaded thread.
import { stories } from './stories.mjs';
const { ask, withdraw, elsewhere, seed, board, ok, as, url, read, look, screen, open, counted, PHONE, finish } = await stories('mailbox.mjs', 18993);
const state = async () => (await (await fetch(url + 'api/state', { headers: { ...as('kim'), Connection: 'close' } })).json());
const say = async (id, to, ...text) => {
  const item = JSON.parse(board('note', 'show', String(id), '--json'));
  board('note', 'say', String(id), '--read', String(item.last), '--state', to, '--lane', 'demo', ...text);
};
const link = (p, id) => p.locator('#mail-list a[data-id="' + id + '"]');
const order = (p, group) => p.locator('#mail-list [data-group="' + group + '"] a[data-id]').evaluateAll((rows) => rows.map((a) => Number(a.dataset.id)));
const box = (p) => p.locator('#notes [data-note] textarea');
try {
  const card = ask(), ids = JSON.parse(seed('notes', card.id));
  await say(ids.choose, 'asking', '等你点一下卡片。', '--card', card.id, '--link', 'https://example.org/', '--label', '请点确认');
  const start = await open({ ...PHONE, hash: '#/' });
  const question = start.locator('#toc a[href="/notes/' + ids.asking + '"]');
  await question.waitFor();
  await look();
  await question.tap();
  await start.locator('#notes [data-note="' + ids.asking + '"] textarea').waitFor();
  ok('the start page takes a waiting question to its own address', start.url() === url + 'notes/' + ids.asking);
  await start.goBack();
  await question.waitFor();
  ok('Back returns to the questions', await start.locator('#asks').isVisible());
  await start.context().close();
  const p = await screen({ hash: '#/notes' });
  ok('a single conversation', await p.locator('#notes [data-note]').count() === 1);
  ok('latest question first', (await order(p, 'wait'))[0] === ids.choose);
  ok('search is always available', await p.locator('#note-find').isVisible());
  ok('only the newest part of that conversation is expanded', await p.locator('#notes .talk:visible').count() === 1);
  const go = async (id) => { await link(p, id).click(); await box(p).waitFor(); };
  await go(ids.choose);
  ok('desktop selection is ready for typing a reply', await box(p).evaluate((a) => a === document.activeElement));
  ok('open card has a way to choose', await p.locator('#notes [data-act="card"]').isVisible());
  await elsewhere(card.id, 'yes');
  await read(p);
  await p.waitForFunction(() => document.querySelector('#notes [data-note]')?.innerText.includes('你已选：'));
  const words = await p.locator('#notes [data-note]').innerText();
  ok('a past request cannot look like a new one', !words.includes('等你点') && !words.includes('请点确认') && /你已选：.+\d\d:\d\d/.test(words) && !await p.locator('#notes [data-act="card"]').count(), words);
  ok('an answered card stops waiting', !(await order(p, 'wait')).includes(ids.choose));
  const before = (await order(p, 'active')).join();
  await say(ids.doing, 'doing', '新消息在这里。', '--title', '这个周末要不要给花园浇水');
  await read(p);
  await link(p, ids.doing).getByText('这个周末要不要给花园浇水').waitFor();
  ok('new message marks its row without sorting', (await order(p, 'active')).join() === before && await link(p, ids.doing).evaluate((a) => a.classList.contains('unread')));
  await p.locator('#mail-refresh').click();
  ok('old conversation with the newest message comes first', (await order(p, 'active'))[0] === ids.doing);
  await go(ids.doing);
  await box(p).fill('草稿仍在');
  await go(ids.asking);
  await box(p).fill('另一份');
  await p.goBack();
  ok('back returns to the draft', new URL(p.url()).pathname === '/notes/' + ids.doing && await box(p).inputValue() === '草稿仍在');
  await box(p).press('Escape');
  await p.locator('#note-find').fill('三个旧账号');
  ok('search inside finished conversations', await link(p, ids.closed).isVisible() && await p.locator('#mail-list a[data-id]:visible').count() === 1);
  await p.locator('#note-find').press('ArrowDown');
  await p.keyboard.press('Enter');
  await p.waitForURL(url + 'notes/' + ids.closed);
  await p.reload();
  await box(p).waitFor();
  ok('deep link survives reload', await p.locator('#notes [data-note="' + ids.closed + '"]').isVisible());
  await go(ids.asking);
  await look();
  await p.deaf(true);
  p.how = 'lost';
  await box(p).press('Meta+Enter');
  await p.locator('#notes .slot button.retry').waitFor();
  p.how = 'ok';
  counted.news = true; // the offline banner moved the retry button
  await look();
  await p.locator('#notes .slot button.retry').click();
  await p.waitForFunction(() => !document.querySelector('#notes .slot textarea').value);
  await p.deaf(false);
  const item = (await state()).notes.items.find((x) => x.id === ids.asking);
  ok('weak line uses one id and saves one reply', p.sent.length === 2 && p.sent[0].request_id === p.sent[1].request_id && item.thread.filter((e) => e.text === '另一份').length === 1);
  const phone = await open({ ...PHONE, hash: '#/notes' });
  ok('phone opens to list only', await phone.locator('#mail-list').isVisible() && !await box(phone).isVisible());
  const rowY = async () => (await link(phone, ids.doing).boundingBox()).y;
  const top = await rowY();
  await say(ids.doing, 'doing', '刚才问过了。');
  await read(phone);
  await phone.locator('#mail-refresh').waitFor();
  ok('news leaves the phone row at the same height', Math.abs(await rowY() - top) < 1, [top, await rowY()]);
  const scroll = () => phone.locator('#mail-list').evaluate((n) => n.scrollTop);
  await phone.locator('#mail-list').evaluate((n) => { n.scrollTop = n.scrollHeight; });
  const last = phone.locator('#mail-list a[data-id]:visible').last(), y = await scroll();
  await last.tap();
  await box(phone).waitFor();
  ok('phone shows thread alone and the reply button fits', !await phone.locator('#mail-list').isVisible() && await phone.locator('#notes .slot .send').evaluate((n) => n.getBoundingClientRect().bottom <= innerHeight));
  ok('opening a conversation on a phone leaves the keyboard down', !await box(phone).evaluate((a) => a === document.activeElement));
  await phone.goBack();
  await phone.locator('#mail-list').waitFor();
  ok('back keeps list position', y > 0 && Math.abs(await scroll() - y) < 2, [y, await scroll()]);
  // A result can arrive under his pointer. Even the other rows must stay put until he sorts.
  const spots = (page) => page.locator('#mail-list a[data-id]').evaluateAll((rows) =>
    rows.map((a) => [a.dataset.id, a.closest('section').dataset.group, a.getBoundingClientRect().top]));
  // Finish the retry scenario first. Its offline banner changes the entire viewport.
  await read(p);
  await p.locator('#offline').waitFor({ state: 'hidden' });
  await link(p, ids.doing).getByText('刚才问过了。', { exact: false }).waitFor();
  const previous = new Map([[p, await spots(p)], [phone, await spots(phone)]]);
  await say(ids.told, 'done', '日程已经排好了。');
  await say(ids.talked, 'kept', '记在周报里。');
  for (const [page, before] of previous) {
    await read(page);
    await link(page, ids.talked).getByText('有结果了').waitFor();
    const device = page === p ? 'desktop' : 'phone';
    const after = await spots(page), unread = await link(page, ids.told).evaluate((a) => a.classList.contains('unread'));
    ok(device + ' incoming results mark the rows without moving any of them',
      JSON.stringify(after) === JSON.stringify(before) && unread && await page.locator('#mail-refresh').isVisible(),
      JSON.stringify({ before, after, unread }));
    await page.locator('#mail-refresh').click();
    const results = await order(page, 'results');
    ok(device + ' explicit refresh moves both results into their section', results[0] === ids.talked && results[1] === ids.told);
  }
  // A session can resume work or ask a follow-up on a result before it is acknowledged.
  const shown = new Map([[p, await spots(p)], [phone, await spots(phone)]]);
  await say(ids.told, 'doing', '日程还要改一次。');
  await say(ids.talked, 'asking', '周报需要加上周五吗？');
  for (const [page, before] of shown) {
    await read(page);
    await link(page, ids.talked).getByText('周报需要加上周五吗？', { exact: false }).waitFor();
    const device = page === p ? 'desktop' : 'phone';
    const after = await spots(page), unread = await link(page, ids.told).evaluate((a) => a.classList.contains('unread'));
    ok(device + ' follow-ups on results leave every row in place',
      JSON.stringify(after) === JSON.stringify(before) && unread && await page.locator('#mail-refresh').isVisible(),
      JSON.stringify({ before, after, unread }));
    await page.locator('#mail-refresh').click();
    ok(device + ' refreshing puts follow-ups in their new sections',
      (await order(page, 'wait'))[0] === ids.talked && (await order(page, 'active'))[0] === ids.told);
  }
  // The old service also accepted a plain reminder *after* the decision.
  const closed = ask();
  await say(ids.read, 'asking', '请点卡片。', '--card', closed.id);
  withdraw(closed.id);
  const history = await state(), chosen = history.notes.items.find((x) => x.id === ids.choose);
  const reminder = { ...chosen.thread.at(-1), id: chosen.last + 100, at: chosen.picks.at(-1).at + 1 };
  chosen.thread.push(reminder);
  chosen.last = reminder.id;
  chosen.say = reminder;
  await phone.route('**/api/state', (r) => r.fulfill({ json: history }));
  await phone.reload();
  await link(phone, ids.read).waitFor();
  ok('a late reminder in the list shows the choice', (await link(phone, ids.choose).innerText()).includes('你已选：' + chosen.picks.at(-1).label));
  await link(phone, ids.read).tap();
  const gone = await phone.locator('#notes [data-note]').innerText();
  ok('a closed unanswered card needs no click', gone.includes('不用选了') && !gone.includes('请点') && !await phone.locator('#notes [data-act="card"]').count());
  const big = await state(), original = big.notes.items.find((x) => x.id === ids.doing);
  big.notes.items = Array.from({ length: 200 }, (_, i) => {
    const at = original.at - (200 - i) * 60;
    const thread = Array.from({ length: 60 }, (_, j) => ({
      ...original.thread.at(-1), id: 10000 + i * 60 + j, at: at + j + 1, text: '第 ' + j + ' 句话',
    }));
    return { ...original, id: 1000 + i, title: '第 ' + i + ' 条', at, since: thread[0].at, thread, last: thread.at(-1).id, say: thread.at(-1) };
  });
  big.notes.count = 0;
  await p.route('**/api/state', (r) => r.fulfill({ json: big }));
  await p.goto(url + '#/notes');
  await link(p, 1001).waitFor();
  const ms = await p.evaluate(async () => {
    await document.fonts.ready;
    const start = performance.now();
    document.querySelector('#mail-list [data-id="1001"]').click();
    await new Promise(requestAnimationFrame);
    const last = document.querySelector('#notes [data-note="1001"] .talk > .ours:last-child');
    return last?.innerText.includes('第 59 句话') && last.getBoundingClientRect().height ? performance.now() - start : -1;
  });
  console.log('200 × 60, thread open in ms', ms);
  ok('200 conversations, 60 messages each, under 100 ms', ms > 0 && ms < 100);
  ok('no script errors', !counted.problems.length, counted.problems.join(' | '));
  await finish();
} catch (e) { if (e.cause) console.error(e.cause); await finish(e); }
