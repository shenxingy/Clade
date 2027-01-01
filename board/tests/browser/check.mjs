// Drives the real service with a real browser: how every part looks, and an ordinary day of
// answering. What becomes of a lost click stands in clicks.mjs. Needs only node, python3
// and a playwright-core that is already on the machine:
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core node board/tests/browser/check.mjs SCRATCH [PORT]
// ENGINE=webkit runs the same in Safari's engine. Pictures go into SCRATCH/shots.
// Failures, timeouts and lost replies are made in the browser, by intercepting the
// request; everything else reaches the real store.
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { bench } from './bench.mjs';

const { ok, sleep, look, reach, read, board, answers, open, cardIn, pick, as, url, shots, run, engine, counted, PHONE, finish } = await bench('check.mjs', 18821);
writeFileSync(path.join(run, 'reworded.json'), JSON.stringify({ id: 'demo-new', number: '4', title: '示例：刚来的问题', what: '一件小事。', if_yes: '会改。', if_nothing: '不改。', recommend: '同意。', recommended: 'yes', options: [{ id: 'yes', label: '同意' }, { id: 'no', label: '不同意' }] }));

try {
  // ─── Pictures and measures, before anything is answered ───
  // Taking a picture, playwright adds a <style> that our CSP refuses (WebKit: on an empty page too).
  // Those messages are counted apart: one per picture is the tool's, any more is ours.
  for (const colorScheme of ['light', 'dark']) {
    for (const [name, size] of [['390', PHONE], ['768', { width: 768, height: 1024 }], ['1280', { width: 1280, height: 800 }], ['1440', { width: 1440, height: 900 }]]) {
      const page = await open({ ...size, colorScheme });
      for (const [view, hash] of await page.locator('#tabs a').evaluateAll((all) => all.map((n) => n.hash).filter((h) => h !== '#/notes').map((h) => [h.slice(2) || 'need', h]))) {
        await page.goto(url + hash);
        await page.waitForSelector(`.view[data-view="${view}"]:not([hidden])`);
        await page.waitForFunction(() => !document.querySelector('.view:not([hidden]) .busy'));
        await sleep(80);
        const file = path.join(shots, `${view}-${name}-${colorScheme}`);
        if (name === '390') await page.screenshot({ path: `${file}-fold.png` });
        await page.screenshot({ path: `${file}.png`, fullPage: true });
        if (colorScheme === 'dark') continue;
        await page.evaluate(`window.reach = ${reach}`);
        const m = await page.evaluate(() => {
          const visible = (n) => n.getClientRects().length && !n.closest('.sr,.skip');
          // Beside a mouse 问这一段 stands right under its heading, and leaves that to him: 24 px there.
          // What a finger hits counts, not what is drawn: a quiet button may be lower than its place. In the folds too.
          const from = scrollY, folds = [...document.querySelectorAll('details:not([open])')];
          for (const d of folds) d.open = true;
          const small = [...document.querySelectorAll('button,a,summary,textarea,input')].filter(visible)
            .filter((n) => n.getBoundingClientRect().height < 43.5 && window.reach(n) < (innerWidth >= 720 && n.matches('.ask') ? 24 : 43.5)).map((n) => `${n.tagName} ${n.textContent.slice(0, 20)} ${n.getBoundingClientRect().height}`);
          for (const d of folds) d.open = false;
          scrollTo(0, from);
          const out = [...document.querySelectorAll('.page *')].filter(visible).filter((n) => n.getBoundingClientRect().right > innerWidth + 0.5 || n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).display !== 'inline' && getComputedStyle(n).overflowX !== 'visible').map((n) => n.className || n.tagName);
          const sizes = new Set([...document.querySelectorAll('body *')].filter(visible).filter((n) => [...n.childNodes].some((t) => t.nodeType === 3 && t.data.trim())).map((n) => getComputedStyle(n).fontSize));
          const loose = [...document.querySelectorAll('.links')].filter((n) => [...n.childNodes].some((t) => t.nodeType === 3 && t.data.trim())).map((n) => n.textContent);
          return { small, loose, out, wide: document.documentElement.scrollWidth > innerWidth, text: document.querySelector('main').innerText.replace(/\s+/g, ' '), sizes: [...sizes] };
        });
        ok(`${view} ${name}: every mark stands apart from the next`, !m.loose.length, JSON.stringify(m.loose));
        ok(`${view} ${name}: nothing sticks out`, !m.wide && !m.out.length, JSON.stringify(m.out));
        if (view === 'doing' && name === '1440') ok('doing 1440: it takes the width of the page', await page.locator('#doing').evaluate((n) => n.getBoundingClientRect().width) > 1000);
        ok(`${view} ${name}: every target is 44 px high`, !m.small.length, JSON.stringify(m.small));
        console.log(`     sizes ${m.sizes.join(' ')}`);
      }
      if (name === '390') {
        await page.goto(`${url}#/`); await page.waitForSelector('.view[data-view="need"]:not([hidden])');
        const covered = await page.evaluate(() => { scrollTo(0, 1e6); const b = document.querySelector('#foot').getBoundingClientRect(); return b.bottom > document.querySelector('#tabs').getBoundingClientRect().top; });
        ok(`${colorScheme}: the tab bar covers nothing at the end`, !covered);
      }
      await page.context().close();
    }
  }

  // ─── A lane that has stopped to ask: lead answers, unless a question of its own stands here ───
  for (const [what, his, brief, group, link] of [
    ['nobody asks him', null, true, true, null],
    ['a card asks him', { card: 'demo-post', title: '示例：满多少钱' }, false, false, ['在等你回答：示例：满多少钱', '#/']],
    ['a note asks him', { note: 7, title: null }, false, false, ['在等你回答：你写的一条备忘', '#/notes/7']]]) {
    const page = await open(PHONE);
    await page.route('**/api/state*', async (route) => { const r = await route.fetch(), s = await r.json(); for (const l of s.lanes.body.lanes) l.his = l.name === 'names' ? his : null; await route.fulfill({ response: r, json: s }); });
    await page.goto(`${url}?y#/doing`); await page.waitForSelector('#doing .row.asks');
    const row = page.locator('#doing .row.asks', { hasText: '植物名称' });
    ok(`${what}: the box above says so`, (await page.locator('#doing .block:has(.row.asks) .quiet').count() === 1) === group);
    ok(`${what}: the question is one Chinese sentence`, (await row.locator('.why').first().innerText()) === '它问两年前的名字算不算没人用。lead 会处理。' && !(await row.innerText()).includes('Do you want'), await row.innerText());
    const his1 = row.locator('.why.his'), got = await his1.count() ? [(await his1.innerText()).trim(), await his1.locator('a').getAttribute('href')] : null;
    ok(`${what}: he is named only then`, JSON.stringify(got) === JSON.stringify(link), JSON.stringify(got));
    if (link) { const high = await his1.locator('a').evaluate(reach); ok(`${what}: a finger hits the link`, high >= 44, String(high)); }
    await row.locator('summary').click();
    const screen = row.locator('.source.screen');
    ok(`${what}: the screen stands under the fold, line by line`, (await screen.innerText()).includes('Do you want to proceed?\n ❯ 1. Yes') && await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(shots, `asks-${his ? Object.keys(his)[0] : 'lead'}.png`), fullPage: true });
    if (his?.card) {
      await his1.locator('a').click(); await page.waitForSelector('.view[data-view="need"]:not([hidden])'); await sleep(200);
      const top = await page.locator('#cards [data-card="demo-post"]').evaluate((n) => n.getBoundingClientRect().top);
      ok(`${what}: the link brings him to that question`, top > -5 && top < 400, String(top));
    }
    await page.setViewportSize({ width: 1440, height: 900 }); // the summary stands beside the questions, not on a phone
    await page.goto(`${url}?y#/`); await page.waitForSelector('#brief-doing .row');
    ok(`${what}: the first page says so`, (await page.locator('#brief-doing .quiet').count() === 1) === brief);
    await page.context().close();
  }

  // ─── A part from another file, and one that does not start ───
  for (const login of ['kim', 'pat']) {
    const page = await (await counted.browser.newContext({ extraHTTPHeaders: as(login) })).newPage();
    await page.addInitScript(() => {
      window.boardParts = [() => { throw new Error('made up'); }, ({ h, body }) => ({
        view: 'made', name: '示例部分', own: true, before: 'next', go: '看示例', root: h('div', { id: 'made' }), old: { lanes: 1 },
        render: () => document.getElementById('made').replaceChildren(h('p', {}, `${body('lanes').lanes.length} 条`)),
        brief: { key: () => 1, build: () => h('p', {}, '示例的简要') }, top: { key: () => 1, build: () => '示例的一句。' },
        doing: { key: () => 1, build: () => h('p', { id: 'under' }, '在各条线下面') },
        next: { root: h('p', { id: 'more' }), render: () => { document.getElementById('more').textContent = '在新方向下面'; }, key: () => 1, build: () => h('p', {}, '接下来还有') },
      })];
    });
    await page.goto(url); await page.waitForSelector('#cards .card');
    const tabs = await page.locator('#tabs a').evaluateAll((all) => all.map((n) => n.hash)), side = await page.evaluate(() => document.querySelector('.side').textContent.replace(/\s+/g, ' '));
    ok(`${login}, a part from another file: only the owner gets one that is his alone`, login === 'kim' ? tabs.includes('#/made') && tabs.indexOf('#/made') < tabs.indexOf('#/next') : !tabs.includes('#/made'), tabs.join());
    ok(`${login}, a part from another file: it adds to the others`, (await page.textContent('#rest')).includes('。示例的一句。') && /正在做.*看每一条线 →.*示例的简要看示例 →.*接下来还有.*看全部接下来 →/.test(side) && await page.locator('#doing #under').count() === 1 && await page.textContent('#next > #more') === '在新方向下面', side);
    ok(`${login}, a part that does not start: the page says so and shows the rest`, (await page.textContent('#offline')).includes('有一处内容没能显示') && await page.locator('#cards .card').count() === 3, await page.textContent('#offline'));
    if (login === 'kim') { await page.goto(`${url}#/made`); await page.waitForSelector('.view[data-view="made"]:not([hidden])'); ok('it has a page of its own', /^\d+ 条$/.test(await page.textContent('#made')) && (await page.title()).includes('示例部分'), await page.title()); }
    await page.context().close();
  }

  // ─── A file of the page that does not come, or breaks off ───
  for (const [how, answer] of [['does not come', (r) => r.abort()], ['breaks off', (r) => r.fulfill({ contentType: 'text/javascript', body: 'window.made = 1; throw new Error("made up");' })]]) {
    const page = await (await counted.browser.newContext({ extraHTTPHeaders: as('kim') })).newPage(); // not of open(): the error is wanted
    await page.route('**/notes.js', answer);
    await page.goto(url); await page.waitForSelector('#cards .card');
    ok(`a file that ${how}: the page says so and shows the rest`, (await page.textContent('#offline')).includes('有一处内容没能显示') && await page.locator('#tabs a[href="#/notes"]').count() === 0, await page.textContent('#offline'));
    await page.unroute('**/notes.js');
    await Promise.all([page.waitForNavigation(), page.locator('#offline button').click()]); await page.waitForSelector('#cards .card');
    ok(`a file that ${how}: the button brings it back`, await page.locator('#tabs a[href="#/notes"]').count() === 1 && await page.locator('#offline').isHidden());
    await page.context().close();
  }

  {
    const page = await (await counted.browser.newContext({ extraHTTPHeaders: as('kim') })).newPage();
    await page.route('**/text.js', (r) => r.abort());
    await page.goto(url); await page.waitForSelector('#offline:not([hidden])');
    ok('the words do not come: the page says that something is missing', (await page.innerText('#offline')).replace(/\s+/g, ' ').trim() === '有一处内容没能显示出来 再试', await page.innerText('#offline'));
    await page.unroute('**/text.js');
    await Promise.all([page.waitForNavigation(), page.locator('#offline button').click()]); await page.waitForSelector('#cards .card');
    ok('the words do not come: the button brings them back', await page.locator('#offline').isHidden());
    await page.context().close();
  }

  // ─── A lane that stands still and waits for him ───
  for (const waits of [true, false]) {
    const page = await open();
    await page.route('**/api/state*', async (route) => { const r = await route.fetch(), s = await r.json(); for (const l of s.lanes.body.lanes) if (l.state === 'stuck') l.his = waits ? { card: 'demo-post', title: '示例' } : null; await route.fulfill({ response: r, json: s }); });
    await page.goto(`${url}?x#/doing`); await page.waitForSelector('#doing .row');
    const top = await page.textContent('#rest'), text = await page.textContent('#doing');
    ok(`a lane that stands still ${waits ? 'and waits for him: said on top' : 'for somebody else: nothing of his'}`, top.includes('有的在等你') === waits && text.split(/这些都(?:没有在这里问你什么|不用你管)/).length - 1 === (waits ? 1 : 2), `${top} ${text}`);
    await page.context().close();
  }

  // ─── Reading while the page updates; a double click; typing elsewhere ───
  const page = await open();
  ok('title carries the count', (await page.title()) === '(3) 需要你', await page.title());
  ok('a number of two figures stands on one line', await page.evaluate(() => { const n = document.querySelector('[data-card="demo-mail"] .no'); return n.textContent === '39' && n.getBoundingClientRect().height < 30; }));
  const toc = page.locator('#toc li');
  const heads = await page.locator('#cards .card h3').allTextContents();
  ok('the titles stand on top, in the order of the cards', (await toc.locator('a').allTextContents()).join() === heads.join() && heads.length === 3, heads.join());
  ok('each due word stands once', (await toc.locator('.when').allTextContents()).join() === '今天,,可以等的' && (await page.locator('#cards .group').allTextContents()).join() === '今天 2,可以等的 1', (await page.locator('#cards .group').allTextContents()).join());
  await toc.nth(2).locator('a').click();
  ok('a title jumps to its card', await page.evaluate(() => { const r = document.querySelector('#cards [data-card="demo-mail"]').getBoundingClientRect(); return document.activeElement.textContent.includes('订单小结') && r.top >= 0 && r.top < innerHeight - 200 && location.hash === ''; }));
  await page.evaluate(() => scrollTo(0, 0));
  ok('the recommended answer stands first', await cardIn(page, 'demo-mail').locator('[data-choice]').first().getAttribute('data-choice') === 'no');
  ok('due at midnight, in plain words', (await cardIn(page, 'demo-long').locator('.due').textContent()) === '今天半夜前要定', await cardIn(page, 'demo-long').locator('.due').textContent());
  const told = page.locator('#decided [data-card="d2"] .told');
  ok('what an assistant typed is named as that and folded', /助手 .*替你记了一段话/.test(await told.first().textContent()) && !(await told.first().locator('> blockquote').isVisible()) && !(await page.locator('#decided [data-card="d2"]').textContent()).includes('留言 · 助手'));
  await told.nth(1).locator('summary').click();
  ok('long words open in full', /到这里才说完。$/.test(await told.nth(1).locator('> blockquote').textContent()) && await told.nth(1).locator('> blockquote').isVisible() && !(await told.nth(1).locator('summary blockquote').isVisible()));
  ok('the sentence on top', /^3 件事等你。$/.test(await page.textContent('#verdict')), await page.textContent('#verdict'));
  let sent = [];
  await page.route('**/api/say', async (r) => { sent.push(r.request().postDataJSON()); await sleep(250); await r.continue(); });
  const typed = cardIn(page, 'demo-long').locator('textarea');
  await typed.click();
  await page.keyboard.type('先问一下合作方');
  await page.evaluate(() => { window.mark = document.querySelector('[data-card="demo-long"] textarea'); window.top0 = window.mark.getBoundingClientRect().top; });
  board('direction', 'close', 'x3'); // something changes, so the next reading is a new one
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  await look();
  ok('typed text, focus and node survive a reading', await page.evaluate(() => document.activeElement === window.mark && window.mark.isConnected && window.mark.value === '先问一下合作方'));

  // Somebody clicks card 1 while the focus is in card 2: use the DOM, so the focus stays there.
  await page.evaluate(() => { const b = document.querySelector('[data-card="demo-post"] [data-choice="yes"]'); b.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 1 })); b.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 2 })); });
  ok('while saving: words and no button', (await cardIn(page, 'demo-post').textContent()).includes('正在保存…') && await pick(page, 'demo-post', 'no').isDisabled());
  ok('while saving: not called saved', !(await cardIn(page, 'demo-post').textContent()).includes('已记下'));
  await page.waitForSelector('#cards .saved');
  await sleep(300);
  ok('a double click is one request and one answer', sent.length === 1 && answers().length === 1, `${sent.length} ${answers().length}`);
  ok('the text in the other card survives a save', await page.evaluate(() => document.activeElement === window.mark && window.mark.value === '先问一下合作方'));
  ok('the card being typed in did not move', await page.evaluate(() => Math.abs(window.mark.getBoundingClientRect().top - window.top0) < 2 || scrollY === 0), await page.evaluate(() => `${window.mark.getBoundingClientRect().top} ${window.top0} ${scrollY}`));
  ok('the saved line says when and what', /✓ 已记下 \d\d:\d\d · 同意/.test(await page.textContent('#cards .saved')), await page.textContent('#cards .saved'));
  ok('the count went down', (await page.title()) === '(2) 需要你');
  // The box he types in is further down, and the line may stand above the screen: he goes to look at it.
  await page.locator('#cards .saved').evaluate((n) => n.scrollIntoView({ block: 'center' }));
  await page.screenshot({ path: path.join(shots, 'saved-line-1440.png') });
  await sleep(8500);
  ok('the saved line stays as long as he sees it', await page.locator('#cards .saved').isVisible());
  // He goes on to the next question; the keyboard is still in the box of another one.
  await page.locator('#cards .saved').evaluate((n) => scrollBy(0, n.getBoundingClientRect().bottom + 20));
  await page.waitForFunction(() => !document.querySelector('#cards .saved'));
  ok('and leaves by itself when he has gone on', await page.locator('#cards .saved').count() === 0);
  ok('and is first in the decided list', (await page.locator('#decided > li').first().getAttribute('data-card')) === 'demo-post');
  ok('focus still in the other card', await page.evaluate(() => document.activeElement === window.mark));

  // ─── A save that fails, one that hangs, a retry ───
  await page.unroute('**/api/say');
  sent = [];
  let how = 'abort';
  await page.route('**/api/say', async (r) => {
    sent.push(r.request().postDataJSON());
    if (how === 'abort') return r.abort();
    if (how === '500') return r.fulfill({ status: 500, contentType: 'text/html', body: '<h1>bad gateway</h1>' });
    if (how === 'empty200') return r.fulfill({ status: 200, contentType: 'application/json', body: '{}' });
    if (how === 'lost') { await r.fetch(); return r.abort(); } // it was saved, only the reply is lost
    return r.continue();
  });
  const long = cardIn(page, 'demo-long');
  await sleep(3100); // the line has left by itself: he looks first
  await pick(page, 'demo-long', 'step1').click();
  await long.locator('.retry').waitFor();
  ok('no network: says so and not saved', /不确定有没有存上：连不上服务器。点「再试一次」，不会记成两次。/.test(await long.textContent()) && !(await long.textContent()).includes('已记下'));
  await long.scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(shots, 'failed-1440.png') });
  for (how of ['500', 'empty200']) {
    await look();
    await long.locator('.retry').click();
    await long.locator('.retry').waitFor();
    await sleep(100);
    ok(`${how}: not called saved`, (await long.textContent()).includes('不确定有没有存上') && !(await long.textContent()).includes('已记下'));
  }
  ok('nothing reached the disk', answers().length === 1);
  how = 'ok';
  await look();
  await long.locator('.retry').click();
  await page.waitForSelector('#cards .saved');
  ok('every retry is the same request', sent.length === 4 && new Set(sent.map((s) => JSON.stringify(s))).size === 1 && sent[0].text === '先问一下合作方', JSON.stringify(sent));
  ok('his words stand in the line', (await page.textContent('#cards .saved')).includes('「先问一下合作方」'));

  // ─── Change from the saved line, by keyboard ───
  await page.locator('#cards .saved [data-act="change"]').focus();
  await page.keyboard.press('Enter');
  ok('change opens the options in place, focus on the first', await page.evaluate(() => document.activeElement?.dataset.choice === 'step1'));
  await page.screenshot({ path: path.join(shots, 'change-1440.png') });
  await page.keyboard.press('Tab'); await page.keyboard.press('Tab');
  await look();
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.querySelector('#cards .saved')?.textContent.includes('整张表先停用'));
  // The words stand there while the save is on its way; the focus comes with the reply.
  ok('keyboard only: changed, focus back on the line', await page.waitForFunction(() => document.activeElement?.dataset.act === 'change', null, { timeout: 3000 }).then(() => true, () => false), await page.evaluate(() => document.activeElement?.outerHTML.slice(0, 200)));
  ok('the change names the answer it replaces', sent.at(-1).seen > 0 && sent.at(-1).choice === 'stop');
  await sleep(8800);
  await page.locator('#cards .saved').evaluate((n) => scrollBy(0, n.getBoundingClientRect().bottom + 20));
  await sleep(1200);
  ok('the line stays while the focus is on it', await page.locator('#cards .saved').count() === 1);
  await page.keyboard.press('Tab');
  await page.locator('#cards .saved').evaluateAll((lines) => { for (const n of lines) scrollBy(0, n.getBoundingClientRect().bottom + 20); }); // it may be gone already
  await sleep(1200);
  ok('and leaves after the focus did', await page.locator('#cards .saved').count() === 0);

  // ─── A lost reply: the next click with the same id finds the saved answer ───
  const mail = cardIn(page, 'demo-mail');
  await mail.locator('textarea').fill('放在网页上就好');
  ok('with text, the comment can go alone', await mail.getByRole('button', { name: '只留这句话' }).isVisible());
  how = 'lost';
  await page.route('**/api/state', (r) => r.abort());
  await look();
  await mail.getByRole('button', { name: '只留这句话' }).click();
  await mail.locator('.retry').waitFor();
  await page.unroute('**/api/state');
  how = 'ok';
  await look();
  await mail.locator('.retry').click();
  await mail.locator('.status .good').waitFor();
  ok('a lost reply does not save twice', answers().filter((a) => a.card === 'demo-mail').length === 1);
  ok('a comment leaves the question open and the box empty', await mail.locator('textarea').inputValue() === '' && (await mail.textContent()).includes('放在网页上就好') && await pick(page, 'demo-mail', 'no').isEnabled());

  // ─── The same, but he loads the page again instead of trying again ───
  how = 'lost';
  await mail.locator('textarea').fill('再补一句');
  await look();
  await mail.getByRole('button', { name: '只留这句话' }).click();
  await page.waitForFunction(() => document.querySelector('#cards [data-card="demo-mail"]').textContent.includes('留言') && [...document.querySelectorAll('#cards [data-card="demo-mail"] blockquote')].some((n) => n.textContent === '再补一句'));
  ok('a lost reply: the next reading shows the comment and empties the box', await mail.locator('textarea').inputValue() === '' && await mail.locator('.retry').count() === 0);
  how = 'abort';
  await mail.locator('textarea').fill('没有出门的话');
  await look();
  await mail.getByRole('button', { name: '只留这句话' }).click();
  await mail.locator('.retry').waitFor();
  const tried = sent.at(-1).request_id;
  await page.reload();
  await page.waitForSelector('#rest span');
  how = 'ok';
  await look();
  await mail.getByRole('button', { name: '只留这句话' }).click();
  await page.waitForFunction(() => [...document.querySelectorAll('#cards [data-card="demo-mail"] blockquote')].some((n) => n.textContent === '没有出门的话'));
  ok('after a reload the same words are the same try', sent.at(-1).request_id === tried && answers().filter((a) => a.card === 'demo-mail' && a.text === '没有出门的话').length === 1);
  how = 'lost';
  await mail.locator('textarea').fill('先写的');
  await page.route('**/api/state', (r) => r.abort());
  await look();
  await mail.getByRole('button', { name: '只留这句话' }).click();
  await mail.locator('.retry').waitFor();
  await mail.locator('textarea').fill('先写的，后来又加了几个字');
  await page.unroute('**/api/state');
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  await page.waitForFunction(() => [...document.querySelectorAll('#cards [data-card="demo-mail"] blockquote')].some((n) => n.textContent === '先写的'));
  ok('words added after a lost reply stay in the box', await mail.locator('textarea').inputValue() === '先写的，后来又加了几个字' && await mail.locator('.retry').count() === 0);
  how = 'ok';

  // ─── A draft survives a reload ───
  await mail.locator('textarea').fill('还没有发的话');
  await page.reload();
  await page.waitForSelector('#rest span');
  ok('a draft survives a reload', await mail.locator('textarea').inputValue() === '还没有发的话');

  // ─── Another screen answered first ───
  const second = await open({ ...PHONE });
  how = 'ok';
  await second.route('**/api/state', (r) => r.abort()); // it has not heard of the other answer
  await pick(page, 'demo-mail', 'no').click();
  await page.waitForSelector('#cards .saved');
  await pick(second, 'demo-mail', 'yes').tap();
  await cardIn(second, 'demo-mail').locator('.notice').waitFor();
  const note = await cardIn(second, 'demo-mail').textContent();
  ok('409: shows the answer that stands and offers a change', note.includes('在别处已经答过了') && note.includes('「不同意」') && note.includes('改成「同意」') && !note.includes('✓ 已记下'), note);
  await sleep(300);
  await second.screenshot({ path: path.join(shots, 'conflict-390.png') });
  ok('a page that can not read says so and keeps its content', /连不上了，下面是 \d\d:\d\d 的内容。/.test(await second.textContent('#offline')), await second.textContent('#offline'));
  await second.unroute('**/api/state');
  await look();
  await cardIn(second, 'demo-mail').getByRole('button', { name: '改成「同意」' }).tap();
  await second.waitForSelector('#cards .saved');
  const seen = await second.evaluate(() => { const r = document.querySelector('#cards .saved').getBoundingClientRect(); return r.top >= 0 && r.bottom <= document.querySelector('#tabs').getBoundingClientRect().top; });
  ok('phone: the saved line stands where the click was', seen);
  await second.screenshot({ path: path.join(shots, 'saved-line-390.png') });
  ok('the change is on the disk', answers().filter((a) => a.card === 'demo-mail').at(-1).choice === 'yes');

  // ─── A lane changes the words while a click is on its way ───
  const words = JSON.parse(readFileSync(path.join(run, 'reworded.json')));
  board('card', 'add', path.join(run, 'reworded.json'));
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  const fresh = cardIn(page, words.id);
  await fresh.locator('textarea').fill('我的话');
  await page.route('**/api/state', (r) => r.abort());
  writeFileSync(path.join(run, 'reworded.json'), JSON.stringify({ ...words, title: '示例：改过的问题' }));
  board('card', 'add', path.join(run, 'reworded.json'));
  await sleep(3100); // the question is new to him: he reads it
  await pick(page, words.id, 'yes').click();
  await fresh.locator('.notice').waitFor();
  await page.unroute('**/api/state');
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  await page.waitForFunction((id) => document.querySelector(`#cards [data-card="${id}"] h3`).textContent.includes('改过的问题'), words.id);
  ok('409 reworded: the new words, his text kept, nothing saved', /没有记：这个问题的文字.*改过/.test(await fresh.textContent()) && await fresh.locator('textarea').inputValue() === '我的话' && !answers().some((a) => a.card === words.id));
  await sleep(3100); // time to read them
  await pick(page, words.id, 'yes').click();
  await page.waitForSelector(`#cards .saved[data-card="${words.id}"]`);
  ok('and the next click counts', answers().at(-1).card === words.id && answers().at(-1).text === '我的话');

  // ─── Taken, meanwhile ───
  const row = page.locator('#decided [data-card="demo-post"]');
  // The page reads once more after an answer is saved. The new row above moves this one, and then its buttons take no
  // press for as long as he needs to see it. So that reading comes first here, or it falls between the look and the press.
  await read(page);
  await look();
  await row.locator('[data-act="change"]').click();
  ok('改 opens the options', await row.locator('[data-choice="no"]').waitFor({ timeout: 3000 }).then(() => true, () => false), await page.locator('#toast').evaluate((n) => `note ${n.hidden ? 'hidden' : 'shown'}: "${n.textContent}"`));
  await page.route('**/api/state', (r) => r.abort());
  board('take', 'demo-post', '--answer', String(answers().find((a) => a.card === 'demo-post').id), '--lane', 'demo');
  await look();
  await row.locator('[data-choice="no"]').click();
  await row.locator('.notice').waitFor();
  ok('409 taken: said in words', (await row.textContent()).includes('你点的「不同意」没有记上。这一条已经答了「同意」，有人照着在做，不能改了。'));
  await page.unroute('**/api/state');
  await look();
  await row.locator('.notice button').click();
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  await page.waitForFunction(() => document.querySelector('#decided [data-card="demo-post"]').textContent.includes('有人在做了'));
  ok('taken: no change button, a comment still goes', await row.locator('[data-act="change"]').count() === 0 && await row.locator('[data-act="comment"]').count() === 1);
  await sleep(8500);
  ok('no question left', (await page.textContent('#verdict')) === '现在没有事等你。' && (await page.title()) === '需要你');
  await page.screenshot({ path: path.join(shots, 'empty-1440.png') });

  // ─── Routes: back, focus, place; a list that is open stays open ───
  await page.locator('#brief-next .go').scrollIntoViewIfNeeded();
  const left = await page.evaluate(() => scrollY);
  await page.locator('#brief-next .go').focus();
  await page.keyboard.press('Enter');
  await page.waitForSelector('.view[data-view="next"]:not([hidden])');
  ok('a part opens at its top, focus on its heading', await page.evaluate(() => scrollY === 0 && document.activeElement.id === 'h-next'));
  const going = page.locator('.directions > div > .rows .way');
  ok('directions: the one with a result stands first, eight of nine shown', (await going.locator('h4').allTextContents()).slice(0, 2).join() === '示例：给新手做一个三十秒的选植物小问答,示例：第 0 个想法' && await going.count() === 8, (await going.locator('h4').allTextContents()).join());
  ok('what is over stands folded, apart', /已经有结论的 1$/.test(await page.locator('.directions .fold summary').textContent()) && !(await page.locator('.way.finished').isVisible()), await page.locator('.directions .fold summary').textContent());
  await page.locator('[data-more="ways"]').click();
  ok('and the rest opens, a finished one says so', await going.count() === 10 && /试完了/.test(await page.locator('.way.finished').textContent()), String(await going.count()));
  board('direction', 'close', 'x2');
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  await page.waitForFunction(() => document.querySelectorAll('.directions > div > .rows .way').length === 9);
  await page.goBack();
  await page.waitForSelector('.view[data-view="need"]:not([hidden])');
  ok('back: the same place and the same focus', left > 0 && await page.evaluate((y) => Math.abs(scrollY - Math.min(y, document.documentElement.scrollHeight - innerHeight)) < 3 && document.activeElement.matches('#brief-next .go'), left), `left ${left}, now ` + await page.evaluate(() => `${scrollY} of ${document.documentElement.scrollHeight - innerHeight} ${document.activeElement.outerHTML.slice(0, 80)}`));

  // ─── Who else reads; nothing at all to read ───
  const reader = await open({ login: 'pat' });
  ok('a reader gets no button to answer', await reader.locator('[data-choice], .panel textarea, [data-act]').count() === 0);
  await reader.context().close();
  const closed = await counted.browser.newContext({ extraHTTPHeaders: as('kim') });
  const out = await closed.newPage();
  await out.route('**/api/state', (r) => r.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ error: 'refused' }) }));
  await out.goto(url);
  await out.waitForSelector('#offline p');
  ok('403: the sentence of an address that is not open', (await out.textContent('#offline')).includes(await out.evaluate(() => window.boardText.refused_address)), await out.textContent('#offline'));
  ok('no script error and nothing the CSP refused', !counted.problems.length && counted.styles <= (engine === 'webkit' ? counted.pictures : 0), `${counted.styles} styles refused, ${counted.pictures} pictures\n${counted.problems.join('\n')}`);
  await finish();
} catch (e) { await finish(e); }
