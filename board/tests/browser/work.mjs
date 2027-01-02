// The real work tab, real saves, and two tasks assigned to the same session.
import { randomUUID } from 'node:crypto';
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { bench } from './bench.mjs';

mkdirSync(process.argv[2], { recursive: true });
process.env.HOME = mkdtempSync(join(process.argv[2], 'home-'));
const { as, board, open, ok, read, url, shots, PHONE, finish } = await bench('work.mjs', 18995);
try {
  const sent = { do: 'add', request_id: randomUUID(), items: ['核对账单', '调整免运费门槛', '补齐库存。先查花盆。'] };
  for (let i = 0; i < 2; i++) {
    const response = await fetch(url + 'api/note', {
      method: 'POST', headers: { ...as('kim'), Origin: new URL(url).origin, 'Content-Type': 'application/json' },
      body: JSON.stringify(sent),
    });
    ok('the note pile is saved', response.ok);
  }
  for (const [id, stage, words] of [['1', 'doing', '核对快递费用。'], ['2', 'asking', '免运费门槛降到多少？']]) {
    const item = JSON.parse(board('note', 'show', id, '--json'));
    board('note', 'say', id, '--read', String(item.last), '--state', stage, '--lane', 'bill', words);
  }
  const inbox = join(process.env.HOME, '.local/state/clade/orchestration');
  mkdirSync(inbox, { recursive: true, mode: 0o700 });
  writeFileSync(join(inbox, 'messages.jsonl'), JSON.stringify({
    type: 'agent_message', kind_source: 'declared', message_id: randomUUID(), from: 'bill', to: 'lead',
    project: 'board', task: 'note-1', kind: 'result', private: false, step: 'checking', timestamp: new Date().toISOString(),
  }) + '\n', { mode: 0o600 });
  for (const size of [{ ...PHONE, height: 844 }, { width: 1280, height: 900 }]) {
    const page = await open({ ...size, hash: '#/doing' });
    const list = page.locator('#doing .list');
    const ids = await list.locator('[data-task]').evaluateAll((rows) => rows.map((x) => x.dataset.task));
    ok('a question first, then active work and the unclaimed note, once each', ids.join() === '2,1,3');
    ok('the assigned window remains available once', await list.locator('[data-k="assigned:bill"]').count() === 1);
    ok('the other windows follow the tasks', await list.evaluate((node) => {
      // An assigned session is nested inside its task, even with that fold shut.
      const rows = [...node.querySelectorAll(':scope > .block > .rows > .row')];
      const first = rows[3];
      return rows.length > 3 && rows.slice(0, 3).every((r) => r.dataset.task)
        && rows.slice(3).every((r) => !r.dataset.task) && first.classList.contains('stuck')
        && rows[2].getBoundingClientRect().bottom <= first.getBoundingClientRect().top;
    }));
    ok('one reported step, even with two tasks on the same session',
      (await list.locator('.step').allTextContents()).join() === '在检查');
    const dots = await page.locator('#doing .sum .dots').boundingBox(), first = await list.boundingBox();
    ok('the dots stand directly above the work list', dots.y + dots.height <= first.y && Math.abs(dots.x - first.x) < 2);
    ok('the list fits', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const receipt = await list.locator('[data-task="3"]').innerText();
    ok('first sentence, receipt and time', receipt.includes('补齐库存。') && !receipt.includes('花盆')
      && /刚收到，还没人接.*\d\d:\d\d/.test(receipt));
    ok('the assignment has a start', /bill负责.*\d\d:\d\d/.test(await list.locator('[data-task="1"]').innerText()));
    await page.screenshot({ path: join(shots, 'work-' + size.width + '.png'), scale: 'css' });
    for (const label of ['窗口 · 在做', '进行中']) {
      const menu = page.locator('#contents [aria-expanded]');
      if (await menu.isVisible()) await menu.click();
      await page.locator('#contents li button').filter({ hasText: label }).click();
      ok('the section receives focus: ' + label, await page.evaluate(() => document.activeElement.dataset.section) === label);
    }
    await list.locator('[data-task="2"] > a').click();
    await page.locator('#notes [data-note="2"] textarea').waitFor();
    ok('the task opens its own thread', page.url() === url + 'notes/2');
    await page.locator('#notes .mail-head a[href="#/doing"]').click();
    ok('the return link focuses the matching task', await list.locator('[data-task="2"] > a:focus').count() === 1);
    await page.context().close();
  }
  const newest = JSON.parse(board('note', 'show', '1', '--json'));
  board('note', 'say', '1', '--read', String(newest.last), '--state', 'done', '--lane', 'bill', '已核对。');
  const result = await open({ hash: '#/doing' });
  const finished = result.locator('#doing [data-task="1"]');
  ok('done asks for no confirmation and does not imply a release', (await finished.innerText()).includes('做完了')
    && !(await finished.innerText()).includes('等你确认') && !await finished.locator('.step').count());
  // No write and a 304: the two deadlines still change what the owner sees.
  await result.evaluate(() => {
    const real = Date.now.bind(Date), send = window.fetch.bind(window);
    Date.now = () => real() + 86401000;
    // Read the status delivered to the page. WebKit can report a different status to its inspector.
    window.fetch = async (...args) => {
      const response = await send(...args);
      if (response.url.includes('/api/state')) window.pollStatus = response.status;
      return response;
    };
  });
  await read(result);
  await result.locator('#doing [data-task="3"] .why').waitFor();
  const status = await result.evaluate(() => window.pollStatus);
  ok('the clock alone leaves the tag unchanged', status === 304, String(status));
  ok('the receipt is visibly overdue', (await result.locator('#doing [data-task="3"]').innerText()).includes('30 分钟'));
  ok('the day-old result has left the list', !await finished.count());
  await result.goto(url + 'notes/1');
  await result.locator('#notes [data-note="1"]').waitFor();
  ok('the original conversation still opens', (await result.locator('#notes [data-note="1"]').innerText()).includes('已核对'));
  await result.context().close();
  const odd = await open({ hash: '#/doing' });
  await odd.route('**/api/state*', async (route) => {
    const response = await route.fetch(), data = await response.json();
    data.lanes.body.lanes = [null];
    await route.fulfill({ response, json: data });
  });
  await odd.reload();
  await odd.locator('#doing [data-task="2"]').waitFor();
  ok('a broken session reading does not hide saved work', await odd.locator('#doing [data-task]').count() === 3);
  await odd.context().close();
  const other = await open({ login: 'lee', hash: '#/doing' });
  ok('a reader still has just the sessions', await other.locator('#doing .row').count() > 0 && !await other.locator('#doing [data-task]').count());
  await other.context().close();
  const writer = await open({ ...PHONE, hash: 'notes/new' });
  await writer.locator('#note-new').fill('看看花盆的运费。再查一遍。');
  const start = Date.now();
  await writer.locator('.pile .btn.primary').click();
  await writer.locator('#doing [data-task="4"]').waitFor({ state: 'attached' });
  console.log('Save press to task in the work tab (ms)', Date.now() - start);
  await writer.locator('#tabs a[href="#/doing"]').click();
  await writer.locator('#doing [data-task="4"]').waitFor();
  ok('the new task is ready without a reload', await writer.locator('#doing [data-task="4"]').isVisible());
  await writer.context().close();
  const fresh = JSON.parse(board('note', 'show', '4', '--json'));
  board('note', 'say', '4', '--read', String(fresh.last), '--state', 'asking', '--lane', 'bill', '--card', 'demo-post', '运费怎么算？');
  const linked = await open({ ...PHONE, hash: '#/doing' });
  await linked.locator('#doing [data-task="4"] a[href="#/"]').click();
  ok('the linked question opens at its own card', await linked.locator('#cards [data-card="demo-post"] :focus').count() === 1);
  await linked.context().close();
  const pile = await fetch(url + 'api/note', {
    method: 'POST', headers: { ...as('kim'), Origin: new URL(url).origin, 'Content-Type': 'application/json' },
    body: JSON.stringify({ do: 'add', request_id: randomUUID(), items: Array.from({ length: 9 }, (_, i) => '订单 ' + i) }),
  });
  const id = (await pile.json()).items.at(-1).id;
  const deep = await open({ ...PHONE, hash: 'notes/' + id });
  await deep.locator('#notes .mail-head a[href="#/doing"]').click();
  const target = deep.locator('#doing [data-task="' + id + '"] > a');
  ok('a task beyond the fold opens in sight', await target.evaluate((a) =>
    document.activeElement === a && a.getBoundingClientRect().top >= 0 && a.getBoundingClientRect().bottom < innerHeight));
  await deep.context().close();
  await finish();
} catch (e) { await finish(e); }
