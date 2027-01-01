// What the page checks share: a new folder with made-up content, the real service on it, a
// browser, and the count of what went wrong. The service it started is stopped at the end.
import { spawn, execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const PROOF = 'browser-check-'.repeat(4);

export async function bench(name, usual) {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
  if (!process.argv[2] || !process.env.PLAYWRIGHT_CORE) { console.error(`usage: PLAYWRIGHT_CORE=... node ${name} SCRATCH [PORT]`); process.exit(2); }
  const scratch = path.resolve(process.argv[2]), port = Number(process.argv[3] || usual);
  const engine = process.env.ENGINE || 'chromium';
  const browsers = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE);
  const url = `http://localhost:${port}/`, extra = process.env.EXTRA || ''; // a package beside the board, with its own parts and its own made-up content
  const shots = path.join(scratch, 'shots');
  mkdirSync(shots, { recursive: true });
  const run = mkdtempSync(path.join(scratch, 'run-'));
  mkdirSync(path.join(run, 'shared'));
  writeFileSync(path.join(run, 'proof'), PROOF, { mode: 0o600 });
  writeFileSync(path.join(run, 'shared/log.md'), '# made-up log\n');
  const clean = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith('BOARD_'))); // no setting of whoever runs it
  const env = { ...clean, PYTHONPATH: root, BOARD_LANGUAGE: process.env.BOARD_LANGUAGE || 'zh', BOARD_EXTRA: extra, BOARD_DATA: `${run}/data`, BOARD_LOG: `${run}/shared/log.md`, BOARD_PORT: String(port), BOARD_OWNER: 'kim', BOARD_READERS: 'lee sam pat', BOARD_TIME_ZONE: 'America/Los_Angeles', BOARD_PATROL: `${run}/none`, BOARD_PROXY_PROOF_FILE: `${run}/proof`, BOARD_ORIGIN: url.slice(0, -1) };
  const seed = (...args) => execFileSync('python3', [path.join(root, 'board/tests/browser', process.env.BOARD_SEED || 'seed.py'), ...args], { env, cwd: run }).toString();
  seed();
  const more = path.join(root, extra, 'tests/browser/seed.py');
  if (extra && existsSync(more)) execFileSync('python3', [more], { env, cwd: run });
  const service = spawn('python3', ['-m', 'board', 'serve'], { env, cwd: root, stdio: ['ignore', 'ignore', 'inherit'] });
  const as = (login) => ({ 'X-Board-Proxy-Proof': PROOF, 'X-Board-Login': login });

  let failed = 0, over = false;
  // Another service on this port would answer instead, and its pages would click in this one's questions.
  service.once('exit', (code) => { if (!over) { console.log(`FAIL the service has stopped by itself (${code}); is port ${port} in use?`); process.exit(1); } });
  const counted = { problems: [], styles: 0, pictures: 0, news: false, browser: null };
  const ok = (what, good, more = '') => { if (!good) failed += 1; console.log(`${good ? 'ok  ' : 'FAIL'} ${what}${good ? '' : ` ${more}`}`); };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const pages = () => counted.browser.contexts().flatMap((c) => c.pages());
  /** How high the place is that a finger hits at a thing, and what else that is pressed lies under it. Runs in the page. */
  const reach = (n) => {
    n.scrollIntoView({ block: 'center' });
    const r = n.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, hit = (d) => n.contains(document.elementFromPoint(x, y + d));
    let up = 0, down = 0;
    while (up < 60 && hit(-up - 0.5)) up += 0.5;
    while (down < 60 && hit(down + 0.5)) down += 0.5;
    return up + down;
  };
  /** As long as a person needs to look: until the buttons of every open page have stood still for 0.65 s, or
      for 3.1 s when the page has read something since the last look, because then he reads it too. The page takes no
      press on a button for 0.6 s after his own press has moved it, nor for 3 s after a reading has. */
  const look = async () => {
    const still = counted.news ? 3100 : 650;
    counted.news = false;
    await Promise.all(pages().map((page) => page.evaluate((ms) => new Promise((done) => {
    const from = performance.now(), at = () => [...document.querySelectorAll(':is([data-card], [data-note]) button')].map((b) => Math.round(b.getBoundingClientRect().top)).join();
    let last = at(), since = from;
    const timer = setInterval(() => {
      const now = performance.now(), here = at();
      if (here !== last) { last = here; since = now; }
      if (now - since > ms || now - from > 6000) { clearInterval(timer); done(); }
    }, 25);
    }), still)));
  };
  const board = (...args) => execFileSync('python3', ['-m', 'board', ...args], { env, cwd: root }).toString();
  /** The page reads now, not in twenty seconds. */
  const read = (page) => { counted.news = true; return page.evaluate(() => dispatchEvent(new Event('focus'))); };
  const answers = () => JSON.parse(board('answers', '--since', '10m', '--json')).filter((a) => a.source === 'board');
  const finish = async (e) => {
    if (e) { failed += 1; console.log('FAIL', e.stack); }
    await counted.browser?.close();
    over = true;
    service.kill();
    console.log(failed ? `${failed} failed` : 'all passed');
    process.exit(failed ? 1 : 0);
  };
  try {
    for (let i = 0; ; i += 1) {
      try { if ((await fetch(`${url}healthz`)).ok) break; } catch { /* not up yet */ }
      if (i > 50 || service.exitCode !== null) throw new Error('the service did not start');
      await sleep(100);
    }
    counted.browser = await browsers[engine].launch();
  } catch (e) { await finish(e); }

  /** A page of his; `context` puts it into the same browser profile as another page. */
  const open = async (o = {}) => {
    const { login = 'kim', width = 1440, height = 900, hash = '', context, ...rest } = o;
    const own = context || await counted.browser.newContext({ viewport: { width, height }, extraHTTPHeaders: as(login), ...rest });
    const page = await own.newPage();
    page.on('console', (m) => {
      if (m.type() !== 'error' || /Failed to load resource|net::ERR/.test(m.text())) return;
      if (/Refused to apply a stylesheet/.test(m.text())) counted.styles += 1; else counted.problems.push(m.text());
    });
    const picture = page.screenshot.bind(page);
    page.screenshot = (p) => { counted.pictures += 1; return picture(p); };
    page.setDefaultTimeout(10000);
    page.on('pageerror', (e) => counted.problems.push(e.message));
    await page.goto(url + hash);
    await page.waitForSelector('#rest span');
    return page;
  };
  const cardIn = (page, id) => page.locator(`#cards [data-card="${id}"]`);
  const pick = (page, id, choice) => cardIn(page, id).locator(`[data-choice="${choice}"]`);
  const PHONE = { width: 390, height: 710, hasTouch: true, isMobile: true, deviceScaleFactor: 2 };
  return { ok, sleep, look, reach, read, board, answers, seed, open, cardIn, pick, as, url, shots, run, engine, counted, PHONE, finish };
}
