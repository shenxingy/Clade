// The real work tab, real saves, and two tasks assigned to the same session.
import { randomUUID } from 'node:crypto';
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { bench } from './bench.mjs';

mkdirSync(process.argv[2], { recursive: true });
process.env.HOME = mkdtempSync(join(process.argv[2], 'home-'));
const { as, board, open, ok, url, PHONE, finish } = await bench('work.mjs', 18995);
try {
  const sent = { do: 'add', request_id: randomUUID(), items: ['核对账单', '导出上月订单', '补齐库存'] };
  for (let i = 0; i < 2; i++) {
    const response = await fetch(url + 'api/note', {
      method: 'POST', headers: { ...as('kim'), Origin: new URL(url).origin, 'Content-Type': 'application/json' },
      body: JSON.stringify(sent),
    });
    ok('the note pile is saved', response.ok);
  }
  for (const [id, stage, words] of [['1', 'doing', '核对快递费用。'], ['2', 'asking', '要哪种格式？']]) {
    const item = JSON.parse(board('note', 'show', id, '--json'));
    board('note', 'say', id, '--read', String(item.last), '--state', stage, '--lane', 'bill', words);
  }
  const inbox = join(process.env.HOME, '.local/state/clade/orchestration');
  mkdirSync(inbox, { recursive: true, mode: 0o700 });
  writeFileSync(join(inbox, 'messages.jsonl'), JSON.stringify({
    type: 'agent_message', kind_source: 'declared', message_id: randomUUID(), from: 'bill', to: 'lead',
    project: 'board', task: 'note-1', kind: 'result', private: false, step: 'checking', timestamp: new Date().toISOString(),
  }) + '\n', { mode: 0o600 });
  for (const size of [PHONE, { width: 1440, height: 900 }]) {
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
    for (const label of ['窗口 · 在做', '进行中']) {
      const menu = page.locator('#contents [aria-expanded]');
      if (await menu.isVisible()) await menu.click();
      await page.locator('#contents li button').filter({ hasText: label }).click();
      ok('the section receives focus: ' + label, await page.evaluate(() => document.activeElement.dataset.section) === label);
    }
    await list.locator('[data-task="2"] > a').click();
    await page.locator('#notes [data-note="2"] textarea').waitFor();
    ok('the task opens its own thread', page.url() === url + 'notes/2');
    await page.context().close();
  }
  const newest = JSON.parse(board('note', 'show', '1', '--json'));
  board('note', 'say', '1', '--read', String(newest.last), '--state', 'done', '--lane', 'bill', '已核对。');
  const result = await open({ hash: '#/doing' });
  const finished = result.locator('#doing [data-task="1"]');
  ok('done asks for no confirmation and does not imply a release', (await finished.innerText()).includes('做完了')
    && !(await finished.innerText()).includes('等你确认') && !await finished.locator('.step').count());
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
  await finish();
} catch (e) { await finish(e); }
