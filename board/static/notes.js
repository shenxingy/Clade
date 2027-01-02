/* Notes: what he writes becomes a note with a thread of its own; a pile of lines becomes several when he says so.
   Everything shown comes from GET /api/state (`notes`, the owner only); a word or a press is called
   saved only after POST /api/note returned it from the disk, or a reading holds it. This file gets
   its helpers from app.js, which loads after it. Order: his pile, what the page knows, readings,
   saving, the new note box, one conversation, the questions, the mailbox. */
window.boardNotes = (kit) => {
'use strict';
const { tx, txn, run, $, h, sync, one, figures, link, loader, arrow, ask, uuid, tick, when, clock, quote, stray, missed, tellLow, focusOn, keepStill, byHand, typingIn, inSight, render, poll, goTo, lead, fit, opened, sends, keys, KEYS, REASONS, LINGER, READ, SLIP, MAX_TEXT, REFUSED, MASKED } = kit;
const MAX_ITEMS = 50, MAX_PILE = 16000, FOLD = 400, TALK = 4;
const GROUPS = ['ask', 'pick', 'news', 'doing', 'line', 'over'].map((g) => [g, tx(`note_${g}`)]);
const WHERE = { asking: 'ask', done: 'news', kept: 'news', doing: 'doing', new: 'line', seen: 'line', closed: 'over', withdrawn: 'over' };
/** Under which heading it stands. One that waits for a choice is counted on top with the questions, not with those that wait for his words. */
const spot = (x) => (x.state === 'asking' && x.card?.state === 'open' ? 'pick' : WHERE[x.state]);
const PRESS = { first: tx('press_first'), drop: tx('press_drop'), ok: tx('ok') };
const SAID = Object.fromEntries(['seen', 'doing', 'asking', 'done', 'kept'].map((k) => [k, tx(`says_${k}`)]));
const SAYS = { ...REASONS, empty: tx('why_blank'), too_many: tx('why_many', { max: MAX_ITEMS }), no_note: tx('why_no_note') };
const isHis = (e) => e.kind === 'reply' || e.kind in PRESS;
const size = (text) => [...text].length;
/** Something in it that he can see: more than white space, control and format characters. */
const seen = (text) => /[^\p{Cc}\p{Cf}\p{Z}]/u.test(text);

// ─── A pile becomes single notes: the rule of CONTRACT.md, "One pile, several items" ───
/** Each line as he typed it, its number too: what is cut off by a rule would change with the lines around it, and a line
    that had arrived would not be known again. */
function split(text) {
  const lines = text.split(/\r?\n/).filter(seen), indent = (l) => /^\s*/.exec(l)[0];
  let common = lines.length ? indent(lines[0]) : '';
  for (const l of lines) while (!l.startsWith(common)) common = common.slice(0, -1);
  const items = [];
  for (const l of lines) {
    if (/^\s/.test(l.slice(common.length)) && items.length) items.push(`${items.pop()}\n${l.trimEnd()}`);
    else items.push(l.trim());
  }
  return items;
}

// ─── What the page knows ─────────────────────────────────────────────

const read = (name) => { try { return localStorage.getItem(`board.note.${name}`) || ''; } catch { return ''; } };
const keep = (name, text) => { try { text ? localStorage.setItem(`board.note.${name}`, text) : localStorage.removeItem(`board.note.${name}`); } catch { /* private window */ } };
const tried = (name) => { try { return JSON.parse(read(name)); } catch { return null; } };
/** One way to the server: mode idle|saving|failed, and the try as it was sent, kept until its reply. A retry repeats it as it is.
    `doubt`: once it had no reply, so it may have arrived, also when it is refused at the door later. */
function way(name) {
  const sent = tried(name);
  return { name, sent, mode: sent ? 'failed' : 'idle', doubt: !!sent, unsure: !!sent, why: sent ? tx('why_last') : '' };
}
function over(w) { if (w.sent && tried(w.name)?.request_id === w.sent.request_id) keep(w.name, ''); Object.assign(w, { sent: null, mode: 'idle', doubt: false, unsure: false, why: '' }); }

/** The box on top. apart: he wants each line as a note of its own; without that all of it is one, for a text that he
    pastes has lines too (a lost try of several says that he did) · flash: what was saved a moment ago · past: the numbers of the tries that
    have arrived, while the words he has changed since still hold some of those lines: they are not saved twice. */
const pile = { draft: read('draft'), apart: read('apart') === '1' || tried('try')?.items.length > 1, to: way('try'), past: tried('past') || [], flash: null };
/** open: the inline box on the start page. since: when new words came under his eyes.
    bad: why a press did not count. told: he has had that sentence in sight. */
const mine = new Map();
function my(id) {
  if (!mine.has(id)) mine.set(id, { draft: read(`draft.${id}`), open: false, say: way(`try.${id}`), press: way(`press.${id}`), flash: null, bad: '', told: false, leaveAt: 0, since: -READ });
  return mine.get(id);
}
const all = () => kit.state()?.notes?.items || [];
const noteOf = (id) => all().find((x) => x.id === id);
const pieces = () => (pile.apart ? split(pile.draft) : [pile.draft.trim()].filter(seen));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const linger = () => Date.now() + LINGER;

/** Put a note that the server returned into the state, until the next reading: its place in the line moves the others. */
function put(fresh) {
  const notes = kit.state().notes, rest = notes.items.filter((x) => !fresh.some((f) => f.id === x.id));
  const begun = [...rest, ...fresh].filter((x) => spot(x) === 'line' && !x.place), line = rest.filter((x) => x.place);
  for (const f of fresh) if (f.place) line.splice(f.place - 1, 0, f);
  const placed = line.map((x, i) => ({ ...x, place: i + 1, can: i ? ['first', 'drop'] : ['drop'] }));
  const others = [...rest, ...fresh].filter((x) => spot(x) !== 'line');
  const first = (a, b) => a.since - b.since || a.id - b.id, by = { ask: first, pick: first, doing: first };
  const news = (a, b) => b.since - a.since || b.id - a.id;
  notes.items = GROUPS.flatMap(([g]) => (g === 'line' ? [...begun, ...placed] : others.filter((x) => spot(x) === g).sort(by[g] || news)));
  notes.count = notes.items.filter((x) => spot(x) === 'news').length;
}

// ─── Readings ────────────────────────────────────────────────────────

let known = new Map(); // id -> the note as it was last read
/** The notes that a pile brought, when all of it has arrived; else null. With a mail address in it nobody can tell by the
    words, only by the number of the try itself. */
function arrived(sent) {
  const own = all().filter((x) => x.request_id === sent.request_id), before = all().filter((x) => x.request_id && sent.after.includes(x.request_id));
  if (own.length && !before.length) return own;
  const left = [...own, ...before], found = sent.items.map((t) => { const i = left.findIndex((x) => x.text === t && !t.includes(MASKED)); return i < 0 ? null : left.splice(i, 1)[0]; });
  return own.length ? [...own, ...found.filter((x) => x && !own.includes(x))].sort((a, b) => a.id - b.id) : found.every(Boolean) ? found : null;
}
/** The notes that parts of his words went into since he pressed: what he pressed on is no longer all of it. */
const cutSince = (x, last) => x.thread.filter((e) => e.kind === 'split' && e.id > last).flatMap((e) => e.text.match(/#[0-9]+/g));
/** Over because all his words went into notes of their own. He has not ended it. */
const usedUp = (x) => x.state === 'closed' && x.thread.at(-1)?.kind === 'split';
/** It stands where this press would have brought it: another screen was first, and there is nothing to tell him. */
const there = (x, what) => (what === 'first' ? x.place === 1 : x.state === { drop: 'withdrawn', ok: 'closed' }[what] && !usedUp(x));
/** Why a press on it did not count, when his words were cut up since; with nothing left over also where they are now. */
function cutUp(x, sent) {
  const into = cutSince(x, sent.seen);
  if (!into.length || (sent.do === 'ok' && !usedUp(x))) return '';
  if (!usedUp(x)) return tx('cut_look');
  const n = into.length;
  return run(n > 4 ? tx('cut_number', { n }) : tx('cut_into', { notes: into.join(' ') }), ['first', 'drop'].includes(sent.do) && tx(`cut_${sent.do}`, { n, press: PRESS[sent.do] }));
}
/** Null as long as a press that had no reply can still arrive; else what to tell him, '' when there is nothing to tell. */
function dead(x, sent) {
  const lost = (why) => tx('press_lost', { press: PRESS[sent.do], why });
  if (there(x, sent.do)) return '';
  if (sent.do === 'ok' && x.can.includes('ok') && x.last !== sent.seen) return lost(tx('since_words'));
  if (cutUp(x, sent)) return lost(cutUp(x, sent));
  if (x.thread.some((e) => isHis(e) && e.id > sent.seen)) return lost(tx('since_yours'));
  return x.can.includes(sent.do) ? null : lost(tx(x.state === 'done' || x.state === 'kept' ? 'since_result' : 'since_changed'));
}
/** A new reading: his lost tries are looked for in it. */
function take() {
  if (!kit.state().notes) return;
  if (pile.to.sent && pile.to.mode !== 'saving') { const came = arrived(pile.to.sent); if (came) landed(pile.to.sent.items, came); }
  for (const x of all()) {
    const u = my(x.id), was = known.get(x.id), reply = u.say.sent, press = u.press.sent;
    if (was && x.thread.some((e) => !isHis(e) && e.id > was.last)) u.since = tick();
    if (reply) {
      const came = x.thread.find((e) => e.request_id === reply.request_id) || x.thread.find((e) => reply.after.includes(e.request_id) && e.text === reply.text && !e.text.includes(MASKED));
      if (came) replied(x.id, reply.text, came);
    }
    const hit = press && x.thread.find((e) => e.request_id === press.request_id);
    if (hit) pressed(x, press.do, hit);
    else if (press) { const why = dead(x, press); if (why !== null) missedPress(x.id, press, why); }
  }
  known = new Map(all().map((x) => [x.id, x]));
}
/** Another tab of this browser: both show the same words. */
function heard(key, text) {
  const [, what, id] = /^board\.note\.(draft|apart)(?:\.(\d+))?$/.exec(key) || [];
  if (what === 'apart') pile.apart = text === '1';
  else if (what && id) { if (my(Number(id)).say.mode !== 'saving') my(Number(id)).draft = text; }
  else if (what && pile.to.mode !== 'saving') pile.draft = text;
}

// ─── Saving ──────────────────────────────────────────────────────────

/** This pile is on the disk. What he has written since stays. */
function landed(items, came, reply) {
  const numbers = [...pile.to.sent.after, pile.to.sent.request_id], now = read('draft');
  over(pile.to);
  opened.add('work:idle'); // also show the new task when the waiting list was folded
  if (same(pieces(), items)) pile.draft = '';
  if (now && !same(split(now), items) && now.trim() !== items[0]) { if (!pile.draft) pile.draft = now; } else keep('draft', pile.draft);
  if (pile.draft) { pile.past = numbers; keep('past', JSON.stringify(numbers)); } else emptied();
  const extra = reply ? reply.came.filter((x) => !came.some((c) => c.id === x.id)) : [];
  pile.flash = { at: Math.max(...came.map((x) => x.at)), ids: came.map((x) => x.id), again: reply?.already.length || 0, extra: extra.map((x) => x.id), stays: !!pile.draft, texts: items, leaveAt: linger() };
}
/** It was not saved. What he has written on in another tab meanwhile (heard() held it back) is his newest: it comes into this box too.
    With nothing stored his words here stay, for a browser may store nothing. */
const newest = (key, here) => read(key) || here;
function emptied() { Object.assign(pile, { apart: false, past: [] }); keep('apart', ''); keep('past', ''); }
function replied(id, text, event) {
  const u = my(id), now = read(`draft.${id}`);
  over(u.say);
  if (u.bad) keep(`press.${id}`, '');
  if (u.draft.trim() === text) u.draft = now.trim() === text ? '' : now;
  keep(`draft.${id}`, u.draft);
  Object.assign(u, { open: !!u.draft, bad: '', flash: { do: 'reply', at: event.at }, leaveAt: linger() });
}
function pressed(x, what, event) {
  const u = my(x.id);
  over(u.press);
  Object.assign(u, { bad: '', flash: { do: what, at: event.at, place: x.place }, leaveAt: linger() });
}
/** His press did not count. The try stays on this device until he has had the sentence in sight: a page that is loaded again
    before that says it again. */
function missedPress(id, sent, why) {
  const u = my(id);
  over(u.press);
  if (why) keep(`press.${id}`, JSON.stringify(sent));
  Object.assign(u, { bad: why, told: false, leaveAt: linger() });
}
/** Send a try and learn what became of it: {got} | {changed: item} | null. Only {got} is saved. */
async function post(w, sent) {
  Object.assign(w, { sent, mode: 'saving', why: '', unsure: false });
  keep(w.name, JSON.stringify(sent));
  let why = '', unsure = false, out = null;
  try {
    const { res, body } = await ask('/api/note', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(sent) });
    if (res.status === 200 && (sent.do === 'add' ? body?.items?.length : body?.saved?.id && body.item)) out = { got: body };
    else if (res.status === 409 && body?.error === 'changed' && body.item) out = { changed: body.item };
    else if (SAYS[body?.error]) why = SAYS[body.error];
    else if (res.status === 401 || res.status === 403) { why = (body?.detail || REFUSED).replace(/[。.]$/, ''); unsure = w.doubt; }
    else { why = tx('why_server', { status: res.status }); unsure = true; }
  } catch (e) { why = e.message; unsure = true; }
  kit.sent();
  if (!out) {
    Object.assign(w, { mode: 'failed', why, unsure, doubt: w.doubt || unsure });
    if (!unsure) keep(w.name, '');
    $('say').textContent = tx(unsure ? 'unsure' : 'unsaved', { why });
  }
  return out;
}
/** The try to send for these words: the same one again, or a new one that names those before it. In another tab one may be on its way. */
function next(w, body, equal, past = []) {
  const before = tried(w.name) || w.sent;
  if (before && equal(before)) return before;
  return { ...body, request_id: uuid(), after: before ? [...before.after, before.request_id] : past };
}
/** Draw what became of it. Where he pressed stays in its place, unless he has gone on to write elsewhere. */
function settle(node, keyed, to) {
  const typing = typingIn(), near = typing && !node.contains(typing) ? typing : inSight(node) ? node : null;
  const kept = node.contains(document.activeElement) || document.activeElement === document.body;
  keepStill(render, near, SLIP);
  if (near === node) {
    const top = node.getBoundingClientRect().top;
    const says = node.querySelector('.status')?.getBoundingClientRect();
    if (top < 16 && !(says?.height && says.top >= 16)) byHand(() => scrollBy(0, top - 16)); // it has become one line, above the window
    tellLow(node.querySelector('.status .bad'), node.querySelector('button'));
  }
  if (keyed && kept && node.isConnected) focusOn(to() || node.querySelector('textarea'));
  poll();
}
async function add(node, keyed) {
  const items = pieces(), w = pile.to;
  if (w.mode === 'saving' || !items.length || trouble(items)) return;
  await sendPile(node, keyed, next(w, { do: 'add', items }, (b) => same(b.items, items), pile.past));
}
async function sendPile(node, keyed, sent) {
  pile.flash = null;
  const going = post(pile.to, sent);
  if (keyed) node.querySelector('.status').focus({ preventScroll: true });
  keepStill(render, node, SLIP);
  const { got } = await going || {};
  if (got) {
    put([...new Map([...got.came, ...got.items].map((x) => [x.id, x])).values()].sort((a, b) => a.place - b.place));
    landed(sent.items, got.items, got);
    $('say').textContent = tx('pile_saved', { at: clock(pile.flash.at), n: got.items.length });
  } else pile.draft = newest('draft', pile.draft);
  settle(node, keyed, () => node.querySelector(got ? 'textarea' : 'button'));
}
async function reply(id, node, keyed) {
  const u = my(id), text = u.draft.trim(), w = u.say;
  if (w.mode === 'saving' || !seen(text) || size(text) > MAX_TEXT) return;
  await sendReply(id, node, keyed, next(w, { do: 'reply', note: id, text }, (b) => b.text === text));
}
async function sendReply(id, node, keyed, sent) {
  const u = my(id);
  u.flash = null;
  const going = post(u.say, sent);
  if (keyed) node.querySelector('.status').focus({ preventScroll: true });
  keepStill(render, node, SLIP);
  const { got } = await going || {};
  if (got) {
    put([got.item]);
    replied(id, sent.text, got.saved);
    $('say').textContent = tx('saved', { at: clock(got.saved.at) });
  } else u.draft = newest(`draft.${id}`, u.draft);
  settle(node, keyed, () => node.querySelector(got ? 'textarea, [data-act="reply"]' : '.retry, .slot button') || node.querySelector('.status'));
}
async function press(x, what, node, keyed) {
  const u = my(x.id), w = u.press;
  if (w.mode === 'saving') return;
  const sent = w.sent?.do === what && w.sent.note === x.id && w.doubt ? w.sent : { do: what, request_id: uuid(), note: x.id, seen: x.last };
  if (sent !== w.sent) w.doubt = false;
  Object.assign(u, { flash: null, bad: '' });
  const going = post(w, sent);
  if (keyed) node.querySelector('.status').focus({ preventScroll: true });
  keepStill(render, node, SLIP);
  const out = await going;
  if (out) {
    const now = out.got?.item || out.changed;
    known.set(x.id, x);
    put([now]);
    if (out.got) { pressed(now, what, out.got.saved); $('say').textContent = tx('saved', { at: clock(out.got.saved.at) }); }
    else {
      const ended = spot(now) === 'over';
      const why = there(now, what) ? '' : tx('not_counted', { why: cutUp(now, sent) || tx(ended ? 'just_changed' : spot(now) === spot(x) ? 'new_words_look' : 'just_changed_look') });
      missedPress(x.id, sent, why);
      if (why) $('say').textContent = why;
    }
    known.set(x.id, now);
  }
  settle(node, keyed, () => node.querySelector(out ? '[data-act="reply"]' : '.retry'));
}
/** What says 已记下 goes when he does not see it go: the rule of leave() in app.js. What says that a press did not count
    stays until he has had it in sight. */
function leave() {
  let gone = false;
  const unseen = (n) => { const r = n?.getBoundingClientRect(); return document.hidden || !r?.height || r.bottom <= 0 || r.top >= innerHeight; };
  if (pile.flash && Date.now() > pile.flash.leaveAt && unseen($('note-new'))) { pile.flash = null; gone = true; }
  for (const id of asked) {
    const u = my(id), row = $('asks').querySelector(`[data-note="${id}"]`);
    if (spot(noteOf(id) || {}) === 'ask' || Date.now() < u.leaveAt || u.open || busyWith(u) || u.press.mode === 'failed') continue;
    if (unseen(row) && !row?.querySelector(':focus-visible')) { asked.delete(id); gone = true; }
  }
  for (const [id, u] of mine) {
    if (!(u.flash || u.bad)) continue;
    const row = document.querySelector(`.view:not([hidden]) [data-note="${id}"]`);
    if (u.bad && !u.told) {
      if (!unseen(row?.querySelector('.status .bad'))) { Object.assign(u, { told: true, leaveAt: linger() }); keep(`press.${id}`, ''); }
      continue;
    }
    if (Date.now() < u.leaveAt || u.open || u.press.mode !== 'idle') continue;
    if (!unseen(row) || row?.querySelector(':focus-visible')) continue;
    Object.assign(u, { flash: null, bad: '' });
    gone = true;
  }
  return gone;
}
const busy = (mode) => [pile.to, ...[...mine.values()].flatMap((u) => [u.say, u.press])].some((w) => mode.includes(w.mode));
const busyWith = (u) => [u.say, u.press].some((w) => w.mode === 'saving');
const saving = () => busy(['saving']);
/** Something of his is on this page that a new version of it may not take away yet. */
const waiting = () => busy(['saving', 'failed']) || !!pile.flash || (!!pile.draft && !read('draft')) || [...mine].some(([id, u]) => u.open || u.flash || u.bad || (u.draft && !read(`draft.${id}`)));

// ─── The words of an outcome ─────────────────────────────────────────

const mark = (text) => h('p', { class: 'bad' }, h('b', { 'aria-hidden': 'true' }, '! '), text);
const good = (...text) => h('p', { class: 'good' }, '✓ ', ...text);
const plain = (cls, label, onclick, act) => h('button', { type: 'button', class: `btn ${cls}`, 'data-act': act, onclick: (e) => { if (!stray(e)) onclick(e.detail === 0, e); } }, label);
const jump = (id) => h('a', { href: `/notes/${id}`, class: 'px' }, `#${id}`);

// ─── The box on top ──────────────────────────────────────────────────

/** What is wrong with these notes, before anything is sent. */
function trouble(items) {
  const long = items.findIndex((t) => size(t) > MAX_TEXT), sum = items.reduce((n, t) => n + size(t), 0);
  if (items.length > MAX_ITEMS) return tx('pile_many', { max: MAX_ITEMS, n: items.length });
  if (long >= 0) return tx(items.length > 1 ? 'item_long' : 'only_long', { i: long + 1, max: MAX_TEXT, n: size(items[long]) });
  return sum > MAX_PILE ? tx('pile_long', { max: MAX_PILE, n: sum }) : '';
}
function pileBox() {
  const write = () => {
    pile.draft = area.value;
    keep('draft', pile.draft.trim() ? pile.draft : '');
    if (!pile.draft.trim()) emptied();
    if (pile.flash) pile.flash = null; // he goes on: the next pile
    fit(area);
    node.patch();
  };
  const area = h('textarea', { id: 'note-new', rows: 3, 'aria-label': tx('note_box'), 'aria-describedby': 'note-count note-hint', placeholder: tx('note_invite'), onkeydown: (e) => sends(go)(e), oninput: write });
  const go = plain('primary', tx('leave_note'), (keyed) => add(node, keyed));
  go.setAttribute('aria-keyshortcuts', KEYS);
  const count = h('p', { id: 'note-count', class: 'count' });
  const turn = plain('ghost', '', () => { pile.apart = !pile.apart; keep('apart', pile.apart ? '1' : ''); byHand(node.patch); }, 'apart');
  const hint = h('p', { class: 'hint bad', id: 'note-hint' }), status = h('div', { class: 'status', tabindex: '-1' });
  const node = h('div', { class: 'pile' }, area, h('div', { class: 'send' }, go, keys(), count, turn, hint), status);
  area.value = pile.draft;
  node.patch = () => {
    const w = pile.to, lines = split(pile.draft), items = pieces(), wrong = trouble(items), again = w.mode === 'failed' && same(w.sent.items, items), holds = (sent) => items.some((t) => sent.includes(t));
    if (area.value !== pile.draft) { area.value = pile.draft; fit(area); }
    area.readOnly = w.mode === 'saving';
    go.textContent = tx(again ? 'retry' : 'leave_note');
    go.disabled = w.mode === 'saving' || !items.length || !!wrong;
    const many = lines.length > 1;
    count.hidden = turn.hidden = !many;
    one(count, many ? items.length : null, (n) => h('span', {}, txn('becomes', { n: figures(n) }, n)), false);
    turn.textContent = pile.apart ? tx('as_one') : tx('as_many', { n: lines.length });
    turn.disabled = w.mode === 'saving';
    hint.hidden = !wrong;
    hint.textContent = wrong;
    one(status, w.mode === 'saving' ? { is: 'saving' } : w.mode === 'failed' ? { is: 'failed', why: w.why, unsure: w.unsure, again, some: holds(w.sent.items), empty: !items.length, n: w.sent.items.length } : pile.flash && { is: 'flash', ...pile.flash, some: holds(pile.flash.texts), leaveAt: 0 }, (o) => pileSays(o, node), false);
  };
  return node;
}
function pileSays(o, node) {
  if (o.is === 'saving') return h('p', { class: 'busy' }, loader(), tx('saving'));
  if (o.is === 'failed') {
    const how = o.unsure ? 'unsure' : 'unsaved';
    if (o.empty) return h('div', { class: 'notice' }, mark(tx(`pile_${how}`, { n: o.n, why: o.why })), h('div', { class: 'options' },
      plain('', tx('retry'), (keyed) => sendPile(node, keyed, pile.to.sent)), plain('ghost', tx('drop_pile'), () => { over(pile.to); byHand(render); })));
    return mark(run(tx(`words_${how}`, { why: o.why }), !o.unsure ? tx('all_there') : o.again ? tx('retry_once', { button: tx('retry') }) : tx(o.some ? 'some_there' : 'maybe_there', { n: o.n, button: tx('leave_note') })));
  }
  const inRow = o.ids.every((id, i) => !i || id === o.ids[i - 1] + 1) && o.ids.length > 3;
  return h('div', {}, good(txn('pile_list', { at: clock(o.at), n: o.ids.length, notes: h('span', {}, inRow ? txn('from_to', { from: jump(o.ids[0]), to: jump(o.ids.at(-1)) }) : o.ids.map((id) => [jump(id), ' '])) })),
    o.stays ? h('p', {}, run(tx('box_changed'), tx(o.some ? 'not_twice' : 'will_add', { button: tx('leave_note') }))) : null,
    o.again ? h('p', { class: 'meta' }, tx('were_there', { n: o.again })) : null,
    o.extra.length ? h('p', {}, txn('came_too', { notes: h('span', {}, o.extra.map((id) => [jump(id), ' '])), press: PRESS.drop })) : null);
}

// ─── One note ────────────────────────────────────────────────────────

const full = (text, k, cls = 'what') => (size(text) <= FOLD ? h('div', { class: cls }, text)
  : h('details', { class: `told ${cls}`, 'data-k': k }, h('summary', {}, h('span', { class: 'begin' }, `${[...text].slice(0, FOLD - 100).join('')}…`), h('span', { class: 'open' }, tx('see_text')), h('span', { class: 'open shut' }, tx('fold'))), h('div', {}, text)));
const cardOf = (id) => { const s = kit.state(); return s.cards.find((c) => c.id === id) || s.decided.find((c) => c.id === id); };
const toCard = (id, title, more) => h('a', { href: '#/', ...more, onclick: (e) => lead(e, () => {
  const at = () => document.querySelector(`:is(#cards, #decided) [data-card="${CSS.escape(id)}"]`);
  if (!at()) { $('find').value = ''; opened.add('decided'); byHand(render); } // an older one of those he has answered
  goTo(at());
}) }, h('span', { class: 'to' }, title), arrow());
/** One line of the talk. His own stand as his words do everywhere on this page, ours on a ground of their own. */
function line(e, x) {
  if (e.kind in PRESS) return h('p', { class: 'meta tap' }, `${tx('you_pressed', { press: PRESS[e.kind] })} · ${when(e.at)}`);
  if (e.kind === 'reply') return h('div', { class: 'said' }, h('p', { class: 'meta' }, `${tx('you')} · ${when(e.at)}`), quote({ id: e.id, text: e.text }));
  if (e.kind === 'pick') return h('p', { class: 'meta tap' }, `${tx(x.picks.some((p) => p.card === e.card && p.id < e.id) ? 'picked_again' : 'picked', { label: e.label })}${x.picks.some((p) => p.card !== e.card) ? tx('in_brackets', { text: e.title }) : ''} · ${when(e.at)}`);
  const card = e.card && (cardOf(e.card) || (x.card?.id === e.card ? x.card : null));
  const closed = e.card && card?.state !== 'open', picked = closed && x.picks.findLast((p) => p.card === e.card);
  const words = [full(e.text, `ours:${e.id}`, 'words'), e.link ? h('p', { class: 'links' }, link(e.link.url, e.link.label)) : null];
  return h('div', { class: 'ours' }, h('p', { class: 'meta' }, tx('assistant'), ' · ', closed ? '' : SAID[e.kind] + ' · ', when(e.at)),
    closed ? [h('p', { class: 'words' }, picked ? tx('mail_picked', { label: picked.label }) + ' · ' + when(picked.at) : tx('card_gone')),
      h('details', { 'data-k': 'request-' + e.id }, h('summary', { class: 'meta' }, tx('mail_original')), words)] : words,
    card?.state === 'open' ? h('p', { class: 'links' }, tx('choose'), toCard(e.card, card.title)) : null);
}
/** What is worth a line, with what he chose on its cards; the notes split off stand in the head. */
const talk = (x) => [...x.thread.filter((e) => (e.text && e.kind !== 'split') || e.kind in PRESS), ...x.picks.map((p) => ({ ...p, kind: 'pick' }))].sort((a, b) => a.at - b.at);
/** What he said or chose since we last wrote here, the newest first. A choice that a lane has taken up on the question itself was read there. */
function unheard(x) {
  const ours = x.thread.findLast((e) => !isHis(e))?.at || 0, picks = x.picks.filter((p) => p.at > ours).reverse();
  const picked = picks.find((p) => !['taken', 'done'].includes(cardOf(p.card)?.state)), said = x.thread.findLast((e) => e.kind === 'reply' && e.at > ours);
  if (picked && !(said?.at > picked.at)) return tx('picked_unseen', { label: picked.label });
  if (said || !picks.length) return tx('heard_unseen');
  const [{ card, label }] = picks;
  return h('span', {}, txn('picked_then', { label, what: cardOf(card).state === 'taken' ? tx('taken') : toCard(card, tx('done')) }));
}
/** Where it stands, never more than is true. */
function stand(x) {
  const heardYou = x.unread ? unheard(x) : '';
  if (x.state === 'doing') return [tx('begun_at', { when: when(x.since) }), heardYou];
  if (spot(x) === 'line') return [x.state === 'new' ? '' : heardYou]; // whether we have seen it stands in the head
  if (x.state === 'closed') return [`${usedUp(x) ? tx('became_others') : PRESS.ok} · ${when(x.since)}`];
  if (x.state === 'withdrawn') return [`${PRESS.drop} · ${when(x.since)}`];
  return [];
}
function noteRow({ item, at = '' }) {
  const id = item.id, body = h('div', at ? {} : { class: 'mail-body', tabindex: '0' }), acts = h('div', { class: 'acts' }), status = h('div', { class: 'status', tabindex: '-1' }), under = h('div', { class: 'slot' });
  const node = h('li', { class: 'note', 'data-note': id }, body, acts, status, under);
  let box = null, shownLast = item.last; // a press answers the words on the screen: they wait while he has some of them marked
  const toggle = (open) => {
    const u = my(id);
    if (u.say.mode === 'saving') return;
    u.open = open;
    if (!open) u.leaveAt = linger();
    byHand(() => {
      render();
      if (open) { box.area.focus(); box.querySelector('.send').scrollIntoView({ block: 'nearest' }); } // not every browser shows the button too
    });
    if (!open) focusOn(acts.querySelector('[data-act="reply"]'));
  };
  node.toggle = toggle;
  node.patch = ({ item: x }) => {
    const u = my(id), end = spot(x) === 'over' && !at, rests = at && spot(x) !== 'ask', hold = u.press.mode === 'saving';
    node.classList.toggle('news', spot(x) === 'news' || x.state === 'asking');
    const data = { ...x, last: 0, can: 0, day: kit.today(), cards: x.thread.filter((e) => e.card).map((e) => [cardOf(e.card)?.state, cardOf(e.card)?.title, cardOf(e.card)?.answer?.label]) };
    one(body, data, () => (at ? askBody(x) : liveBody(x)));
    if (body.rows.get('one')?.sig === JSON.stringify(data)) shownLast = x.last;
    // The frame is for the step that is due: his words, his choice on the card, or 知道了.
    const press1 = x.can.map((k) => ({ k, label: PRESS[k], main: k === 'ok' })), say = { k: 'reply', label: tx(end || rests ? 'say_again' : 'reply'), main: spot(x) === 'ask' };
    const can = rests ? [say] : x.can.includes('ok') ? [...press1, say] : [...(spot(x) === 'pick' ? [{ k: 'card', card: x.card }] : []), say, ...press1];
    sync(acts, at ? can : can.filter((c) => c.k !== 'reply'), (c) => c.k, (c) => (c.card ? toCard(c.card.id, tx('go_choose'), { class: 'btn', 'data-act': 'card', 'aria-label': tx('go_choose_card', { title: c.card.title }) }) : plain(c.main ? '' : 'ghost', c.label, (keyed, e) => {
      if (c.k === 'reply') return toggle(!my(id).open);
      if (c.k === 'ok' && tick() - my(id).since < READ) return missed(e, tx('not_counted', { why: tx('new_words_look') }));
      return press({ ...noteOf(id), last: shownLast }, c.k, node, keyed);
    }, c.k)), false);
    for (const b of acts.querySelectorAll('button')) {
      b.disabled = hold;
      if (b.dataset.act === 'reply') b.setAttribute('aria-expanded', String(u.open));
    }
    const left = at && !u.open && (u.say.sent || u.draft.trim());
    one(status, hold ? { is: 'saving' }
      : u.press.mode === 'failed' ? { is: 'failed', what: PRESS[u.press.sent.do], why: u.press.why, unsure: u.press.unsure }
      : u.bad ? { is: 'bad', text: u.bad }
      : left ? { is: 'left', lost: !!u.say.sent }
      : u.flash ? { is: 'flash', ...u.flash, over: end } : null, (o) => rowSays(o, id, node), false);
    if ((!at || u.open) !== !!box) { box = !at || u.open ? replyBox(id, node, at ? () => toggle(false) : backToList, at) : null; under.replaceChildren(...(box ? [box] : [])); if (box) fit(box.area); }
    box?.patch();
  };
  return node;
}
/** Its number and when he wrote it; at the right, always in the same place, where it stands. */
function head(x) {
  return h('div', { class: 'top-line' }, h('p', { class: 'meta' }, h('span', { class: 'px no' }, `#${x.id}`), ` · ${when(x.at)}`, x.from ? [' · ', txn('cut_from', { note: jump(x.from) })] : null, x.into.length ? [' · ', tx('was_cut'), ' ', x.into.map((n) => [jump(n), ' '])] : null), h('p', { class: 'at', 'data-is': spot(x) }, nameOf(x)));
}
function talkOf(x, more = TALK) {
  const list = talk(x), before = list.length > more + 1 ? list.slice(0, -more) : [];
  return list.length ? h('div', { class: 'talk' },
    before.length ? h('details', { class: 'told before', 'data-k': 'before' }, h('summary', { class: 'meta' }, h('span', { class: 'open' }, tx('before_these', { n: before.length })), h('span', { class: 'open shut' }, tx('fold'))), before.map((e) => line(e, x))) : null,
    list.slice(before.length).map((e) => line(e, x))) : null;
}
function liveBody(x) {
  const over = spot(x) === 'over', s = stand(x).filter(Boolean);
  return h('div', {}, head(x), full(x.text, 'text'), talkOf(over && x.thread.at(-1)?.kind in PRESS ? { ...x, thread: x.thread.slice(0, -1) } : x), s.length ? h('p', { class: 'stand' }, s.flatMap((t, i) => (i ? [' · ', t] : t))) : null);
}
function rowSays(o, id, node) {
  const u = my(id);
  if (o.is === 'saving') return h('p', { class: 'busy' }, loader(), tx('saving'));
  if (o.is === 'bad') return mark(o.text);
  if (o.is === 'left') return h('p', { class: 'meta' }, tx(o.lost ? 'reply_lost' : 'reply_draft'));
  if (o.is === 'failed') return h('div', { class: 'notice' }, mark(run(tx(o.unsure ? 'press_unsure' : 'press_unsaved', { press: o.what, why: o.why }), o.unsure && tx('retry_once', { button: tx('retry') }))),
    h('div', { class: 'options' }, plain('retry', tx('retry'), (keyed) => press(noteOf(id), u.press.sent.do, node, keyed)), plain('ghost', tx('never_mind'), () => { over(u.press); byHand(render); })));
  return good(tx({ first: o.place === 1, drop: o.over, ok: o.over }[o.do] ? `saved_${o.do}` : 'saved', { at: clock(o.at) }));
}
function replyBox(id, node, shut, at) {
  const u = my(id), uid = `note-say-${at}${id}`; // the same note can stand in 需要你 too
  const area = h('textarea', { id: uid, rows: 1, 'aria-describedby': `${uid}-hint`, onkeydown: (e) => sends(go)(e), oninput: () => { u.draft = area.value; keep(`draft.${id}`, u.draft.trim() ? u.draft : ''); fit(area); box.patch(); } });
  const label = h('label', { for: uid }), go = plain(at ? '' : 'primary', '', (keyed, e) => {
    if (tick() - u.since < READ) return missed(e, tx('not_counted', { why: tx('new_words_look') })); // what he wrote answers the words before
    return reply(id, node, keyed);
  }), cancel = plain('ghost', tx('no_words'), () => shut());
  go.setAttribute('aria-keyshortcuts', KEYS);
  const hint = h('p', { class: 'hint', id: `${uid}-hint` }), status = h('div', { class: 'status', tabindex: '-1' });
  const box = h('div', { class: 'panel', onkeydown: (e) => { if (at && e.key === 'Escape' && !e.isComposing) shut(); } }, label, area, h('div', { class: 'send' }, go, keys(), at ? cancel : null, hint), status);
  box.area = area;
  area.value = u.draft;
  box.patch = () => {
    const w = u.say, x = noteOf(id), text = u.draft.trim(), long = size(text) > MAX_TEXT, again = w.mode === 'failed' && w.sent.text === text;
    if (area.value !== u.draft) { area.value = u.draft; fit(area); }
    area.readOnly = cancel.disabled = w.mode === 'saving';
    label.textContent = tx(x.state === 'asking' ? 'box_answer' : ['done', 'kept', 'closed', 'withdrawn'].includes(x.state) ? 'box_reopen' : 'box_more');
    go.textContent = tx(again ? 'retry' : 'send');
    go.classList.toggle('retry', again);
    go.disabled = w.mode === 'saving' || !seen(text) || long;
    hint.hidden = !long;
    hint.classList.toggle('bad', long);
    hint.textContent = long ? tx('too_long', { max: MAX_TEXT, n: size(text) }) : '';
    one(status, w.mode === 'saving' ? { is: 'saving' } : w.mode === 'failed' ? { is: 'failed', why: w.why, unsure: w.unsure, again, empty: !seen(text) } : null, (o) => {
      if (o.is === 'saving') return h('p', { class: 'busy' }, loader(), tx('saving'));
      const how = o.unsure ? 'unsure' : 'unsaved';
      if (o.empty) return h('div', { class: 'notice' }, mark(tx(`reply_${how}`, { why: o.why })), h('div', { class: 'options' }, plain('retry', tx('retry'), (keyed) => sendReply(id, node, keyed, u.say.sent)), plain('ghost', tx('drop_words'), () => { over(u.say); shut(); })));
      return mark(run(tx(`words_${how}`, { why: o.why }), !o.unsure ? tx('words_there') : o.again ? tx('retry_once', { button: tx('retry') }) : tx('reply_twice')));
    }, false);
  };
  return box;
}

// ─── The same question in 需要你 ─────────────────────────────────────

/** A note that waits for his words stands with the questions too, and is counted there and nowhere else. It is the same
    note: what he answers in one place is answered in the other. The row he sees stays under his eyes and says what became
    of it, until he does not see it go (leave()). */
const asked = new Set(); // in the order in which they came: asking again moves nothing
/** 先做这条 and a split say nothing about a question: it goes on waiting. */
const ENDS_NOTHING = ['asking', 'split', 'first'];
/** The questions that wait together, the oldest first: a second one does not take the first one's place. His words end them, and so
    does any other word of ours: we have found it out. One whose card he has answered is not asked any more. */
function questions(x) {
  const till = x.thread.findLastIndex((e) => e.kind === 'asking'), from = x.thread.slice(0, till + 1).findLastIndex((e) => !ENDS_NOTHING.includes(e.kind));
  return x.thread.slice(from + 1, till + 1).filter((e, i, l) => e.kind === 'asking' && (i === l.length - 1 || !e.card || cardOf(e.card)?.state === 'open'));
}
const question = (x) => questions(x).map((e) => e.text).filter(Boolean).join('\n\n') || x.text;
/** He has said something since we asked last, or called it off. */
const answered = (x) => x.thread.slice(x.thread.findLastIndex((e) => e.kind === 'asking') + 1).some((e) => isHis(e) && e.kind !== 'first');
function asks() {
  if ($('asks').closest('.view').hidden) asked.clear();
  for (const x of all().filter((y) => spot(y) === 'ask' && !asked.has(y.id)).sort((a, b) => a.since - b.since || a.id - b.id)) asked.add(x.id);
  return [...asked].map(noteOf).filter(Boolean);
}
/** The titles for the list on top of 需要你: the first line of what we ask. done: he has answered. gone: it does not wait any more, and not by his words. */
const titles = () => asks().map((x) => { const [line] = question(x).trim().split('\n'); return { id: x.id, title: size(line) > 80 ? `${[...line].slice(0, 80).join('')}…` : line, done: spot(x) !== 'ask' && answered(x), gone: spot(x) !== 'ask' && !answered(x) }; });
function askBody(x) {
  const them = questions(x), e = them.at(-1), last = x.thread.findLast(isHis), mineIs = size(x.text) > 120 ? `${[...x.text].slice(0, 120).join('')}…` : x.text;
  return h('div', {}, h('p', { class: 'meta' }, e ? `${tx('asks_you')} · ${when(e.at)}` : null), full(question(x), 'asks', `what q${size(question(x)) > 80 ? '' : ' brief'}`), them.filter((t) => t.link).map((t) => h('p', { class: 'links' }, link(t.link.url, t.link.label))),
    h('p', { class: 'meta yours' }, txn('you_wrote', { note: jump(x.id), text: mineIs })),
    spot(x) === 'ask' ? null : h('p', { class: 'stand' }, spot(x) === 'pick' ? [tx('choose_now'), toCard(x.card.id, x.card.title)] : !answered(x) ? tx('no_reply_due') : last?.kind === 'drop' ? tx('you_pressed', { press: PRESS.drop }) : tx('replied')));
}
function renderAsks() {
  if (!kit.state().notes) return;
  const list = asks(), n = list.filter((x) => spot(x) === 'ask').length; // named like the groups of the cards: these are none of them
  sync($('asks'), [...(list.length ? [{ group: tx('view_notes'), n }] : []), ...list.map((item) => ({ item, at: 'need' }))], (i) => i.group || i.item.id,
    (i) => (i.group ? h('li', { class: 'group' }, h('h3', { 'data-section': i.group, 'data-count': i.n }, i.group, i.n ? [' ', h('span', { class: 'px' }, i.n)] : null)) : noteRow(i)));
}

// ─── One list and one conversation ──────────────────────────────────

const nameOf = (x) => (spot(x) === 'line' && x.place ? tx(x.state === 'new' ? 'place_new' : x.unread ? 'place' : 'place_seen', { place: x.place }) : GROUPS.find(([g]) => g === spot(x))[1]);
const group = (x) => x.state === 'asking' ? 'wait' : spot(x) === 'news' ? 'results' : spot(x) === 'over' ? 'finished' : 'active';
const warning = (x) => my(x.id).bad && !my(x.id).told;
const groups = { wait: tx('mail_wait'), results: tx('note_news'), active: tx('mail_active'), finished: tx('mail_finished') };
function subject(x) {
  if (x.title) return x.title;
  const words = [...x.text.trim().replace(/\s+/g, ' ')];
  return words.length > 18 ? words.slice(0, 18).join('') + '…' : words.join('');
}
const latest = (x) => {
  const e = x.thread.findLast((m) => m.text || m.kind in PRESS), p = x.picks.at(-1);
  if (p && p.at >= (e?.at || x.at)) return { at: p.at, text: tx('mail_picked', { label: p.label }) };
  if (e?.card && cardOf(e.card)?.state !== 'open') {
    const choice = x.picks.findLast((pick) => pick.card === e.card);
    return { at: e.at, text: choice ? tx('mail_picked', { label: choice.label }) : tx('card_gone') };
  }
  const who = tx(!e || isHis(e) ? 'you' : 'assistant');
  return { at: e?.at || x.at, text: tx('mail_preview', { who, text: e?.text || PRESS[e?.kind] || x.text }) };
};
const age = (at) => {
  const minutes = Math.floor((kit.now() - at) / 60);
  return minutes < 1 ? tx('mail_now') : minutes < 60 ? tx('mail_minutes', { n: minutes }) : minutes < 1440 ? tx('mail_hours', { n: Math.floor(minutes / 60) }) : tx('mail_days', { n: Math.floor(minutes / 1440) });
};
const matches = (x, find) => !find || '#' + x.id === find || [x.title, x.text, ...x.thread.flatMap((e) => [e.text, e.link?.label]), ...x.picks.flatMap((p) => [p.label, p.title])].some((s) => s?.toLowerCase().includes(find));
// Only the lane can send new mail. A choice or a reply of his changes the order
// at the next sort, without announcing his own words back to him.
const stamp = (x) => [x.say?.id, x.card?.state === 'closed' && x.card.id].filter(Boolean).join('/');
const selected = () => /^\/?notes\/(\d+|new)$/.exec(location.hash.slice(1) || location.pathname)?.[1];
const narrow = matchMedia('(max-width: 719.98px)');
let root, current, first, here = false, listTop = 0;
const order = new Map(); // id -> last activity at the last explicit sort
function sortMail() {
  order.clear();
  const rows = all().map((x) => ({ id: x.id, at: latest(x).at, version: stamp(x), group: group(x) }));
  for (const row of rows.sort((a, b) => b.at - a.at || b.id - a.id)) order.set(row.id, row);
}
function focusList() {
  const a = root.list.querySelector('[data-id="' + current + '"]') || root.list.querySelector('[aria-current]');
  if (a?.getClientRects().length) { a.focus({ preventScroll: true }); a.scrollIntoView({ block: 'nearest' }); }
  else root.find.focus({ preventScroll: true });
}
function backToList() {
  if (selected()) { first = current; kit.visit('/notes', true); }
  focusList();
}
function move(e) {
  if (e.isComposing || e.keyCode === 229 || e.altKey || e.metaKey || e.ctrlKey) return;
  if (e.key === 'Escape' && !e.target.matches('input')) { e.preventDefault(); return backToList(); }
  if (!['ArrowDown', 'ArrowUp'].includes(e.key) || e.target.matches('textarea') || !root.list.getClientRects().length) return;
  const rows = [...root.list.querySelectorAll('a[data-id]')], i = rows.indexOf(e.target);
  const to = i < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, i + (e.key === 'ArrowDown' ? 1 : -1)));
  if (rows[to]) { e.preventDefault(); rows[to].focus({ preventScroll: true }); rows[to].scrollIntoView({ block: 'nearest' }); }
}
function build() {
  const box = pileBox(), list = h('div', { id: 'mail-list' }), talk = h('ul', { class: 'mail-talk' });
  const find = h('input', { id: 'note-find', type: 'search', autocomplete: 'off', placeholder: tx('find_all_notes'), 'aria-label': tx('find_all_notes'), oninput: () => { list.scrollTop = 0; renderNotes(); } });
  const refresh = h('button', { type: 'button', id: 'mail-refresh', onclick: () => { sortMail(); renderNotes(); list.scrollTop = 0; focusList(); } }, tx('mail_refresh'));
  const add = h('a', { class: 'btn', href: '/notes/new' }, tx('mail_new'));
  const sections = {};
  for (const [key, label] of Object.entries(groups)) {
    const count = h('span', { class: 'px' }), rows = h('ul', {});
    const fold = key === 'finished';
    const name = fold ? h('button', { type: 'button', 'aria-controls': 'mail-finished', 'aria-expanded': 'false', onclick: () => { root.finished = !root.finished; renderNotes(); } }, label, count) : h('span', {}, label, count);
    const section = h('section', { 'data-group': key }, h('h3', {}, name), rows);
    if (fold) rows.id = 'mail-finished';
    list.append(section);
    sections[key] = { section, rows, count, name };
  }
  const none = h('p', { class: 'empty' }), title = h('h3', { tabindex: '-1', id: 'mail-title' });
  const back = h('button', { class: 'mail-back', type: 'button', onclick: backToList }, tx('mail_back'));
  const folder = h('div', { class: 'mail-folder' }, h('div', { class: 'mail-tools' }, find, add), h('div', { class: 'mail-news' }, refresh, h('span', { class: 'meta' }, tx('mail_keys'))), list);
  const task = h('a', { href: '#/doing', onclick: (e) => {
    const row = () => $('doing').querySelector(`[data-task="${current}"]`);
    const work = kit.currentTasks().find((t) => t.note === current);
    if (work && !row()) opened.add('work:' + work.group);
    lead(e, () => goTo(row()));
  } }, tx('view_doing'));
  const pane = h('section', { class: 'mail-pane', 'aria-labelledby': title.id }, h('div', { class: 'mail-head' }, back, title, task), talk, box);
  root = { box, list, talk, none, find, refresh, sections, folder, pane, title, task, finished: false };
  list.append(none);
  $('notes').append(folder, pane);
  $('notes').addEventListener('keydown', move);
  narrow.addEventListener('change', () => { if (kit.here()) renderNotes(); });
}
function summaryRow(o) {
  return h('li', {}, h('a', { href: '/notes/' + o.id, 'data-id': o.id, 'aria-current': o.on ? 'page' : null, class: o.unread ? 'unread' : '' },
    h('span', {}, h('span', { class: 'mail-subject' }, o.title), h('time', { title: when(o.at) }, o.age)),
    h('span', {}, h('span', { class: 'mail-snippet' }, o.text), h('span', { class: 'mail-state' }, o.state))));
}
/** The latest sentence and the action due always follow the disk. Only an explicit refresh or a
    new visit sorts by time. New rows come last. A question that ended leaves the waiting count now. */
function renderNotes() {
  if (!kit.state().notes) return;
  if (!kit.here()) { if (!document.hidden) here = false; return; }
  if (!root) build();
  const target = selected(), id = Number(target);
  if (!here) { sortMail(); first = null; here = true; }
  const items = new Map(all().map((x) => [x.id, x])), lists = { wait: [], results: [], active: [], finished: [] };
  const find = root.find.value.trim().toLowerCase();
  let changes = false;
  for (const x of items.values()) if (!order.has(x.id)) order.set(x.id, { version: '', group: 'active' });
  for (const [key, before] of order) {
    const x = items.get(key);
    if (!x) continue;
    if (before.version !== stamp(x)) changes = true;
    // Incoming mail stays in its row, even when a session resumes work on a result.
    // Ended questions, finished notes and his own replies change sections immediately.
    const where = group(x);
    if (before.group === 'wait' || before.group === 'finished' || where === 'finished' || x.thread.at(-1)?.kind === 'reply') {
      before.group = where;
    }
    // A failed action must remain visible until he has actually seen the reason.
    if (matches(x, find)) lists[warning(x) && where === 'finished' ? 'active' : before.group].push(x);
  }
  first ??= lists.wait[0]?.id ?? lists.results[0]?.id ?? lists.active[0]?.id;
  const x = items.get(target ? id : narrow.matches ? null : first);
  const changed = !root.talk.firstChild || current !== x?.id;
  if (!root.folder.hidden) listTop = root.list.scrollTop;
  root.folder.hidden = narrow.matches && !!target;
  root.pane.hidden = narrow.matches && !target;
  root.refresh.hidden = !changes;
  root.box.hidden = !!x || !!id;
  root.talk.hidden = !x;
  root.task.hidden = !x || !kit.currentTasks().some((t) => t.note === x.id);
  if (x) {
    current = x.id;
    const body = root.talk.querySelector('.mail-body');
    const end = changed || !body || body.scrollHeight - body.clientHeight - body.scrollTop < 24;
    if (end) keep('read.' + x.id, stamp(x));
    root.title.textContent = subject(x);
    sync(root.talk, [{ item: x }], (i) => i.item.id, noteRow);
    if (end) requestAnimationFrame(() => {
      const scroller = root.talk.querySelector('.mail-body');
      if (current === x.id && scroller) scroller.scrollTop = scroller.scrollHeight;
    });
  } else {
    sync(root.talk, [], () => '', noteRow);
    root.title.textContent = id ? tx('no_such_note', { note: '#' + id }) : tx('mail_new');
    if (!root.box.hidden) root.box.patch();
  }
  for (const [key, rows] of Object.entries(lists)) {
    const s = root.sections[key], fold = key === 'finished';
    s.section.hidden = !rows.length;
    s.count.textContent = rows.length;
    const folded = fold && !root.finished && !find;
    if (fold) { s.name.setAttribute('aria-expanded', String(!folded)); s.name.disabled = !!find; }
    sync(s.rows, folded ? [] : rows.map((item) => {
      const recent = latest(item);
      const unread = warning(item) || !!item.say && read('read.' + item.id) !== stamp(item) && !isHis(item.thread.at(-1));
      return { ...recent, id: item.id, title: subject(item), age: age(recent.at), on: item === x, unread, state: warning(item) ? tx('mail_failed') : nameOf(item) };
    }), (o) => o.id, summaryRow);
  }
  root.none.hidden = Object.values(lists).some((l) => l.length);
  root.none.textContent = find ? tx('not_found', { text: root.find.value.trim() }) : tx('no_notes');
  if (!root.folder.hidden) root.list.scrollTop = listTop;
}
function aim(back) {
  if (!kit.here()) return;
  byHand(renderNotes);
  if (selected() === 'new' && !back) $('note-new').focus({ preventScroll: true });
  else if (selected()) focusOn(root.title);
  else if (back) focusList();
}
/** The notes that led to a question, and what he has already said there while it still asks him. */
const from = (c) => (c.from_notes || []).map((n) => {
  const x = c.state === 'open' && noteOf(n), asked = x && x.thread.findLast((e) => e.card === c.id)?.id;
  return { n, said: !x ? '' : x.state === 'withdrawn' ? 'drop' : x.thread.some((e) => e.kind === 'reply' && e.id > asked) ? 'reply' : '' };
});
const behind = (c) => (c.from_notes?.length ? h('p', { class: 'links' }, from(c).map(({ n, said }) => h('a', { href: `/notes/${n}` }, tx({ drop: 'from_dropped', reply: 'from_replied' }[said] || 'from_note', { note: `#${n}`, press: PRESS.drop })))) : null);

return { render: () => { renderAsks(); renderNotes(); }, titles, take, heard, leave, saving, waiting, aim, from, behind, toCard };
};
(window.boardFiles ||= []).push(document.currentScript.src); // the last line: this file came whole, see app.js
