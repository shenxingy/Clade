// PLAYWRIGHT_CORE=... node board/tests/browser/contents.mjs SCRATCH [PORT]
// The real page, scrolled well past the first question, with only made-up data.
import { bench } from './bench.mjs';

const { ok, open, PHONE, shots, counted, finish } = await bench('contents.mjs', 18973);
try {
  for (const width of [1440, 1280, 1152, 1024, 768, 390]) {
    const page = await open(width === 390 ? PHONE : { width, height: 720 });
    const rail = page.locator('#contents'), toggle = rail.locator('[aria-expanded]'), groups = rail.locator('li button');
    const phone = width < 1024;
    if (!phone) {
      const column = await page.locator('#cards').boundingBox();
      ok(width + ' leaves space to read beside the rail', column.width >= 600, column.width);
    }
    await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
    await page.waitForFunction(() => scrollY > 400);
    const tabs = await page.locator('#tabs').boundingBox();
    ok(width + ' tabs stay reachable', tabs.y >= 0 && tabs.y + tabs.height <= page.viewportSize().height + 1);
    ok(width + ' the contents stay beside or above the page', await rail.isVisible());
    if (await rail.isVisible()) {
      await page.waitForFunction(() => document.querySelector('#contents [aria-current]')?.textContent.includes('已决定'));
      const place = await rail.boundingBox(), main = await page.locator('main').boundingBox();
      ok(width + ' rail or disclosure', place.y >= 0 && (phone ? await toggle.isVisible() : place.x + place.width <= main.x));
      if (phone) {
        await toggle.click();
        await page.keyboard.press('Escape');
        ok(width + ' Escape returns to the bar', await toggle.evaluate((b) => document.activeElement === b && b.getAttribute('aria-expanded') === 'false'));
        await toggle.click();
      }
      ok(width + ' group counts', (await groups.allTextContents()).slice(0, 2).join().replace(/\s/g, '') === '今天2,可以等的1');
      await groups.nth(1).click();
      await page.waitForFunction(() => document.querySelector('#contents [aria-current]')?.textContent.includes('可以等的'));
      const heading = page.locator('#cards .group h3').nth(1);
      ok(width + ' jump puts the heading and keyboard below the bars', await heading.evaluate((h) => {
        const r = h.getBoundingClientRect();
        return h === document.activeElement && h.contains(document.elementFromPoint(r.left + 4, r.top + 4)) && r.top < innerHeight / 3;
      }));
      if (phone) ok(width + ' the drawer closes', !await groups.first().isVisible());
      await page.screenshot({ path: shots + '/jump-' + width + '.png' });
      await page.locator('#tabs a[href="#/doing"]').click();
      await page.waitForSelector('[data-view="doing"]:visible');
      ok(width + ' the same navigation follows the tab', (await groups.allTextContents()).some((s) => s.includes('在做')) && !(await groups.allTextContents()).join().includes('已决定'));
      if (phone) await toggle.click();
      await groups.filter({ hasText: '做完了' }).click();
      const folded = page.locator('#doing details[open] > summary', { hasText: '做完了' });
      ok(width + ' a folded destination opens and receives focus', await folded.evaluate((n) => n === document.activeElement));
      await page.evaluate(() => scrollTo(0, 0));
      await page.waitForFunction(() => document.querySelector('#contents [aria-current]')?.textContent.includes('卡住了'));
      ok(width + ' the active group follows manual scrolling', await rail.locator('[aria-current]').count() === 1);
    }
    await page.context().close();
  }
  const single = await open(PHONE);
  await single.route('**/api/state', async (route) => {
    const response = await route.fetch(), state = await response.json();
    state.cards = state.cards.slice(0, 1);
    delete state.cards[0].group;
    await route.fulfill({ response, json: state });
  });
  await single.reload();
  await single.waitForSelector('#cards .card');
  ok('a first question with no group needs no other heading', !await single.locator('#cards .group').count() &&
    !await single.locator('#sections button', { hasText: '其他问题' }).count());
  await single.context().close();
  // Unnamed questions can follow the urgent groups. They need their own destination.
  const mixed = await open(PHONE);
  await mixed.route('**/api/state', async (route) => {
    const response = await route.fetch(), state = await response.json();
    for (const card of state.cards.slice(0, 2)) card.group = '示例：' + '很长的分组名称'.repeat(15);
    delete state.cards.at(-1).group;
    await route.fulfill({ response, json: state });
  });
  await mixed.reload();
  await mixed.waitForSelector('#cards .card');
  const other = mixed.locator('#sections button', { hasText: '其他问题' });
  ok('unnamed questions after a named group are counted separately', (await other.allTextContents()).join().replace(/\s/g, '') === '其他问题1');
  await mixed.waitForFunction(() => document.querySelector('#section-toggle')?.textContent.includes('很长的分组名称'));
  ok('a long label fits the slim bar with its count', await mixed.locator('#section-toggle').evaluate((b) =>
    b.offsetHeight <= 48 && b.lastElementChild.textContent === '2' && b.lastElementChild.getBoundingClientRect().right <= innerWidth));
  await mixed.context().close();
  ok('no script errors', !counted.problems.length, counted.problems.join('\n'));
  await finish();
} catch (e) { await finish(e); }
