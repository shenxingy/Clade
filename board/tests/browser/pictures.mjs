// The pictures of the README: the real page with made-up English content, at desktop and phone size.
//   PLAYWRIGHT_CORE=... node board/tests/browser/pictures.mjs SCRATCH [PORT]
// They land in SCRATCH/shots. Look at them, then copy them to board/pictures.
process.env.BOARD_LANGUAGE = 'en';
process.env.BOARD_SEED = 'seed_english.py';
process.env.EXTRA = '';
const { bench } = await import('./bench.mjs');
const { ok, open, shots, PHONE, counted, finish } = await bench('pictures.mjs', 18893);

try {
  const desk = await open({ width: 1280, height: 838, deviceScaleFactor: 1.5 });
  await desk.evaluate(() => document.fonts.ready);
  ok('the page shows both questions', (await desk.locator('#cards [data-card]').count()) >= 2);
  ok('nothing is wider than the window', await desk.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await desk.screenshot({ path: `${shots}/board-desktop.png` });
  const phone = await open(PHONE);
  await phone.evaluate(() => document.fonts.ready);
  ok('nothing is wider than the phone', await phone.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await phone.screenshot({ path: `${shots}/board-phone.png` });
  ok('no error on the page', counted.problems.length === 0, counted.problems.join(' | '));
  await finish();
} catch (e) { await finish(e); }
