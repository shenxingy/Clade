// A real saved click and a separate comment. Both receipts must survive a new visit.
import { randomUUID } from 'node:crypto';
import { join } from 'node:path';
import { bench } from './bench.mjs';

const { as, url, open, ok, look, pick, read, shots, PHONE, finish } = await bench('receipt.mjs', 18996);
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
  await finish();
} catch (error) { await finish(error); }
