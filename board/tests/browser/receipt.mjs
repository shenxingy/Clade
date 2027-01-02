// A real saved click and a separate comment. Both receipts must survive a new visit.
import { randomUUID } from 'node:crypto';
import { join } from 'node:path';
import { bench } from './bench.mjs';

const { as, url, open, ok, look, pick, read, shots, PHONE, finish, answers } = await bench('receipt.mjs', 18996);
try {
  const phone = await open({ ...PHONE, height: 844 });
  await look();
  await pick(phone, 'demo-post', 'yes').click();
  await phone.waitForSelector('#cards .saved');
  await read(phone);
  await phone.waitForSelector('#cards .saved .receipt');
  const response = await fetch(url + 'api/say', {
    method: 'POST', headers: { ...as('kim'), Origin: new URL(url).origin, 'Content-Type': 'application/json' },
    body: JSON.stringify({ card: 'demo-long', choice: null, rev: 1, seen: 0, text: '先看一看草稿。', request_id: randomUUID() }),
  });
  ok('a comment saves', response.ok);
  const state = await (await fetch(url + 'api/state', { headers: as('kim') })).json();
  for (const size of [{ ...PHONE, height: 844 }, { width: 1280, height: 900 }]) {
    const page = await open(size);
    for (const [where, id] of [['cards', 'demo-long'], ['decided', 'demo-post']]) {
      const receipt = page.locator('#' + where + ' [data-card="' + id + '"] .receipt');
      const sent = state[where].find((c) => c.id === id).receipt;
      ok('log recipient and time on ' + id, sent.via === 'log' && (await receipt.innerText()).includes(sent.to) && /\d\d:\d\d/.test(await receipt.innerText()));
      if (where === 'decided') {
        await receipt.evaluate((el) => el.scrollIntoView({ block: 'center' }));
        ok('the receipt fits', await receipt.evaluate((el) => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().width > 0));
        await page.screenshot({ path: join(shots, 'receipt-' + size.width + '.png') });
      }
    }
  }
  const later = await fetch(url + 'api/say', {
    method: 'POST', headers: { ...as('kim'), Origin: new URL(url).origin, 'Content-Type': 'application/json' },
    body: JSON.stringify({ card: 'demo-post', choice: null, rev: 1, seen: 0, text: '先等等。', request_id: randomUUID() }),
  });
  ok('new words after the click save', later.ok);
  const page = await open(PHONE), row = page.locator('#decided [data-card="demo-post"]');
  const events = () => answers().filter((e) => e.card === 'demo-post');
  const change = row.locator('[data-act="change"]'), same = row.locator('[data-choice="yes"]');
  ok('later words leave the answer standing', !(await row.innerText()).includes('重新选择') && events().length === 2);
  let posts = 0;
  page.on('request', (request) => { if (request.url().endsWith('/api/say')) posts++; });
  for (const choice of ['yes', 'no']) {
    await look();
    await change.click();
    await look();
    ok('no extra confirmation', !(await same.innerText()).includes('再选一次'));
    await row.locator('[data-choice="' + choice + '"]').click();
    await same.waitFor({ state: 'hidden' });
    if (choice === 'yes') ok('the standing answer is not repeated', posts === 0 && events().length === 2);
    else {
      await read(page);
      ok('the owner can still change the answer', posts === 1 && events().length === 3 && events().at(-1).choice === 'no');
    }
  }
  await finish();
} catch (error) { await finish(error); }
