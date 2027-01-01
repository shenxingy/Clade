// The first visit of somebody who has just started the board: an empty home, no setting but a free port, no proxy.
// `board open` prints the address; the page takes its code out of the address and keeps the key.
//   PLAYWRIGHT_CORE=... node board/tests/browser/door.mjs SCRATCH [PORT]
import { spawn, execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
if (!process.argv[2] || !process.env.PLAYWRIGHT_CORE) { console.error('usage: PLAYWRIGHT_CORE=... node door.mjs SCRATCH [PORT]'); process.exit(2); }
const scratch = path.resolve(process.argv[2]), port = Number(process.argv[3] || 18890), here = `http://127.0.0.1:${port}`;
const shots = path.join(scratch, 'shots');
mkdirSync(shots, { recursive: true });
const home = mkdtempSync(path.join(scratch, 'run-'));
const list = path.join(home, 'list.py');
const session = (name, state, more = {}) => ({ runtime: 'claude', account: 'a', name, id: name, state, since: 1767000000, detail: `detail-of-${name}`, last_words: `words-of-${name}`, where: '', ...more });
writeFileSync(list, `print(${JSON.stringify(JSON.stringify({ schema: 'clade.patrol/v1', not_measured: [], sessions: [
  session('shop-search', 'working', { where: 'shop:search' }), session('shop-emails', 'asks'), session('old-job', 'unknown', { detail: 'background session, done' }), session('labels', 'finished')] }))})\n`);
const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith('BOARD_')));
Object.assign(env, { HOME: home, PYTHONPATH: root, BOARD_PORT: String(port), BOARD_PATROL: list });
const board = (words, input) => execFileSync('python3', ['-m', 'board', ...words], { env, cwd: home, input }).toString();
const service = spawn('python3', ['-m', 'board', 'serve'], { env, cwd: home, stdio: ['ignore', 'ignore', 'inherit'] });

let failed = 0, over = false, browser = null;
service.once('exit', (code) => { if (!over) { console.log(`FAIL the service has stopped by itself (${code})`); process.exit(1); } });
const ok = (what, good, more = '') => { if (!good) failed += 1; console.log(`${good ? 'ok  ' : 'FAIL'} ${what}${good ? '' : ` ${more}`}`); };
try {
  for (let i = 0; i < 100; i += 1) { try { if ((await fetch(`${here}/healthz`)).ok) break; } catch { /* not yet */ } await new Promise((r) => setTimeout(r, 100)); }
  browser = await createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE)[process.env.ENGINE || 'chromium'].launch();
  const problems = [], asked = [];
  const visit = async (address, width = 1440) => {
    const page = await (await browser.newContext({ viewport: { width, height: 850 }, timezoneId: 'Asia/Tokyo' })).newPage();
    page.on('pageerror', (e) => problems.push(e.message));
    page.on('request', (r) => asked.push(r.url()));
    await page.goto(address);
    return page;
  };
  const says = (page, words) => page.waitForFunction((w) => document.body.innerText.includes(w), words, { timeout: 8000 }).then(() => true, () => false);

  const printed = board(['open']).trim(), code = printed.split('#code=')[1];
  ok('board open prints an address with a code', printed.startsWith(`${here}/#code=`) && code.length === 43, printed);
  const page = await visit(printed);
  ok('the first visit shows an empty board', await says(page, 'Nothing waits for you now.'), await page.innerText('body'));
  const key = readFileSync(path.join(home, '.local/share/clade-board/key'), 'utf8').trim();
  const seen = async (p) => JSON.stringify(await p.evaluate(() => [location.href, document.title, document.body.innerText, history.state, performance.getEntriesByType('resource').map((x) => x.name)]));
  ok('the address, the title and the page hold neither the code nor the key', !(await seen(page)).includes(key) && !(await seen(page)).includes(code) && page.url() === `${here}/`, page.url());
  ok('nor does any address that was asked for', !asked.some((u) => u.includes(key) || (u.includes(code) && u !== printed)), asked.join('\n'));
  await page.screenshot({ path: path.join(shots, 'door-1440-empty.png'), fullPage: true });
  await page.reload();
  ok('the browser is known from now on', await says(page, 'Nothing waits for you now.'));

  const stranger = await visit(here, 390);
  ok('a browser without the key is told what to do', await says(stranger, 'Run “board open” in a terminal'), await stranger.innerText('body'));
  await stranger.screenshot({ path: path.join(shots, 'door-390-no-key.png'), fullPage: true });
  const late = await visit(printed, 390);
  ok('a code that was used opens nothing', await says(late, 'was used before'), await late.innerText('body'));
  ok('and leaves the address too', late.url() === `${here}/`, late.url());
  await late.screenshot({ path: path.join(shots, 'door-390-used.png'), fullPage: true });
  await late.goto(board(['open']).trim());
  ok('a new code in the same tab opens the board', await says(late, 'Nothing waits for you now.'), await late.innerText('body'));
  await page.goto(printed);
  ok('an old address does no harm where the key is', await says(page, 'Nothing waits for you now.'), await page.innerText('body'));

  board(['card', 'add', '-'], board(['card', 'example']));
  await page.reload();
  await page.waitForSelector('[data-card] [data-choice]');
  await page.waitForTimeout(900);
  await page.screenshot({ path: path.join(shots, 'door-1440-card.png'), fullPage: true });
  await page.locator('[data-card] [data-choice]').first().click();
  ok('an answer is saved', await says(page, 'Saved at '), await page.innerText('body'));
  ok('and the assistant can read it', JSON.parse(board(['answers', '--json'])).length === 1);

  for (const width of [1440, 390]) {
    const doing = await visit(board(['open']).trim(), width);
    await says(doing, 'Nothing waits');
    await doing.goto(`${here}/#/doing`);
    ok(`${width}: the sessions stand under their names`, await says(doing, 'shop:search') && await says(doing, 'shop-emails asks something in its own window.'), await doing.innerText('body'));
    const text = await doing.innerText('body');
    ok(`${width}: nothing of what they said, and no job without a window that does nothing`, !/words-of|detail-of|old-job/.test(text), text);
    ok(`${width}: nothing is wider than the screen`, await doing.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await doing.screenshot({ path: path.join(shots, `door-${width}-doing.png`), fullPage: true });
  }
  ok('no script error', !problems.length, problems.join('\n'));
} catch (e) { failed += 1; console.log('FAIL', e.stack); }
await browser?.close();
over = true;
service.kill();
console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
