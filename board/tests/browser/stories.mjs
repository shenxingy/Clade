// What moves.mjs and still.mjs share: questions made on the spot, a page whose saves can fail, and
// stories. Each story has pages and questions of its own, so a red one does not stop the next.
// ONLY='a part of a name' runs those stories alone.
import { writeFileSync } from 'node:fs';
import path from 'node:path';
import { bench } from './bench.mjs';

const LIMIT = 24000; // for one story

export async function stories(name, port) {
  const b = await bench(name, port), { ok, sleep, board, answers, seed, open, as, url, run } = b;
  const words = JSON.parse(seed('a'));
  let n = 0, asked = [];
  const going = new Set(); // saves that have not reached the server yet
  /** A lane asks a question, or asks it again in other words. */
  const put = (card) => {
    const file = path.join(run, `${card.id}.json`);
    writeFileSync(file, JSON.stringify(card));
    board('card', 'add', file);
  };
  const ask = (more = {}) => {
    const card = { ...words, id: `m${n += 1}`, title: `示例：第 ${n} 个故事`, ...more };
    put(card);
    asked.push(card.id);
    return card;
  };
  const withdraw = (id) => board('card', 'close', id, '--why', 'not needed');
  const disk = (id) => answers().filter((a) => a.card === id).map((a) => (a.choice || '') + (a.text ? `:${a.text}` : '')).join(' | ');
  /** He answers on another screen: the request that a second page would send. Gives the answer's number. */
  const elsewhere = async (id, choice) => {
    const known = await (await fetch(`${url}api/state`, { headers: as('kim') })).json();
    const card = [...known.cards, ...known.decided].find((c) => c.id === id);
    const res = await fetch(`${url}api/say`, { method: 'POST', headers: { ...as('kim'), 'Content-Type': 'application/json', Origin: url.slice(0, -1) },
      body: JSON.stringify({ card: id, request_id: crypto.randomUUID(), choice, seen: card.answer?.id ?? 0, rev: card.rev }) });
    if (!res.ok) throw new Error(`elsewhere: ${res.status} ${await res.text()}`);
    return String((await res.json()).saved.id);
  };

  /** A page whose saves can be made to fail: ok | abort (it never arrives) | lost (saved, only the reply is lost) | a number (the reply takes so many ms). */
  const screen = async (o) => {
    const page = await open(o);
    page.setDefaultTimeout(8000); // "saved" waits for the disk, and on a busy machine that can take seconds
    await page.evaluate(() => document.fonts.ready.then(() => true)); // letters that come late move things too
    page.how = 'ok';
    page.sent = []; // every body that left the page, in order
    // A page that was closed meanwhile takes no reply: that is no fault of the story.
    await page.route(/\/api\/(say|note)$/, async (r) => {
      page.sent.push(r.request().postDataJSON());
      const how = page.how;
      if (how === 'ok') return r.continue();
      try {
        if (how === 'abort') return await r.abort();
        const sent = r.fetch();
        going.add(sent);
        const got = await sent.finally(() => going.delete(sent));
        if (how === 'lost') return await r.abort();
        await sleep(how);
        return await r.fulfill({ response: got });
      } catch (e) { if (!page.isClosed()) throw e; }
    });
    // One route that stays: taken away while a reading is on its way, it leaves that one hanging in WebKit.
    let deaf = null;
    page.deaf = async (yes) => {
      if (deaf === null) await page.route('**/api/state', (r) => (deaf ? r.abort() : r.continue()).catch(() => {}));
      deaf = yes;
    };
    page.card = (id) => page.locator(`[data-card="${id}"]`);
    page.line = (id) => page.locator(`#cards .saved[data-card="${id}"]`);
    page.row = (id) => page.locator(`#decided [data-card="${id}"]`);
    /** He has had it before his eyes for a second: only then does the page keep a question for him that is taken back. */
    page.sat = () => page.waitForFunction(() => performance.now() > 1300);
    page.has = (id, text) => page.waitForFunction(([i, t]) => [...document.querySelectorAll(`[data-card="${i}"]`)].some((e) => e.textContent.includes(t)), [id, text]);
    /** Where a thing stands in the window. */
    page.spot = (what) => what.evaluate((b) => { const r = b.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, top: r.top }; });
    return page;
  };

  /** One story; `own` opens a page that is closed after it. */
  const story = async (name, tell) => {
    if (!new RegExp(process.env.ONLY || '').test(name)) return;
    const pages = [];
    let bell;
    const late = new Promise((_, no) => { bell = setTimeout(() => no(new Error(`not over after ${LIMIT} ms`)), LIMIT); });
    try {
      await Promise.race([late, tell(async (o) => { const page = await screen(o); pages.push(page); return page; })]);
    } catch (e) { ok(`${name}: came to its end`, false, e.message.split('\n').slice(0, 2).join(' ')); }
    clearTimeout(bell);
    // A save still on its way would answer a question while it is being taken back below.
    await Promise.allSettled([...going]);
    // A reading may be on its way, and two tabs share one context: let go of all of them, then close.
    for (const page of pages) if (!page.isClosed()) await page.unrouteAll({ behavior: 'ignoreErrors' });
    for (const page of pages) await page.context().close();
    // The next one starts with an empty list; an answered question can not be taken back, and has left it.
    const left = (await (await fetch(`${url}api/state`, { headers: as('kim') })).json()).cards.map((c) => c.id);
    for (const id of asked.filter((i) => left.includes(i))) withdraw(id);
    asked = [];
  };
  for (const id of ['demo-post', 'demo-long', 'demo-mail']) withdraw(id);
  return { ...b, put, ask, withdraw, disk, elsewhere, screen, story };
}
