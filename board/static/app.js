/* The board's page. Everything shown comes from GET /api/state; an answer is
   called saved only after POST /api/say returned it from the disk. All text is
   inserted as text, never as HTML. Order of this file: helpers, network, one
   card's own state, the answer panel, the parts, routes, parts from other files, start.
   Notes stand in notes.js and gets its helpers from here. */
(() => {
'use strict';

/** The texts of the page: `/text.js` brings the table of one language, text/<language>.json. A text is words with {names} in
    them, or {one, other} when a number changes the words; `n` is that number. `tx` gives a string, `txn` what `h` takes, so
    that a node can stand in a sentence. `run` puts whole sentences behind each other. */
const TEXT = window.boardText;
if (!TEXT) { // the table did not come: the service has written these two texts into the page itself
  const at = document.getElementById('offline'), says = document.createElement('p'), again = document.createElement('button');
  again.append(at.dataset.again); again.className = 'btn ghost'; again.type = 'button';
  again.addEventListener('click', () => location.reload());
  says.append(`${at.dataset.lost} `, again); at.replaceChildren(says); at.hidden = false;
  return;
}
const textOf = (key, n) => {
  const words = TEXT[key], text = words && typeof words === 'object' ? words[Number(n) === 1 ? 'one' : 'other'] : words;
  if (typeof text !== 'string') throw new Error(`no text for ${key}`);
  return text;
};
const tx = (key, with_ = {}) => textOf(key, with_.n).replace(/\{(\w+)\}/g, (all, name) => with_[name] ?? '');
const txn = (key, with_, n = with_.n) => textOf(key, n).split(/\{(\w+)\}/).map((s, i) => (i % 2 ? with_[s] : s));
const run = (...texts) => texts.filter(Boolean).join(TEXT.gap);

const POLL = 20000, TIMEOUT = 12000, LINGER = 8000, READ = 3000, SLIP = 600, DOUBLE = 350, KEYBOARD = 1000, AWAY = 600000, OLD = { lanes: 15 * 60 }, MAX_TEXT = 4000, SHOWN = 8, LONG = 160;
const REFUSED = tx('refused_address');
const VIEWS = ['need', 'notes', 'doing', 'next'].map((view) => [view, view === 'need' ? '#/' : `#/${view}`, tx(`view_${view}`)]);
const GO = { doing: tx('go_doing'), next: tx('go_next') };
const $ = (id) => document.getElementById(id);
/** Milliseconds since the page was opened: this one can not be set back like the clock of the device. */
const tick = () => performance.now();

// ─── Building and updating nodes ─────────────────────────────────────

/** h('p', {class: 'x', onclick: f}, 'text', node). Strings become text nodes. */
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(3).filter((k) => k != null && k !== false && k !== ''));
  return el;
}

/** Text with its figures in the pixel face, which has no Chinese. */
const figures = (text) => String(text).split(/(\d[\d:.,]*)/).map((s, i) => (i % 2 ? h('span', { class: 'px' }, s) : s));

function link(url, label, cls) {
  if (!String(url || '').startsWith('https://')) return h('span', { class: cls }, label);
  return h('a', { class: cls, href: url, target: '_blank', rel: 'noopener noreferrer' }, label);
}

const selecting = (node) => {
  const s = getSelection();
  return !!s && !s.isCollapsed && s.rangeCount > 0 && s.getRangeAt(0).intersectsNode(node);
};

/** What makes a control the same one after its row was built again. */
const nameOf = (n) => n.dataset.more || n.dataset.act || n.dataset.choice || n.dataset.ask || n.parentNode?.dataset?.k || n.getAttribute('href') || n.textContent;

let broken = false, lacking = false; // something could not be drawn, or a file of the page did not come or its part did not start; said on top, and the rest goes on
/** One odd row must not stop the tabs, the other questions or a save. */
function guard(fn) { try { fn(); } catch (e) { broken = true; console.error(e); } }

/** Make `parent` hold one node per item, in order. A node whose item did not
    change is not touched, so focus, selection and an open details survive.
    `build` may set node.patch: then the node is kept and patched. A row with words marked by
    the mouse waits; not where an answer is shown, which has to be true: there `spare` is false. */
function sync(parent, items, keyOf, build, spare = true) {
  const old = parent.rows || new Map();
  const rows = new Map();
  for (const item of items) {
    let key = String(keyOf(item));
    while (rows.has(key)) key += '+';
    const sig = JSON.stringify(item);
    let row = old.get(key);
    guard(() => {
      if (row && row.node.patch) {
        row.node.patch(item);
      } else if (!row || (row.sig !== sig && !(spare && selecting(row.node)))) {
        const node = build(item);
        if (row) {
          const held = row.node.contains(document.activeElement) ? nameOf(document.activeElement) : null;
          const open = new Set([...row.node.querySelectorAll('details[open]')].map((d) => d.dataset.k));
          node.querySelectorAll('details').forEach((d) => { d.open = open.has(d.dataset.k); });
          row.node.replaceWith(node);
          if (held) [...node.querySelectorAll('a[href],button,summary')].find((n) => nameOf(n) === held)?.focus({ preventScroll: true });
        }
        row = { node, sig };
        if (node.patch) node.patch(item);
      }
    });
    if (row) rows.set(key, row);
  }
  for (const [key, row] of old) if (!rows.has(key)) row.node.remove();
  // The node with the keyboard stays, the others go around it: a box that is moved loses the next keys.
  const held = [...rows.values()].find((r) => r.node.contains(document.activeElement))?.node;
  let at = parent.firstChild;
  for (const { node } of rows.values()) {
    while (node === held && at !== held) { const next = at.nextSibling; held.after(at); at = next; }
    if (node === at) at = at.nextSibling;
    else parent.insertBefore(node, at);
  }
  parent.rows = rows;
}
const one = (parent, item, build, spare) => sync(parent, item == null ? [] : [item], () => 'one', build, spare);

const ownerOf = (b) => { const { card, note } = b.closest('[data-card],[data-note]')?.dataset || {}; return card || (note ? `#${note}` : ''); };
const aimOf = (b) => `${ownerOf(b)} ${b.dataset.choice || b.dataset.ask || b.textContent}`;
/** The buttons of the questions and the titles on top, and where they stand on the screen. */
function aims() {
  const at = new Map();
  for (const b of document.querySelectorAll('.view:not([hidden]) :is([data-card], [data-note]) button, #toc a')) {
    const r = b.getBoundingClientRect();
    if (r.height) at.set(aimOf(b), { x: r.left, y: r.top, node: b });
  }
  return at;
}
/** Everything that changes the list goes through here. A press on a button that now stands elsewhere
    or is new was aimed at what stood there before, so for a while the button
    takes none: see stray(). What came by itself needs longer to be seen than what he did himself. */
const rest = (key, wait) => restless.set(key, Math.max(restless.get(key) || 0, tick() + wait));
function changing(fn, wait = READ) { // wait: a time, or what says it for one button
  const before = aims(), was = drawnOnce;
  fn();
  for (const [key, b] of was ? aims() : []) {
    const a = before.get(key);
    if (!a || Math.abs(a.x - b.x) > 4 || Math.abs(a.y - b.y) > 4) rest(key, wait.call ? wait(b.node) : wait);
  }
}
const inSight = (n, top = 0) => { const r = n?.getBoundingClientRect(); return !!r?.height && r.bottom > top && r.top < innerHeight; };
/** The open question he is at: the one under the mouse, else of those whose answers are in sight, for there his thumb goes,
    the one that shows most; with no answer in sight the one that fills most of the window. */
function atCard() {
  const under = mouse && document.elementFromPoint(mouse.x, mouse.y)?.closest('#cards .card');
  if (under) return under;
  const seen = (n) => { const r = n.getBoundingClientRect(); return Math.min(r.bottom, innerHeight) - Math.max(r.top, 0); };
  const by = [...document.querySelectorAll('.view:not([hidden]) #cards .card')].map((n) => ({ n, px: seen(n), can: [...n.querySelectorAll('.options button')].some((b) => inSight(b)) })).sort((a, b) => b.can - a.can || b.px - a.px);
  return by[0] && (by[0].can || by[0].px > innerHeight / 4) ? by[0].n : null;
}
/** It stands beside the list and does not move with it, so it tells nothing of what the list does. */
const beside = (n) => { const own = n.closest('.side, .pile, .sum'); return !!own && (own.matches('.side') || getComputedStyle(own).position === 'sticky'); };
/** What of a question is in sight, its answers first. */
const partsOf = (card) => [...card.querySelectorAll('.options button, h3, p, dt, dd, summary')].filter((n) => inSight(n)).sort((a, b) => b.matches('button') - a.matches('button'));
const lineOf = () => [...document.querySelectorAll('.view:not([hidden]) #cards .card')].map((n) => n.dataset.card);
/** This question went to another place among the others: a new date, or a new group. Those that came or left do not count. */
function wandered(id, was, is) {
  const both = (a, b) => a.filter((x) => b.includes(x)).join(), rest = (l) => l.filter((x) => x !== id);
  return is.includes(id) && both(was, is) !== both(is, was) && both(rest(was), rest(is)) === both(rest(is), rest(was));
}
/** What has to stay where it is on the screen, the best first. His own box; the buttons of the question
    he is at; its text, when these words are new or the buttons are out of sight; else the first title,
    button or row in sight, but nothing of a column that stands still by itself, his box in it too. */
function anchors() {
  const box = typingIn(), card = atCard();
  if (box && inSight(box) && !beside(box) && (!mouse || !card || card.contains(box))) return [box];
  if (card) return partsOf(card);
  if (scrollY < 1) return [];
  return [':is(h2, h3, button, .what)', 'li'].flatMap((q) => [...document.querySelectorAll(`.view:not([hidden]) ${q}`)].filter((n) => !beside(n) && inSight(n, 60)).slice(0, 12));
}
/** The row that this stands in, as a selector with its list, for a question that he is done with stands under 已决定
    with the same title: the page does not go there with it. '' outside of all rows. */
const homeOf = (n) => { const row = n.closest('[data-card],[data-note]'), list = row?.closest('#cards, #decided'); return !row ? '' : `${list ? `#${list.id} ` : ''}${row.dataset.card ? `[data-card="${CSS.escape(row.dataset.card)}"]` : `[data-note="${row.dataset.note}"]`}`; };
/** Run `fn` and leave what he looks at where it is on the screen. */
function keepStill(fn, anchor, wait) {
  changing(() => {
    const first = anchor && inSight(anchor) && !beside(anchor) ? [anchor] : anchors(), id = first[0]?.closest('[data-card]')?.dataset.card, typed = first[0] === typingIn();
    const line = lineOf(), next = id && !mouse && !typed ? [...document.querySelectorAll('.view:not([hidden]) #cards .card')].filter((n) => n.dataset.card !== id && inSight(n)).flatMap(partsOf) : [];
    const where = (l) => l.map((n) => [n, n.getBoundingClientRect().top, homeOf(n)]), held = where(first), spare = where(next), read = id && my(id).since, top0 = document.querySelector('.top');
    if (!typingIn()) top0.style.minHeight = '';
    fn();
    // What was built anew is the one with the same words in the same row: 这是什么 stands in every question.
    const now = ([n, top, home]) => [n.isConnected || n.matches('textarea,input') ? n : [...document.querySelectorAll(`.view:not([hidden]) ${home} ${n.localName}`)].find((x) => x.textContent === n.textContent && homeOf(x) === home), top];
    const here = (l) => l.map(now).filter(([n]) => n?.getClientRects().length);
    // The page does not go after a question that went elsewhere: what he sees beside it stays.
    const there = (spare.length && wandered(id, line, lineOf()) && here(spare)) || here(held);
    // The question got other words: he starts to read at the top, not at the buttons.
    const [node, top] = (id && my(id).since !== read && there.find(([n]) => !n.matches('button'))) || there[0] || [typed && typingIn(), held[0]?.[1]];
    const moved = node ? node.getBoundingClientRect().top - top : 0;
    // At the very top nothing is left to scroll: the words above his box keep their height until he leaves it.
    const lack = typed ? -moved - scrollY : 0;
    if (lack > 0.5) top0.style.minHeight = `${top0.offsetHeight + lack}px`;
    if (Math.abs(moved) > 0.5) { shiftedAt = tick(); scrollBy(0, moved); }
  }, wait);
}
/** What a press of his own changes: he sees it happen, so it needs less time. */
const byHand = (fn) => changing(fn, SLIP);

/** A picture made of round dots, from rows of '#'. */
function dots(rows, cls) {
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${rows[0].length * 2} ${rows.length * 2}`);
  svg.setAttribute('class', cls);
  svg.setAttribute('aria-hidden', 'true');
  rows.forEach((row, y) => [...row].forEach((c, x) => {
    if (c !== '#') return;
    const dot = document.createElementNS(NS, 'circle');
    for (const [k, v] of [['cx', x * 2 + 1], ['cy', y * 2 + 1], ['r', 0.86]]) dot.setAttribute(k, v);
    svg.append(dot);
  }));
  return svg;
}
const ICONS = {
  notes: ['.#####.', '#.....#', '#.###.#', '#.....#', '.#####.', '.##....', '.#.....'],
  need: ['..###..', '..###..', '..###..', '...#...', '.......', '...#...', '...#...'],
  doing: ['####...', '.......', '..#####', '.......', '#####..', '.......', '...####'],
  next: ['#..#...', '.#..#..', '..#..#.', '...#..#', '..#..#.', '.#..#..', '#..#...'],
};
/** Behind the words of a link that leads to another place. */
const arrow = () => h('span', { class: 'arrow', 'aria-hidden': 'true' }, ' →');
const loader = () => h('span', { class: 'loader', 'aria-hidden': 'true' }, h('i'), h('i'), h('i'));

// ─── Time, in the zone of the settings, else in that of this browser ─

const format = (o) => new Intl.DateTimeFormat('en-CA', { timeZone: window.boardZone || undefined, ...o });
const dayOf = format({ year: 'numeric', month: '2-digit', day: '2-digit' });
const clockOf = format({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
let skew = 0; // the server's clock minus this device's, in seconds
const now = () => Date.now() / 1000 + skew;
const clock = (ts) => clockOf.format(ts * 1000);
const plainDay = (iso) => {
  const [y, m, d] = iso.split('-').map(Number);
  const near = Math.abs(Date.parse(iso) / 1000 - now()) < 183 * 86400; // at the turn of the year the year of a near day says nothing
  return tx(near || y === Number(dayOf.format(now() * 1000).slice(0, 4)) ? 'day' : 'day_year', { y, m: tx('months').split(' ')[m - 1], d });
};
const isToday = (ts) => dayOf.format(ts * 1000) === dayOf.format(now() * 1000);
function dayName(ts) {
  const day = dayOf.format(ts * 1000);
  return isToday(ts) ? tx('today') : day === dayOf.format((now() - 86400) * 1000) ? tx('yesterday') : plainDay(day);
}
const when = (ts) => (ts ? `${dayName(ts)} ${clock(ts)}` : tx('time_unknown'));

// ─── What the page knows ─────────────────────────────────────────────

let state = null;      // the last /api/state, plus answers saved since then
let etag = null, readAt = 0, unreachable = '', misses = 0;
let version = '', touchedAt = Date.now(), shiftedAt = 0; // which page this is, when he last did something on it, when it scrolled by itself
let lastSave = 0, scrolledAt = 0, pollTimer = 0, polling = null;
let aided = { key: '', at: 0 }; // the button that the page put the keyboard on by itself
let last = { at: 0, x: 0, y: 0, counted: false }, prior = last; // his last press and the one before: when, where, and was it one on a button that counted
let mouse = null;               // where the mouse is, until he types; a finger leaves nothing behind
let shownAt = 0;                // when the page last came into sight
let drawnOnce = false;          // the questions have been drawn once
let toastTimer = 0;
let drawn = [];            // the ids of the list as it was last drawn, from top to bottom
const restless = new Map(); // a button that has just moved or is new -> until when it takes no press
let coming = 0;             // until when a phone may bring its keyboard after 问这一段
const opened = new Set();   // lists the reader opened in full
const mine = new Map();     // card id -> what is going on with it on this screen

/** The parts of a question, each under its heading: the five that a card can have, then its folds. */
function parts(c) {
  const yes = c.options?.find((o) => o.id === 'yes');
  const after = tx(c.by_hand ? 'part_after_hand' : yes && yes.label.length <= 8 ? 'part_after_pick' : 'part_after_yes', { label: yes?.label });
  return [[tx('part_what'), c.what], [tx('part_how'), c.how], [after, c.if_yes], [tx('part_nothing'), c.if_nothing], [tx('part_advice'), c.recommend], ...(c.more || []).map((m) => [m.title, m.text])];
}
/** 问这一段 puts the name of a part in his box, on a line of its own, and he writes behind it. */
const [OPEN, SHUT, OPEN_IN, SHUT_IN] = tx('quotes');
const askOf = (part) => tx('about_part', { part: part.replace(/\s+/g, ' ').replaceAll(OPEN, OPEN_IN).replaceAll(SHUT, SHUT_IN) });
/** His box, taken apart. `words`: what he wrote himself. The name of a part with nothing behind it, or only the next
    name, is no word of his: it is not sent, kept, counted or carried to another tab. `bare`: such a name at the end.
    `asks`: his words name a part. In some languages a name ends with a space, and his text is trimmed. The names are those that the button has put there and the headings of this very
    question: its words may change, and after a reload the button has put none. */
function inBox(id) {
  const card = cardOf(id), names = [...my(id).asked, ...(card ? parts(card).map(([k]) => askOf(k)) : [])], text = my(id).draft.trim();
  const any = names.map((n) => n.trimEnd().replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
  const words = text && any ? text.replace(new RegExp(`(?:${any})\\s*(?=${any}|$)`, 'g'), '').trim() : text;
  return { words, bare: names.find((n) => text.endsWith(n.trimEnd())) || '', asks: names.some((n) => words.includes(n.trimEnd())) };
}
const written = (id) => inBox(id).words;
function draftOf(id) { try { return localStorage.getItem(`board.draft.${id}`) || ''; } catch { return ''; } }
/** The title goes with the words: the question may be gone when he comes back. */
function keepDraft(id, text) {
  const title = text && cardOf(id)?.title;
  try {
    text ? localStorage.setItem(`board.draft.${id}`, text) : localStorage.removeItem(`board.draft.${id}`);
    if (title) localStorage.setItem(`board.title.${id}`, title); else if (!text) localStorage.removeItem(`board.title.${id}`);
  } catch { /* private window */ }
}
/** Words he has not sent, or a click that never arrived, under a question that no reading holds any
    more: it comes back as a row of 已决定. There the words can still be sent, in an open box. */
function adrift() {
  let kept = [];
  try { kept = Object.entries(localStorage); } catch { /* private window */ }
  for (const [key, value] of canAnswer() ? kept : []) {
    const [, id] = /^board\.(?:draft|try)\.(.+)$/.exec(key) || [];
    if (!id || !value.trim() || [...state.cards, ...state.decided].some((c) => c.id === id)) continue;
    const text = draftOf(id).trim(), t = tryOf(id);
    if (!text && !t?.choice) continue;
    if (my(id, text ? 'comment' : '').held) continue;
    if (text && my(id).pending?.choice) dropTry(id); // the row says that the question is gone, and his words stand open
    const title = kept.find(([k]) => k === `board.title.${id}`)?.[1] || t?.title || tx('gone_title');
    state.decided.unshift({ id, title, options: [], changed_from: [], comments: [], answer: null, state: 'closed', source: 'board', can_change: false, adrift: true });
  }
}
/** A try whose reply never came is kept with its number, so that sending the same
    words again after a reload is a retry and not a second answer. */
function tryOf(id) { try { return JSON.parse(localStorage.getItem(`board.try.${id}`)); } catch { return null; } }
function keepTry(id, t) {
  try { t ? localStorage.setItem(`board.try.${id}`, JSON.stringify(t)) : localStorage.removeItem(`board.try.${id}`); } catch { /* private window */ }
}
/** mode idle|saving|failed · pending: the try, as it was sent: a retry repeats exactly
    that. `before`: the numbers of the clicks before it that had no reply; `after`: the last of them itself, when words went
    out alone after it, see TAP · doubt: once it had no reply, also when it was refused at the door later; `note`: what
    the card said before that click · past: the numbers in `before`, once that try is over: one can still arrive · given: he pressed "不改了" while a try was unsure · note: a refusal to explain
    · since: when the question came with these words; long ago when it stood there from the start
    · renewed: when it got other words under his eyes · saved: the answer his line shows
    · strange: his words came from another tab, and this one has not said so
    · heard: what he wrote in another tab while this one was saving · asked: the names that 问这一段 has put in his box
    · panel: '' | 'change' | 'comment' · held: it stays in the open list for now, though it is no
    open question any more · glance: only because he was looking at it · leaveAt: when it goes */
function my(id, panel = '') {
  if (!mine.has(id)) {
    const t = tryOf(id), lost = t?.request_id && Number.isInteger(t.seen) ? { ...t, before: t.before || [], doubt: true } : null;
    mine.set(id, { draft: draftOf(id), mode: lost ? 'failed' : 'idle', pending: lost, given: false, note: null, why: lost ? tx('why_last') : '', unsure: !!lost, since: -READ, renewed: 0, saved: null, flash: null, past: [], strange: false, heard: null, asked: new Set(), panel, held: false, glance: false, leaveAt: 0, last: null });
  }
  return mine.get(id);
}
const cardOf = (id) => state.cards.find((c) => c.id === id) || state.decided.find((c) => c.id === id) || my(id).last;
const canAnswer = () => !!state?.me?.can_answer;
/** The event that came of one of these requests. Only the number counts: the same
    words can be sent twice, and the server masks a mail address in what it returns. */
const eventsOf = (card, numbers) => [card.answer, ...(card.changed_from || []), ...(card.comments || [])]
  .filter((e) => e?.request_id && numbers.includes(e.request_id));
const cameOf = (card, numbers) => eventsOf(card, numbers)[0];
/** This event brought these very words. With a masked address in them nobody can tell from here: his next press
    asks the server, which has the words as he wrote them. */
const MASKED = tx('mail_mask');
const brought = (e, text) => !!e.text && e.text === text && !e.text.includes(MASKED);
/** The numbers that nothing has come of yet. */
const missing = (numbers, came) => numbers.filter((n) => !came.some((e) => e.request_id === n));
/** What came of a try. Words alone are also saved when a click before them had brought them. */
const cameOfTry = (card, t) => cameOf(card, [t.request_id]) || (t.choice ? null : eventsOf(card, t.before).find((e) => brought(e, t.text)));
/** The answer that counts is a click of his that had no reply. A later click on an answer is refused beside it. */
const isHis = (u, a) => !!cameOf({ answer: a }, !u.pending ? u.past : u.pending.choice ? [u.pending.request_id] : u.pending.before);
/** A click that never arrived, and now another answer stands, or the question is gone. */
const outdated = (u, c) => !!u.pending?.choice && (c.state === 'closed' || (c.answer?.id ?? 0) !== u.pending.seen);
const whyNot = (c) => (!c?.answer ? 'closed' : c.can_change ? 'changed' : 'taken');
/** The try is over; his words stay. */
function dropTry(id) {
  const u = my(id), kept = u.pending && tryOf(id)?.request_id;
  if (kept && [u.pending.request_id, u.pending.after?.request_id].includes(kept)) keepTry(id, null);
  Object.assign(u, { pending: null, mode: 'idle', given: false });
}
/** A click without a reply, after which he went on with words alone. `is`: '' nobody knows whether it was saved,
    'late' it was and it counts, 'kept' it was and something else counts, 'lost' it was not. It stands for every
    click on that answer: the page names the answer, not the click. */
const TAP = { late: 'tap_kept', kept: 'tap_kept', lost: 'tap_lost' };
const inDoubt = (tap) => !!tap && !tap.is && !tap.given;
/** `may`: what he can press there: 'pick' the answers, 'change' the button 改, '' neither. */
function aboutTap(tap, may = '') {
  if (!tap?.is) return '';
  const next = tap.is === 'lost' ? { pick: tx('tap_pick_again'), change: tx('tap_change') }[may] : tap.is === 'late' && may === 'change' && tx('tap_not_meant');
  return run(tx(TAP[tap.is], { label: tap.label || tap.choice }), next);
}
/** What the server says about it. As long as his words are not saved, only another answer or the end of the question proves
    that it did not arrive. */
function learn(tap, c, saved) {
  const came = eventsOf(c, [...tap.before, tap.request_id]).filter((e) => e.choice === tap.choice);
  if (came.length) tap.is = came.some((e) => e.id === c.answer?.id) ? 'late' : 'kept';
  else if (saved || c.state === 'closed' || (c.answer?.id ?? 0) !== tap.seen) tap.is = 'lost';
}
/** He does not send his words after all. The click before them is back in sight when nobody knows what became of it. */
function giveUp(id) {
  const u = my(id), tap = u.pending.after;
  u.past = u.pending.before;
  dropTry(id);
  if (!inDoubt(tap)) return;
  Object.assign(u, { pending: tap, mode: 'failed', why: tap.why, unsure: true });
  keepTry(id, tap);
}
/** These words are on the disk. What he wrote since, here or in another tab, stays. */
function gone(id, sent, box) {
  const u = my(id);
  // What stood in the box when he sent it goes. The name of a part that he has asked for since then stays.
  if (written(id) === sent) Object.assign(u, { draft: u.draft === box ? '' : inBox(id).bare, strange: false });
  if (draftOf(id).trim() === sent) keepDraft(id, '');
  if (!u.draft) Object.assign(u, { draft: draftOf(id), strange: !!draftOf(id) });
}
/** The try is on the disk. */
function endTry(id) {
  const u = my(id), t = u.pending;
  if (!t) return;
  gone(id, t.text || '', t.box);
  u.past = t.before;
  dropTry(id);
}
/** His words are saved: this stands there for a moment. */
function flashed(id, event, tap) {
  Object.assign(my(id), { flash: { id: event.id, at: event.at, part: event.choice === PART.id, tap }, leaveAt: Date.now() + LINGER });
}

// ─── The key, on a board without a proxy ─────────────────────────────

let key = null, entering = null, spent = '';
try { key = localStorage.getItem('board.key'); } catch { /* a private window: the key lives as long as the page */ }
/** `board open` prints an address with a code that is good once. The code leaves the address before anything else is
    done, and brings the key. A code that was used before is no harm in a browser that has the key already. */
function enter() {
  const code = /^#code=([\w-]+)$/.exec(location.hash)?.[1];
  if (!code) return;
  history.replaceState(null, '', '/');
  entering = ask('/api/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }) }).then(({ res, body }) => {
    if (!res.ok) { spent = body?.detail || ''; return; }
    ({ key } = body); spent = ''; etag = null;
    try { localStorage.setItem('board.key', key); } catch { /* as above */ }
  }, () => {}).finally(() => { entering = null; });
}

// ─── Reading ─────────────────────────────────────────────────────────

async function ask(url, init) {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), TIMEOUT);
  try {
    const headers = { ...init?.headers, ...(key ? { 'X-Board-Key': key } : {}) };
    const res = await fetch(url, { cache: 'no-store', credentials: 'same-origin', ...init, headers, signal: stop.signal });
    let body = null;
    if (res.status !== 304) { try { body = await res.json(); } catch (e) { if (stop.signal.aborted) throw e; } }
    return { res, body };
  } catch (e) {
    throw new Error(tx(stop.signal.aborted ? 'why_slow' : 'why_no_server'));
  } finally { clearTimeout(timer); }
}

function poll() {
  clearTimeout(pollTimer);
  polling = polling || readState().finally(() => {
    polling = null;
    const wait = misses ? Math.min(POLL, 2500 * 2 ** misses) : POLL;
    if (!document.hidden) pollTimer = setTimeout(poll, wait);
  });
  return polling;
}

async function readState() {
  await entering;
  const began = tick();
  try {
    const { res, body } = await ask('/api/state', { headers: etag ? { 'If-None-Match': etag } : {} });
    if (res.status === 401 || res.status === 403) throw Object.assign(new Error(spent || body?.detail || REFUSED), { refused: true });
    if (res.status !== 304 && !(res.ok && Array.isArray(body?.cards) && Array.isArray(body?.decided))) throw new Error(tx('offline'));
    readAt = Date.now() / 1000;
    unreachable = ''; misses = 0;
    // An answer sent while this reading was on its way is missing from it: read again.
    // While one is still on its way, send() reads again when it is done.
    if ([...mine.values()].some((u) => u.mode === 'saving') || notes?.saving()) return;
    if (began < lastSave) { etag = null; setTimeout(poll, 50); return; }
    if (res.status !== 304) {
      skew = body.now - Date.now() / 1000;
      etag = res.headers.get('ETag');
      take(body);
    }
  } catch (e) {
    misses += 1;
    unreachable = e.refused ? e.message : tx('offline');
  }
  keepStill(render, typingIn());
  renew();
}
/** Another version of this page is installed: load it, but only when he has left the page alone for
    a while and nothing on it waits for him. His words, his lost clicks and his place are kept anyway. */
function renew() {
  version = version || state?.page || '';
  if (!version || state.page === version || Date.now() - touchedAt < AWAY || typingIn()?.value) return;
  if ([...mine.values()].some((u) => u.mode !== 'idle' || u.panel || u.note || u.saved || u.flash) || notes?.waiting()) return;
  location.reload();
}
/** Cmd+Enter, or Ctrl+Enter, in a text box is a press on the button beside it, with all the rules of that press. Enter
    alone stays a new line. While a Chinese word is being put together the key belongs to that word: Safari says so only
    with the old number. A key that is held down is one press. */
const sends = (button) => (e) => {
  if (e.key !== 'Enter' || !(e.metaKey || e.ctrlKey) || e.isComposing || e.keyCode === 229) return;
  e.preventDefault();
  if (!e.repeat && !button.hidden && !button.disabled) button.click();
};
/** The same in signs, beside the button, where there is a keyboard. */
const keys = () => h('span', { class: 'keys', 'aria-hidden': 'true' }, /Mac|iPhone|iPad/.test(navigator.userAgent) ? '⌘ ↵' : 'Ctrl ↵');
const KEYS = 'Meta+Enter Control+Enter';
const typingIn = () => (document.activeElement?.matches?.('textarea,input') ? document.activeElement : null);

/** There are words of his, or he is about to write behind the name of a part. */
const writing = (id) => !!written(id) || (!!my(id).draft.trim() && typingIn()?.closest('[data-card]')?.dataset.card === id);

/** Take a new state, and keep in place the open cards somebody is busy with. */
function take(next) {
  const before = state ? openList() : [], asked = new Set(state?.cards.map((c) => c.id));
  // Nothing slides into the place of the question he is reading: it stays, and says what became of it.
  const at = state && !document.hidden && tick() - shownAt > 1000 ? atCard()?.dataset.card : null;
  const open = state ? state.decided.filter((c) => c.state === 'closed' && my(c.id).panel) : [];
  state = next;
  for (const c of [...state.cards, ...state.decided]) c.options = c.options || []; // words of the old page stood beside no question
  // A question that was taken back and is asked again is an open one, whatever its line said.
  for (const c of state.cards) if (my(c.id).held || /closed|taken|changed/.test(my(c.id).note?.code)) release(c.id);
  if (drawnOnce) for (const c of state.cards) if (!asked.has(c.id)) Object.assign(my(c.id), { since: tick(), renewed: 0 });
  for (const c of before) {
    const u = my(c.id), d = state.decided.find((x) => x.id === c.id);
    if (u.held || state.cards.some((o) => o.id === c.id)) continue;
    u.last = d || c;
    const code = whyNot(d);
    if (isHis(u, d?.answer)) { settle(c.id, d.answer); continue; } // only the reply was lost
    const came = d && u.pending && cameOfTry(d, u.pending);
    if (came) {
      const tap = u.pending.after;
      endTry(c.id);
      if (tap && came.kind === 'comment') flashed(c.id, came, tap);
    }
    if (came?.kind === 'answer') Object.assign(u, { held: true, note: { code, kept: true } });
    else if (u.mode !== 'idle' || written(c.id) || u.note || c.id === at) {
      Object.assign(u, { held: true, glance: u.mode === 'idle' && !written(c.id) && !u.note });
      if (!u.note || u.note.code === 'reworded') refused(c.id, code, d?.answer);
    }
  }
  // A box that he has just emptied, under a question that is gone, stays while it is open.
  for (const c of open.reverse()) if (![...state.cards, ...state.decided].some((x) => x.id === c.id)) state.decided.unshift(c);
  adrift();
  for (const c of [...state.cards, ...state.decided]) {
    const u = my(c.id), t = u.pending;
    const came = t && cameOfTry(c, t);
    if (u.held && !u.saved && u.note?.stands?.id !== c.answer?.id && isHis(u, c.answer)) settle(c.id, c.answer); // a lost 「改成…」
    else if (came) {
      endTry(c.id);
      if (t.after) flashed(c.id, came, t.after);
      if (u.panel) u.panel = writing(c.id) ? 'comment' : '';
      u.leaveAt = Date.now() + LINGER;
    } else if (t && u.given) dropTry(c.id);
    else if (t?.choice && c.state === 'open' && t.rev !== c.rev) refused(c.id, 'reworded'); // the lost click was for other words
    else if (outdated(u, c) && (u.panel || u.held)) refused(c.id, whyNot(c), c.answer); // a closed row says it in decidedRow()
    if (u.saved && c.answer) u.saved = c.answer;
    if (u.held && u.note?.code === 'changed' && c.answer) u.note.code = whyNot(c); // a lane may have begun since
    const tap = u.flash?.tap || u.pending?.after;
    if (tap) learn(tap, c, !!u.flash);
    if (u.past.length) {
      const found = eventsOf(c, u.past);
      if (!u.pending && found.some((e) => brought(e, written(c.id)))) gone(c.id, written(c.id)); // they went out with one of those
      u.past = missing(u.past, found);
    }
  }
  notes?.take();
}
/** Why a click does not count. An answer to a question that has another answer since
    must not win over it, so its try ends here; a comment may still go. */
function refused(id, code, stands) {
  const u = my(id), t = u.pending, tap = t?.after;
  if (tap) learn(tap, cardOf(id) || {}, code === 'closed');
  u.note = { code, stands, own: !!stands && !!t && cameOf({ answer: stands }, t.before) != null, kept: tap?.is === 'kept',
    tried: t?.choice ? labelOf(t.choice, cardOf(id)) || t.label || '' : tap?.is === 'lost' ? tap.label : null };
  if (t?.choice) u.past = t.before;
  if (!t || t.choice || code === 'reworded') { dropTry(id); return; }
  u.mode = 'idle';
  if (tap?.is === 'lost' || (tap?.is && code === 'changed')) t.after = null; // the note says it
}

/** The open questions, plus the cards still held: each behind the one it stood behind when the
    list was last drawn, whatever has left or arrived above it, and always among its own group. */
function openList() {
  const list = state.cards.filter((c) => !my(c.id).held);
  drawn.forEach((id, i) => {
    const c = my(id).held && cardOf(id);
    if (!c) return;
    const at = (x) => list.findIndex((o) => o.id === x), kin = (x) => list[at(x)]?.group === c.group && at(x) >= 0;
    const above = drawn.slice(0, i).findLast(kin), below = drawn.slice(i + 1).find(kin);
    let to = above ? at(above) + 1 : below ? at(below) : at(drawn.slice(0, i).findLast((x) => at(x) >= 0)) + 1;
    if (!above && !below) {
      const own = list.findLastIndex((o) => o.group === c.group);
      if (own >= 0) to = own + 1;
      else while (to > 0 && list[to] && list[to].group === list[to - 1].group) to += 1;
    }
    list.splice(to, 0, c);
  });
  return list;
}

// ─── Saving ──────────────────────────────────────────────────────────

const REASONS = {
  foreign_origin: tx('why_origin'), not_json: tx('why_old_page'), bad_request: tx('why_old_page'),
  bad_choice: tx('why_choice'), empty: tx('why_empty'), too_long: tx('why_long', { max: MAX_TEXT }), no_card: tx('why_no_card'),
};
const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join(''));

/** One click. `box` is the panel it came from, `keyed` whether by keyboard. */
async function send(id, choice, box, keyed) {
  const u = my(id), card = cardOf(id);
  const text = written(id) || null;
  if (u.mode === 'saving' || (!choice && !text) || [...(text || '')].length > MAX_TEXT) return;
  if (!(u.pending && u.pending.choice === choice && u.pending.text === text)) {
    u.pending = { request_id: uuid(), choice, text, rev: box.rev ?? card.rev, seen: card.answer?.id ?? 0,
      doubt: !!choice && !!u.pending?.doubt && u.pending.choice === choice, note: u.note ? { ...u.note, tried: null } : u.pending?.note || null,
      title: card.title, label: labelOf(choice, card), before: u.pending ? [...u.pending.before, u.pending.request_id] : u.past,
      after: choice ? null : u.pending?.choice ? { ...u.pending, is: u.unsure ? '' : 'lost', why: u.why, given: u.given } : u.pending?.after || null };
  }
  const sent = u.pending, tap = sent.after;
  keepTry(id, sent);
  sent.box = u.draft;
  // Words alone change nothing about the question: what was said about it stays, and comes back after a lost 「改成…」.
  const said = choice || !u.held ? null : u.note || sent.note;
  Object.assign(u, { mode: 'saving', note: said && { ...said, later: true }, flash: null, given: false, renewed: choice ? 0 : u.renewed });
  const top = box.getBoundingClientRect().top;
  if (keyed) box.querySelector('.status').focus({ preventScroll: true });
  keepStill(render, typingIn() || box, SLIP);
  let error = '', event = null, body = null, unsure = false, no = '', later = false, counts = null, other = null;
  try {
    const got = await ask('/api/say', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ card: id, request_id: sent.request_id, choice, text, seen: sent.seen, rev: sent.rev, after: choice ? undefined : sent.before }) });
    body = got.body;
    if (got.res.status === 200 && body?.saved?.id) {
      event = body.saved;
      endTry(id);
      // A retry of an old click: it is on the disk, but a later answer counts.
      if (event.kind === 'answer' && body.standing && body.standing.id !== event.id) { u.note = { code: 'changed', kept: true }; later = true; }
      // Words alone, after clicks without a reply: the server tells which of those had arrived. One can count since.
      const stands = body.standing;
      if (!choice && stands && stands.id !== cardOf(id).answer?.id && sent.before.includes(stands.request_id)) counts = stands;
      if (tap) learn(tap, { answer: stands, changed_from: body.came }, true);
      // Another answer counts, and no reading has told him: it is said now, in the words a reading would use.
      if (tap && stands && !counts && stands.id !== cardOf(id).answer?.id) other = stands;
    }
    else if (got.res.status === 409 && ['changed', 'taken', 'closed', 'reworded'].includes(body?.error)) no = body.error;
    else if (got.res.status === 403 && body?.error === 'only_owner') { state.me.can_answer = false; no = 'only_owner'; }
    else if (got.res.status === 401 || (got.res.status === 403 && !REASONS[body?.error])) { error = (body?.detail || REFUSED).replace(/[。.]$/, ''); unsure = !!sent.doubt; } // refused at the door: nothing about the time before
    else { error = REASONS[body?.error] || tx('why_server', { status: got.res.status }); unsure = !REASONS[body?.error]; }
  } catch (e) { error = e.message; unsure = true; }
  lastSave = tick();
  // Nothing was saved, and he went on in another tab: that is the newest he wrote, and both tabs hold one draft.
  if (!event && u.heard != null && u.heard !== written(id)) Object.assign(u, { draft: u.heard, strange: !!u.heard });
  u.heard = null;
  if (no) refused(id, no, body.answer);
  const refusal = !!no || later, wasOpen = $('cards').contains(box);
  if (event && !refusal) {
    const answer = event.kind === 'answer' ? event : counts;
    saved(id, event, body.receipt);
    if (counts) saved(id, counts, body.receipt);
    if (other) {
      const open = wasOpen && !u.saved;
      if (open) refused(id, 'changed', other);
      saved(id, other, body.receipt);
      if (open && !u.held) Object.assign(u, { held: true, last: cardOf(id) });
    }
    if (wasOpen && answer) settle(id, answer); else u.panel = '';
    if (!wasOpen || answer !== event || tap) flashed(id, event, tap);
    $('say').textContent = run(tx('saved', { at: clock(event.at) }), aboutTap(tap), other && tx('counts_is', { label: words(other) }));
  } else if (refusal) {
    const stands = body.standing || body.answer;
    if (u.note.code === 'changed' && stands) saved(id, stands);
    // A text that is marked with the mouse is not built anew: free it, so that he sees the new words.
    if (u.note.code === 'reworded') { etag = null; if (!typingIn()) getSelection()?.removeAllRanges(); }
    else if (wasOpen && !u.held) { u.held = true; u.last = cardOf(id); }
    $('say').textContent = tx('changed_look');
  } else {
    Object.assign(u, { mode: 'failed', why: error, unsure });
    sent.doubt = unsure;
    if (!unsure) keepTry(id, inDoubt(tap) ? tap : null);
    $('say').textContent = tx(unsure ? 'unsure' : 'unsaved', { why: error });
  }
  // Somebody who types in another card, or who has gone on on a slow line, is not moved.
  // Otherwise the outcome stands where the click was, so it is seen without scrolling.
  const typing = typingIn(), there = box.getClientRects().length > 0 && Math.abs(box.getBoundingClientRect().top - top) < 100;
  if (typing && !box.contains(typing)) keepStill(render, typing, SLIP);
  else if (!there) keepStill(render, null, SLIP);
  else {
    const kept = box.contains(document.activeElement), row = () => document.querySelector(`[data-card="${CSS.escape(id)}"]:not([hidden])`);
    if (event?.kind === 'comment' && !counts) keepStill(render, box, SLIP);
    else byHand(() => {
      render();
      if (event && !refusal && row()) scrollBy(0, row().getBoundingClientRect().top - Math.max(16, Math.min(top, innerHeight - 200)));
    });
    const li = row();
    // The sentence about it stands under the box, which may be below the window.
    tellLow(event && !refusal && !other ? null : li?.querySelector('.status :is(.bad, .notice p)'), box);
    if (keyed && (kept || document.activeElement === document.body)) focusOn(li?.querySelector('.line button, .retry, .notice button, .acts button, textarea'));
  }
  poll();
}

/** Put an event the server returned into the state, until the next reading. */
function saved(id, event, receipt = null) {
  const u = my(id), card = { ...cardOf(id), receipt };
  if (event.kind === 'comment') card.comments = [...(card.comments || []).filter((e) => e.id !== event.id), event];
  else {
    if (card.answer && card.answer.id !== event.id) card.changed_from = [...(card.changed_from || []), card.answer];
    Object.assign(card, { answer: event, state: 'answered', can_change: true });
  }
  const swap = (list) => list.map((c) => (c.id === id ? card : c));
  if (event.kind === 'comment') { state.cards = swap(state.cards); state.decided = swap(state.decided); }
  else {
    state.cards = state.cards.filter((c) => c.id !== id);
    state.decided = [card, ...state.decided.filter((c) => c.id !== id)];
  }
  if (u.last) u.last = card;
  if (u.saved && event.kind === 'answer') u.saved = event;
  etag = null;
}
/** The card becomes one line in its place, and leaves later: see leave(). Words he wrote
    after the click stand open under it: they are not sent yet. */
function settle(id, event) {
  const u = my(id);
  // Words that are not saved yet are a try of their own, unless they went out with this very click.
  if (u.pending && (u.pending.choice || brought(event, u.pending.text))) endTry(id);
  Object.assign(u, { note: null, panel: writing(id) ? 'comment' : '', saved: event, held: true, glance: false, leaveAt: Date.now() + LINGER });
}
function release(id) {
  Object.assign(my(id), { held: false, glance: false, saved: null, note: null, panel: '', last: null });
}
/** What says 已记下 goes after a while, and only when he does not see it go: the next question would
    jump under his eyes, or under his finger. A line is out of the way above the window or in another
    part, a mark on a card or a row also below the window. */
function leave() {
  if (tick() - scrolledAt < 400) return; // the page is still rolling
  let gone = false;
  for (const [id, u] of mine) {
    if (!(u.saved || u.flash || u.glance) || Date.now() < u.leaveAt) continue;
    const li = document.querySelector(`.view:not([hidden]) [data-card="${CSS.escape(id)}"]`), at = li?.getBoundingClientRect();
    const unseen = !at?.height || document.hidden || at.bottom <= 0;
    if (u.flash && (unseen || at.top >= innerHeight)) { u.flash = null; gone = true; }
    if ((u.saved || (u.glance && u.mode === 'idle' && !written(id))) && unseen && !u.panel && !li?.querySelector(':focus-visible')) { release(id); gone = true; }
  }
  if (notes?.leave()) gone = true;
  if (gone) keepStill(render, typingIn());
}

// ─── The answer panel: options, the comment, and what became of them ──

const words = (e) => (e ? `${e.label || tx('comment')}` : '');
/** The page's own button on a card that he does with his own hands: something is done, the card stays. */
const PART = { id: 'part', label: tx('part_done') };
const labelOf = (choice, card) => [...card.options, PART].find((o) => o.id === choice)?.label;
/** The page puts the keyboard on a button he did not go to himself. */
function focusOn(el) { if (el) { aided = { key: aimOf(el), at: tick() }; el.focus({ preventScroll: true }); } }
/** Every press asks here whether it counts; `id` when it answers that question. In silence: the second
    half of a double click, and the second press of a key on a button that the page went to by itself.
    He is told: an answer to words that he can not have read yet, and a press on a button that has just
    moved, for he aimed at another one. After that he looks, so the next press counts. */
function stray(e, id) {
  const key = aimOf(e.currentTarget), t = tick(), again = prior.counted && t - prior.at < DOUBLE && Math.hypot(last.x - prior.x, last.y - prior.y) < 24;
  if (e.detail === 0 ? aided.key === key && t - aided.at < SLIP : e.detail > 1 && prior.counted) return true;
  const u = id && my(id), unread = u && t - u.since < READ;
  if (unread || (e.detail && t < (restless.get(key) || 0))) {
    if (!unread && again) return true;
    if (!unread) for (const [k, until] of restless) restless.set(k, k === key ? t + 400 : Math.min(until, t + 400));
    return missed(e, tx(!unread ? (t < coming ? 'miss_keyboard' : 'miss_moved') : u.renewed ? 'miss_reworded' : 'miss_new'));
  }
  if (u?.strange) {
    u.strange = false;
    const wrote = [...written(id)];
    return missed(e, tx('miss_other_tab', { words: `${wrote.slice(0, 40).join('')}${wrote.length > 40 ? '…' : ''}` }));
  }
  $('toast').hidden = true;
  return false;
}
function missed(e, text) {
  last.counted = false; // the next one is no second half of a double click
  tell(text, e.currentTarget);
  return true;
}
/** Said over the page, so that nothing on it has to move, and next to the buttons he is at. Below them if there is
    room: above them stands the question, and he may just have been told to read it again. Next to 问这一段 it lies
    on the lines below for as long as it stands. */
function tell(text, near) {
  const note = $('toast'), at = (near.closest('.panel')?.querySelector('.options:not([hidden])') || near).getBoundingClientRect();
  clearTimeout(toastTimer);
  note.textContent = `! ${text}`;
  note.hidden = false;
  const high = note.offsetHeight, below = at.bottom + 12;
  note.style.top = `${below >= 8 && below + high <= innerHeight - 8 ? below : Math.max(8, Math.min(at.top, innerHeight) - high - 12)}px`;
  note.style.left = `${Math.max(16, Math.min(at.left, innerWidth - note.offsetWidth - 16))}px`;
  toastTimer = setTimeout(() => { note.hidden = true; }, 6000);
}
/** The same for a sentence that stands below the window or under the tabs. */
function tellLow(why, near) {
  const low = why?.getBoundingClientRect();
  if (low?.height && low.bottom > innerHeight - ($('tabs').getBoundingClientRect().top > 60 ? $('tabs').offsetHeight : 0)) tell(why.textContent.replace(/^! /, ''), near);
}
/** What he left behind in a closed panel, in words, so that it is not forgotten. */
function unsent(id, card) {
  const u = my(id), t = u.pending;
  if (u.panel || !canAnswer()) return null;
  if (t?.choice) return tx('left_pick', { label: labelOf(t.choice, card) || t.label || t.choice });
  if (t) return inDoubt(t.after) ? tx('left_both', { label: t.after.label }) : run(aboutTap(t.after), tx('left_words'));
  return written(id) ? tx('left_draft') : null;
}
/** A box as high as its words, where the browser does not do that by itself. */
function fit(area) {
  if (CSS.supports('field-sizing', 'content') || !area.scrollHeight) return;
  area.style.height = 'auto';
  area.style.height = `${area.scrollHeight + 2}px`;
}
const needsChoice = (card) => card.can_change && card.answer?.source === 'board'
  && card.comments?.some((e) => e.source === 'board' && e.id > card.answer.id);

/** kind: 'answer' in an open card, 'change' and 'comment' under a decided one. */
function panel(id, kind) {
  const u = my(id), uid = `t-${kind}-${id}`;
  const options = h('div', { class: 'options', role: 'group', 'aria-label': tx('pick_one') });
  const area = h('textarea', { id: uid, rows: 1, 'aria-describedby': `${uid}-hint`, onkeydown: (e) => sends(alone)(e), oninput: () => { $('toast').hidden = true; u.strange = false; wrote(); } });
  const wrote = () => { u.draft = area.value; keepDraft(id, written(id)); grow(); node.patch(); };
  const alone = h('button', { type: 'button', class: 'btn', 'aria-keyshortcuts': KEYS, onclick: (e) => { if (!stray(e)) send(id, null, node, e.detail === 0); } });
  const hint = h('p', { class: 'hint', id: `${uid}-hint` }), first = h('p', { class: 'first' }, tx('hand_first', { part: PART.label })), label = h('label', { for: uid });
  const status = h('div', { class: 'status', tabindex: '-1' }), nudge = h('p', { class: 'nudge' });
  const grow = () => fit(area);
  const cancel = kind === 'answer' ? null : h('button', { type: 'button', class: 'btn ghost', onclick: (e) => { if (!stray(e)) shut(); } }, tx(kind === 'change' ? 'leave_it' : 'no_words'));
  const shut = () => {
    if (u.mode === 'saving') return;
    if (u.pending) etag = null; // the next reading ends this try, also when nothing has changed
    Object.assign(u, { panel: '', mode: 'idle', note: null, given: !!u.pending, leaveAt: Date.now() + 2000 });
    const li = node.closest('[data-card]');
    byHand(render);
    focusOn(li?.querySelector(`[data-act="${kind}"]`));
  };
  const node = h('div', { class: 'panel', onkeydown: (e) => { if (e.key === 'Escape' && cancel && !e.isComposing) shut(); } },
    kind === 'answer' ? first : null, kind === 'comment' ? null : options,
    label, area,
    h('div', { class: 'send' }, alone, keys(), cancel, hint), status, nudge);
  area.value = u.draft;

  node.patch = () => {
    const card = cardOf(id), busy = u.mode === 'saving', { words: text, bare, asks } = inBox(id), length = [...text].length, long = length > MAX_TEXT;
    const next = !!bare && u.note?.code !== 'closed', named = next && !length; // a part is named, and now he writes
    const chosen = u.pending?.choice || null;
    if (area.value !== u.draft) { area.value = u.draft; grow(); }
    area.readOnly = busy;
    const locked = u.note?.code === 'taken' || u.note?.code === 'closed' || !canAnswer(), hand = card.by_hand && kind === 'answer';
    label.hidden = area.hidden = u.note?.code === 'closed' && !written(id) && document.activeElement !== area; // nobody asks any more
    label.textContent = tx(kind === 'comment' ? 'box_more' : hand ? 'box_hand' : 'box_words');
    // While another answer stands, the note offers the options: "change to ...".
    first.hidden = !card.by_hand;
    options.hidden = u.note?.code === 'changed' || (locked && !!u.note);
    // What he has done himself is a fact, not something to recommend.
    const again = needsChoice(card);
    const list = card.options.map((o) => ({ ...o, again, best: o.id === card.recommended, word: !card.by_hand, now: kind === 'change' && o.id === card.answer?.choice })).sort((x, y) => y.best - x.best);
    if (hand) list.splice(list.findIndex((o) => o.id === card.options[0].id) + 1, 0, PART); // next to the one for all of it
    options.classList.toggle('tall', list.some((o) => [...o.label].length > 8));
    sync(options, list, (o) => o.id, (o) =>
      h('button', { type: 'button', class: `btn${o.best ? ' primary' : ''}`, 'data-choice': o.id, 'data-now': o.now, onclick: (e) => {
        if (stray(e, id)) return;
        if (o.id === PART.id && u.flash?.part && Date.now() < u.leaveAt && !written(id)) return; // it was saved a moment ago, and there is nothing to add
        if (o.now && !o.again && u.mode === 'idle' && !written(id)) shut(); // it stands already
        else send(id, o.id, node, e.detail === 0);
      } }, h('span', {}, o.label), o.best && o.word ? h('small', {}, tx('recommended')) : null, o.now ? h('small', {}, tx(o.again ? 'pick_again' : 'current')) : null), false);
    for (const b of options.children) {
      const on = chosen === b.dataset.choice && u.mode !== 'idle';
      b.disabled = busy || locked || long;
      b.classList.toggle('chosen', on);
      b.setAttribute('aria-pressed', String(on));
    }
    // He asks about a part: that goes out by itself, and no word of the page sends him to the answers above. As long as
    // he has written nothing behind the name, only what he wrote before would go: then the button does not say 问.
    const asking = kind !== 'comment' && !options.hidden && (named || asks);
    alone.textContent = tx(kind === 'comment' ? 'send_comment' : asking ? 'send_ask' : 'send_only');
    alone.hidden = !length && !named;
    alone.disabled = busy || long || named; // it stands there before he writes, so that nothing moves under his eyes
    if (cancel) cancel.disabled = busy;
    hint.classList.toggle('bad', long);
    hint.textContent = long ? tx('too_long', { max: MAX_TEXT, n: length })
      : next && !busy ? tx('hint_behind')
      : !length || kind === 'comment' || busy || options.hidden ? ''
      : u.mode === 'idle' ? tx(asking ? 'hint_ask' : 'hint_pick')
      : chosen ? tx('hint_only', { button: alone.textContent }) : '';
    one(status, outcome(u, card, kind, kind !== 'comment' && !options.hidden && !locked), (o) => shown(o, id, node), false);
    const nudged = !busy && u.renewed && !u.note ? tx('nudge', { at: clock(u.renewed / 1000 + skew) }) : '';
    nudge.hidden = !nudged;
    nudge.textContent = nudged;
  };
  node.focusFirst = () => { if (kind === 'comment') area.focus(); else focusOn(options.querySelector('[data-now]') || options.querySelector('button')); };
  /** He asks about this part. What he wrote before stays, a name that he wrote nothing behind goes. */
  node.ask = (part) => {
    byHand(() => {
      area.value = [written(id), askOf(part)].filter(Boolean).join('\n');
      u.asked.add(askOf(part));
      if (u.pending) u.pending.box = null; // he asks for it now, whatever stood there when he sent
      wrote();
      area.focus(); // not without scrolling: a phone lifts the box above its keyboard only then
      area.setSelectionRange(area.value.length, area.value.length);
      node.querySelector('.send').scrollIntoView({ block: 'nearest' }); // the end of his text stands right above it
    });
    // Now he writes. A phone brings its keyboard only after this, and lifts the buttons to where his finger has just been.
    if (!mouse) { coming = tick() + KEYBOARD; for (const b of node.querySelectorAll('button')) rest(aimOf(b), KEYBOARD); }
  };
  if (!CSS.supports('field-sizing', 'content')) requestAnimationFrame(() => keepStill(grow, null, SLIP));
  return node;
}

/** What the status line under a panel has to say, as data. `free`: the answers are on offer in it. */
function outcome(u, card, kind, free) {
  if (u.mode === 'saving') return { is: 'saving' };
  const a = card.answer || u.note?.stands, text = written(card.id), t = u.pending;
  // Under a decided question the line above says what became of the click before his words.
  const flash = u.flash && { at: u.flash.at, part: u.flash.part, ...(kind === 'answer' && { only: u.flash.tap?.is === 'lost', went: aboutTap(u.flash.tap, free && !u.note ? 'pick' : '') }) };
  const note = u.note && { is: u.note.code, noted: flash, kept: u.note.kept, own: u.note.own, later: u.note.later, wrote: !!text, renewed: u.renewed, tried: u.note.tried, stands: a && { label: words(a), text: a.text, at: a.at, choice: a.choice }, options: card.options };
  if (u.mode === 'failed') return { is: 'failed', note, why: u.why, unsure: u.unsure, choice: t.choice, empty: !t.choice && !text, edited: (text || null) !== t.text,
    name: t.choice ? labelOf(t.choice, card) || t.label || t.choice : '', // a retry that would record an answer names it
    tap: inDoubt(t.after) ? tx(u.unsure ? 'tap_unsure_too' : 'tap_unsure', { label: t.after.label }) : aboutTap(t.after) };
  return note || (flash ? { is: 'flash', ...flash } : null);
}
/** The name of a button, and the word that says that it was not saved, are not broken in two at the end of a line. */
const WHOLE = new RegExp(`(${tx('keep_whole')})`);
const names = (text) => text.split(WHOLE).map((t, i) => (i % 2 ? h('span', { class: 'whole' }, t) : t));
function shown(o, id, box) {
  // The newest outcome first. While his words are not saved, 知道了 would take them out of his sight.
  if (o.note) return h('div', {}, shown({ ...o, note: null }, id, box), shown({ ...o.note, stuck: true }, id, box));
  if (o.noted) return h('div', {}, shown({ is: 'flash', at: o.noted.at, only: o.noted.only, went: o.noted.went }), shown({ ...o, noted: null }, id, box));
  const fine = (text) => h('button', { type: 'button', class: 'btn', onclick: (e) => {
    if (stray(e)) return;
    const left = written(id);
    release(id);
    adrift();
    if (left) my(id).panel = 'comment'; // not sent yet: they stand open under the decided row
    keepStill(render, null, SLIP);
  } }, text);
  const wrote = o.wrote ? tx('words_kept', { button: tx('send_only') }) : '', lost = o.tried ? tx('tried_lost', { label: o.tried }) : '';
  // Of two clicks on one answer the first is saved: only the last press was not. Once he has sent words, that was not the last.
  const latter = o.tried && o.tried !== o.stands?.label ? lost : o.later ? '' : tx('this_lost');
  const bad = (text) => h('div', { class: 'notice' }, h('p', { class: 'bad' }, h('b', { 'aria-hidden': 'true' }, '! '), names(text)));
  if (o.is === 'saving') return h('p', { class: 'busy' }, loader(), tx('saving'));
  if (o.is === 'flash') {
    const good = h('p', { class: 'good' }, `✓ ${tx(o.only ? 'saved_only' : o.part && !o.went ? 'saved_part' : 'saved_at', { at: clock(o.at) })}`);
    return o.went ? h('div', {}, good, h('p', {}, names(o.went))) : good; // green is only what was saved
  }
  if (o.is === 'failed') {
    const what = o.empty ? 'fail_gone' : o.choice ? 'fail_pick' : 'fail_words';
    const again = !o.unsure || o.empty ? '' : tx(o.choice ? (o.edited ? 'again_with' : 'again_same') : `again_${o.tap ? 'only_' : ''}${o.edited ? 'new' : 'same'}`, { button: tx('retry') });
    const n = bad(run(tx(o.unsure ? `${what}_unsure` : what, { label: o.name, why: o.why }), again, o.tap));
    n.append(h('button', { type: 'button', class: 'btn retry', onclick: (e) => {
      if (stray(e, o.choice && id)) return;
      if (o.empty) { giveUp(id); keepStill(render, typingIn(), SLIP); } else send(id, my(id).pending.choice, box, e.detail === 0);
    } }, o.empty ? tx('drop_words') : o.name ? tx('retry_pick', { label: o.name }) : tx('retry')));
    return n;
  }
  if (o.is === 'taken') { const n = bad(run(o.own ? latter : lost, tx('taken_now', { label: o.stands?.label || '' }))); if (!o.stuck) n.append(fine(tx('ok'))); return n; }
  if (o.is === 'reworded') return bad(run(o.renewed ? tx('reworded_at', { at: clock(o.renewed / 1000 + skew) }) : tx('reworded'), tx(o.wrote ? 'read_again_words' : 'read_again')));
  if (o.is === 'closed') { const gone = run(lost, tx('withdrawn_now'), wrote), n = lost ? bad(gone) : h('div', { class: 'notice' }, h('p', {}, names(gone))); if (!o.stuck) n.append(fine(tx('ok'))); return n; }
  if (o.is === 'only_owner') return h('p', { class: 'hint' }, tx('only_owner'));
  const stands = tx(o.stands?.text ? 'stands_words' : 'stands', { when: when(o.stands?.at), label: o.stands?.label || '', words: o.stands?.text });
  const n = bad(o.own ? run(tx('own_saved', { stands }), latter) : run(tx('elsewhere', { stands }), o.kept ? tx('elsewhere_kept') : lost));
  n.append(h('div', { class: 'options' }, fine(tx('use_that')),
    o.options.filter((x) => x.id !== o.stands?.choice).map((x) => h('button', { type: 'button', class: 'btn', 'data-choice': x.id,
      onclick: (e) => { if (!stray(e, id)) send(id, x.id, box, e.detail === 0); } }, tx('change_to', { label: x.label })))));
  return n;
}

// ─── 需要你 ───────────────────────────────────────────────────────────

const quote = (text) => (text ? h('blockquote', {}, text) : null);
/** His own words stand open. A long text shows its beginning, what an assistant typed only its name. */
function said1(e, time, open) {
  if (!e?.text) return e?.choice && time ? h('p', { class: 'meta' }, `${words(e)} · ${time}`) : null;
  const chars = [...e.text], k = `said:${e.id}`, turn = (text) => [h('span', { class: 'open' }, text), h('span', { class: 'open shut' }, tx('fold'))];
  if (e.by_assistant) return h('details', { class: 'told', 'data-k': k }, h('summary', { class: 'meta' }, h('span', {}, tx(!time ? 'told_who' : open ? 'told_open' : 'told', { time })), turn(tx('see_inside'))), quote(e.text));
  if (time) return [h('p', { class: 'meta' }, `${words(e)} · ${time}`), said1(e)];
  if (chars.length <= LONG) return quote(e.text);
  return h('details', { class: 'told', 'data-k': k }, h('summary', {}, h('blockquote', {}, `${chars.slice(0, LONG - 40).join('')}…`), turn(tx('see_text'))), quote(e.text));
}
const said = (list, open) => (list || []).map((e) => h('div', { class: 'said' }, said1(e, when(e.at), open)));
function receipt({ receipt: sent }) {
  if (!sent) return null;
  return h('p', { class: 'meta receipt' }, tx(sent.via === 'window' ? 'sent_window' : 'sent_log', { to: sent.to, when: when(sent.at) }));
}
const sources = (list) => (list?.length ? h('p', { class: 'links' }, list.map((s) => link(s.url, s.label || tx('source')))) : null);
/** '2026-12-28' or a full time; a time without a zone is not guessed at, it is shown as written. */
function due(d) {
  if (/^\d{4}-\d\d-\d\d$/.test(d || '')) return tx('due_day', { day: plainDay(d) });
  if (!/T\d\d:\d\d.*(Z|[+-]\d\d:\d\d)$/.test(d || '') || Number.isNaN(Date.parse(d))) return d ? tx('due_as_written', { due: d }) : '';
  const ts = Date.parse(d) / 1000, midnight = clock(ts) === '00:00';
  return tx(`due_${midnight ? 'night' : 'time'}${ts < now() ? '_past' : ''}`, midnight ? { day: dayName(ts - 60) } : { when: when(ts) });
}

/** The question, what we advise, and the answers under it; then the rest, for him who wants to know more. What he has to do
    with his own hands stands above the answers too: they are for when he has done it. */
function fullCard(item) {
  const id = item.card.id, head = h('div', { class: 'head' }), foot = h('div', {}), body = h('div', { class: 'body' }), box = panel(id, 'answer');
  const node = h('li', { class: 'card', 'data-card': id }, head, foot, body);
  node.patch = ({ card: c }) => {
    const text = { ...c, answer: null, position: 0, updated_at: 0, rev: 0, me: canAnswer(), from: notes?.from(c) };
    const asking = (part) => (text.me ? h('button', { type: 'button', class: 'ask', 'data-ask': part, 'aria-label': tx('ask_this_part', { part }), onclick: (e) => {
      if (stray(e)) return;
      if (my(id).mode === 'saving') missed(e, tx(my(id).pending?.choice ? 'busy_pick' : 'busy_words')); else box.ask(part);
    } }, tx('ask_part')) : null);
    const all = parts(c).slice(0, 5), first = all.filter((p) => p[1] && (p[0] === tx(c.recommend ? 'part_advice' : 'part_what') || (c.by_hand && p[0] === tx('part_how'))));
    const list = (some) => { const has = some.filter(([, v]) => v); return has.length ? h('dl', {}, has.map(([k, v]) => h('div', {}, h('dt', {}, k, asking(k)), h('dd', {}, v)))) : null; };
    if (![head, body].some((n) => n.firstChild && selecting(n))) { // both or none: he marks words of the one, and the other stays with it
    one(head, text, () => h('div', {},
      h('p', { class: 'top-line' }, h('span', { class: 'no', 'aria-hidden': 'true' }, c.number || '·'), c.due ? h('span', { class: 'due' }, due(c.due)) : null, c.by_hand ? h('span', { class: 'hand' }, tx('by_hand')) : null),
      h('h3', {}, c.title), list(first)));
    one(body, text, () => h('div', {}, list(all.filter((p) => !first.includes(p))),
      c.more?.map((m, i) => h('details', { class: 'fold long', 'data-k': `more:${i}` }, h('summary', {}, m.title), asking(m.title), h('p', {}, m.text))),
      sources(c.sources), notes?.behind(c), said(c.comments, true), receipt(c)));
    }
    // A click answers the words on the screen. They stay behind while a part of them is marked with the mouse.
    if ([head, body].every((n) => n.rows.get('one')?.sig === JSON.stringify(text))) {
      const asks = JSON.stringify([c.title, c.what, c.how, c.if_yes, c.if_nothing, c.recommend, c.recommended, c.more, c.options, c.by_hand]);
      if (box.asks && box.asks !== asks) Object.assign(my(id), { renewed: Date.now(), since: tick() });
      Object.assign(box, { asks, rev: c.rev });
    }
    node.classList.toggle('gone', my(id).note?.code === 'closed');
    if (canAnswer()) { if (box.parentNode !== foot) foot.replaceChildren(box); box.patch(); } else {
      one(foot, c.options, () => h('div', { class: 'panel' }, h('ul', { class: 'plain' }, c.options.map((o) => h('li', {}, o.label, o.id === c.recommended ? tx('recommended_mark') : ''))), h('p', { class: 'hint' }, tx('only_owner'))));
    }
  };
  return node;
}

/** The panel that opens under a saved line or a decided row. */
function slot(id) {
  const node = h('div', { class: 'slot' });
  let kind = '', box = null;
  node.show = () => {
    const want = canAnswer() ? my(id).panel : '';
    if (want !== kind) { kind = want; box = kind ? panel(id, kind) : null; node.replaceChildren(...(box ? [box] : [])); }
    box?.patch();
    return box;
  };
  return node;
}
const act = (id, kind, label) => h('button', { type: 'button', class: 'btn ghost', 'data-act': kind, onclick: (e) => {
  if (stray(e)) return;
  const li = e.currentTarget.closest('[data-card]'), u = my(id), card = cardOf(id);
  u.panel = u.panel === kind ? '' : kind;
  if (u.panel && outdated(u, card)) refused(id, whyNot(card), card.answer);
  byHand(render);
  if (u.panel) li.querySelector('.slot').firstChild?.focusFirst();
} }, label);

function savedLine(item) {
  const id = item.card.id, line = h('div', { class: 'line' }), under = slot(id);
  const node = h('li', { class: 'saved', 'data-card': id }, line, under);
  node.patch = ({ card, event }) => {
    const left = unsent(id, card), can = card.can_change, flash = my(id).flash, noted = !!flash && flash.id !== event.id, went = aboutTap(flash?.tap, can ? 'change' : '');
    const again = needsChoice(card);
    one(line, { event, again, receipt: card.receipt, title: card.title, left, can, noted, went, done: card.state === 'done' && (card.done?.text || '-') }, () => h('div', {},
      h('p', { class: 'what' }, card.title),
      h('p', {}, h('b', { class: 'good' }, `✓ ${tx('saved_at', { at: clock(event.at) })}`), ` · ${event.label}`, event.text ? ` · ${tx('quoted', { text: event.text })}` : ''),
      // Leave the same line in place while the delivery result is on its way.
      receipt(card) || h('p', { class: 'meta' }, tx('sending_notice')),
      again ? h('p', { class: 'meta' }, tx('needs_choice')) : null,
      noted ? h('p', { class: 'good' }, `✓ ${tx('saved_too')}`) : null, went ? h('p', {}, names(went)) : null,
      can ? null : h('p', { class: 'meta' }, tx(card.state === 'done' ? 'done' : 'taken_comment')),
      card.done?.text ? h('p', { class: 'after' }, card.done.text) : null,
      left ? h('p', { class: 'meta' }, left) : null, (left && !my(id).pending) || !can ? act(id, 'comment', tx('comment')) : null,
      can ? act(id, 'change', tx('change')) : null), false);
    under.show();
  };
  return node;
}

/** To a question or a note, and the keyboard with it. */
function goTo(row) {
  const head = row?.querySelector(':scope.task > a, h3, .what, button');
  touchedAt += 1; // letters that come late put him back only where nobody has led him on: see show()
  byHand(() => row?.scrollIntoView({ block: 'start' }));
  if (head && !head.matches('button, a')) head.tabIndex = -1;
  head?.focus({ preventScroll: true });
}
/** Every question by its title, so that he sees what they are before he reads one.
    One he has just answered stays, ticked, as long as its line does. */
function tocRow(item) {
  return h('li', { class: item.done ? 'over' : null }, h('span', { class: 'when' }, item.word),
    h('a', { href: item.note ? '/notes/' + item.id : '#/', onclick: (e) => {
      if (stray(e)) { e.preventDefault(); return; }
      if (item.note) return;
      e.preventDefault(); e.stopPropagation();
      goTo(document.querySelector(`#cards [data-card="${CSS.escape(item.id)}"]`));
    } }, h('span', {}, item.done ? '✓ ' : '', item.title, item.part ? h('span', { class: 'meta' }, ` · ${PART.label}`) : null, item.lost ? h('span', { class: 'bad' }, ` · ${tx('no_reply')}`) : null)));
}
function renderNeed() {
  const list = openList(), items = [], size = new Map(), asked = new Set(state.cards.map((c) => c.id));
  drawn = list.map((c) => c.id);
  const grouped = list.some((c) => c.group);
  let group;
  for (const card of list) if (asked.has(card.id)) {
    const key = card.group || '';
    size.set(key, (size.get(key) || 0) + 1);
  }
  for (const card of list) {
    const u = my(card.id), key = card.group || '';
    if (grouped && key !== group) items.push({ key: `g:${key}`, group: key || tx('other_questions'), n: size.get(key) || 0 });
    group = key;
    items.push(u.saved ? { key: `${card.id}:line`, card, event: u.saved } : { key: `${card.id}:card`, card });
  }
  sync($('cards'), items, (i) => i.key, (i) => (i.group ? h('li', { class: 'group' }, h('h3', { 'data-section': i.group, 'data-count': i.n }, i.group, i.n ? [' ', h('span', { class: 'px' }, i.n)] : null)) : i.event ? savedLine(i) : fullCard(i)));
  let word = '';
  const titles = items.filter((i) => i.card).map(({ card: c, event }) => {
    const name = (c.group || '').split(/[，,]/)[0], row = { id: c.id, title: c.title, word: name === word ? '' : name, done: !!event, part: !event && c.comments?.some((e) => e.choice === PART.id), lost: !event && my(c.id).mode === 'failed' && (!!my(c.id).pending?.choice || inDoubt(my(c.id).pending?.after)) };
    word = name;
    return row;
  });
  const own = notes && state.notes ? notes.titles() : [];
  titles.push(...own.filter((t) => !t.gone).map((t, i) => ({ ...t, note: true, word: i ? '' : tx('view_notes') })));
  sync($('toc'), titles.length > 1 ? titles : [], (t) => `${t.note ? '#' : ''}${t.id}`, tocRow, false);
  $('toc').hidden = titles.length < 2;
  $('no-cards').hidden = titles.length + own.length > 0;
  $('no-cards').textContent = tx('no_cards');
}

// ─── 已决定 ───────────────────────────────────────────────────────────

function decidedRow(item) {
  const id = item.id, body = h('div', {}), under = slot(id), acts = h('div', { class: 'acts' }), flash = h('div', {});
  const node = h('li', { class: 'row', 'data-card': id }, body, flash, acts, under);
  node.patch = (c) => {
    const a = c.answer, old = !!a && (c.source !== 'board' || a.source !== 'board');
    const stand = tx(c.state === 'done' ? 'done' : c.state === 'taken' ? (old ? 'taken' : 'taken_comment') : !a ? 'withdrawn' : needsChoice(c) ? (canAnswer() ? 'needs_choice' : 'waiting_choice') : c.can_change ? 'stands_open' : 'stands_shut');
    one(body, { ...c, position: 0, updated_at: 0 }, () => h('div', {},
      h('h3', {}, c.title),
      a ? h('p', { class: 'pick' }, h('span', { class: 'meta' }, a.by_assistant ? tx('by_assistant') : a.choice || a.label ? tx('you_picked') : ''), h('b', {}, a.label || a.choice || tx('only_words')), h('span', { class: 'meta' }, when(a.at))) : null,
      said1(a),
      c.changed_from?.map((e) => h('div', { class: 'said' }, h('p', { class: 'meta' }, tx('picked_before', { label: words(e), when: when(e.at) })), said1(e))),
      said(c.comments), receipt(c), notes?.behind(c),
      h('p', { class: `state ${c.state}` }, h('span', { class: 'mark', 'aria-hidden': 'true' }), stand,
        c.state === 'done' ? h('span', { class: 'meta' }, when(c.done.at)) : c.state === 'taken' ? h('span', { class: 'meta' }, when(c.taken.at)) : null),
      c.done?.text ? h('p', { class: 'after' }, c.done.text) : c.taken?.text ? h('p', { class: 'after' }, c.taken.text) : null,
      old && !c.done && !c.taken ? h('p', { class: 'after quiet' }, tx('after_unknown')) : null), false);
    one(acts, canAnswer() ? c.can_change : null, () => h('div', {}, c.can_change ? act(id, 'change', tx('change')) : null, act(id, 'comment', tx('comment'))), false);
    const u = my(id), lost = !u.panel && canAnswer() && outdated(u, c) ? labelOf(u.pending.choice, c) || u.pending.label || '…' : null, left = lost ? null : unsent(id, c);
    const went = aboutTap(u.flash?.tap, c.can_change ? 'change' : '');
    one(flash, went || (!u.panel && (u.flash || left || lost)) ? { at: u.panel ? null : u.flash?.at, only: u.flash?.tap?.is === 'lost', went, left, lost, gone: c.state === 'closed', adrift: c.adrift, now: words(a), can: c.can_change } : null, (f) => h('div', {},
      f.at ? h('p', { class: 'good' }, `✓ ${tx(f.only ? 'saved_only' : 'saved_at', { at: clock(f.at) })}`) : null, f.went ? h('p', {}, names(f.went)) : null,
      f.left ? h('p', { class: 'after quiet' }, f.left) : null,
      f.lost ? h('div', { class: 'notice' }, h('p', { class: 'bad' }, h('b', { 'aria-hidden': 'true' }, '! '), run(tx('lost_then', { label: f.lost }), tx(f.gone ? 'nothing_to_do' : f.can ? 'counts_change' : 'counts_taken', { label: f.now }))),
        h('button', { type: 'button', class: 'btn', onclick: (e) => {
          if (stray(e)) return;
          dropTry(id);
          if (f.adrift) state.decided = state.decided.filter((x) => x.id !== id);
          adrift();
          keepStill(render, null, SLIP);
        } }, tx('ok'))) : null), false);
    under.show();
  };
  return node;
}

function renderDecided() {
  const all = state.decided.filter((c) => !my(c.id).held), full = opened.has('decided');
  const find = full ? $('find').value.trim().toLowerCase() : '';
  const hit = (c) => [c.title, c.answer?.label, c.answer?.text, c.done?.text, ...(c.comments || []).map((e) => e.text)].some((t) => t && t.toLowerCase().includes(find));
  // A row with an open box, with words not sent or just saved stays, whatever the filter or the newest eight say.
  const list = all.filter((c, i) => my(c.id).panel || my(c.id).flash || my(c.id).pending || unsent(c.id, c) || (full ? !find || hit(c) : i < SHOWN));
  sync($('decided'), list, (c) => c.id, decidedRow);
  Object.assign($('h-decided').dataset, { section: tx('view_decided'), count: all.length });
  $('filter').hidden = !full || all.length <= SHOWN;
  $('decided-none').hidden = list.length > 0;
  $('decided-none').textContent = find ? tx('not_found', { text: $('find').value.trim() }) : tx('none_decided');
  $('decided-more').hidden = all.length <= SHOWN;
  $('decided-more').textContent = tx(full ? 'only_latest' : 'show_all', { n: full ? SHOWN : all.length });
  $('decided-more').setAttribute('aria-expanded', String(full));
}

// ─── Parts read from elsewhere: how fresh, and lists that open ───────

const body = (name) => state[name]?.body || null;
/** {at, text, bad}: when this part was read, and plainly when it is behind. */
function freshness(name) {
  const s = state[name];
  if (!s || !s.at) return { bad: true, text: tx(s?.error ? 'never_read' : 'not_begun') };
  if (s.error || now() - s.at > OLD[name]) return { bad: true, text: tx('behind', { at: isToday(s.at) ? clock(s.at) : when(s.at) }) };
  return { text: tx('read_at', { at: clock(s.at) }) };
}
const fresh = (name, more = '') => { const f = freshness(name); return h('p', { class: f.bad ? 'fresh behind' : 'fresh' }, f.text, more); };

/** A list that shows its first `n` and opens in place. */
function rows(key, items, build, n = 5) {
  const all = opened.has(key), rest = items.length - n;
  return [h('ul', { class: 'rows' }, (all ? items : items.slice(0, n)).map(build)),
    rest > 0 ? h('button', { type: 'button', class: 'more', 'aria-expanded': String(all), 'data-more': key }, all ? tx('fold') : tx('show_more', { n: rest })) : null];
}
document.addEventListener('click', (e) => {
  const key = e.target.closest?.('[data-more]')?.dataset.more;
  if (!key) return;
  const shut = opened.delete(key);
  if (!shut) opened.add(key);
  byHand(() => {
    render();
    if (shut) document.querySelector(`.view:not([hidden]) [data-more="${key}"]`)?.scrollIntoView({ block: 'nearest' });
  });
});
/** A part in short, beside the questions. */
const brief = (view, ...kids) => h('div', {}, h('h2', {}, VIEWS.find((v) => v[0] === view)[2]), kids,
  h('p', {}, h('a', { class: 'go', href: `#/${view}` }, h('span', { class: 'to' }, GO[view]), arrow())));
/** What the parts from other files add in this place, see boardParts. */
const added = [];
const keysOf = (place) => added.filter((p) => p[place]).map((p) => p[place].key());
const nodesOf = (place) => added.filter((p) => p[place]).map((p) => p[place].build());

// ─── 正在做 ───────────────────────────────────────────────────────────

const LANES = [['stuck', '!'], ['asks', '?'], ['working', ''], ['idle', ''], ['resting', ''], ['finished', '']].map(([key, mark]) => [key, tx(`lane_${key}`), mark]);
const lanesIn = (key) => {
  const items = body('lanes')?.lanes;
  return Array.isArray(items) ? items.filter((l) => l?.state === key && typeof l.name === 'string') : [];
};
const laneDots = () => h('p', { class: 'dots', 'aria-hidden': 'true' }, LANES.flatMap(([key]) => lanesIn(key).map(() => h('i', { class: key }))));

/** "Shop: ...": what it is about stands out, so that the list can be skimmed. */
const PRODUCT = new RegExp(tx('product_first'), 's');
function about(text) {
  const m = PRODUCT.exec(text);
  return m ? [h('b', {}, m[1]), m[2]] : text;
}
function lane(l, short) {
  const meta = [l.named ? null : l.name, l.since ? tx('lane_since', { when: when(l.since) }) : null].filter(Boolean).join(' · ');
  return h('li', { class: `row ${l.state}` },
    h('p', { class: 'say' }, l.doing ? about(l.doing) : tx(l.doing_source ? 'lane_no_words' : 'lane_nothing')),
    l.why ? h('p', { class: 'why' }, l.why) : null,
    l.his ? h('p', { class: 'why his' }, tx('lane_his'), l.his.card
      ? h('a', { href: '#/', onclick: (e) => lead(e, () => goTo(document.querySelector(`#cards [data-card="${CSS.escape(l.his.card)}"]`))) }, l.his.title)
      : h('a', { href: `/notes/${l.his.note}` }, tx('lane_his_note'))) : null,
    short ? null : l.doing_source || l.asks_source ? h('details', { 'data-k': `lane:${l.name}` }, h('summary', { class: 'meta' }, meta, h('span', { class: 'open' }, tx('original'))),
      l.asks_source ? h('p', { class: 'source screen', lang: 'en' }, l.asks_source) : null, l.doing_source ? h('p', { class: 'source', lang: 'en' }, l.doing_source) : null) : h('p', { class: 'meta alone' }, meta));
}
const waitsForHim = (list) => list.some((l) => l.his);
const counts = (data) => h('p', { class: 'counts' }, LANES.map((g, i) => (data[i].length ? heading(g, data[i].length) : null)));
const heading = ([key, label, mark], n) => h('span', { class: `title ${key}` }, mark ? h('b', { 'aria-hidden': 'true' }, mark) : null, label, ' ', h('span', { class: 'px' }, n));

const WORK = [
  ['asks', tx('work_asks'), '?'],
  ['working', tx('work_active'), ''],
  ['idle', tx('work_waiting'), ''],
  ['finished', tx('note_news'), ''],
];

function taskRow(t, session) {
  const stage = t.stage === 'doing' || t.late ? null : tx(`work_${t.stage}`);
  const started = t.stage === 'doing' ? tx('begun_at', { when: when(t.since) }) : when(t.since);
  const meta = [stage, t.who ? tx('work_by', { name: t.who }) : null, started, `#${t.note}`].filter(Boolean).join(' · ');
  return h('li', { class: 'row task', 'data-task': t.note },
    h('a', { href: `/notes/${t.note}` },
      h('span', { class: 'say' }, t.step ? h('span', { class: 'step' }, tx(`work_step_${t.step}`)) : null,
        h('span', { class: 'to' }, t.title)), arrow(),
      t.late ? h('strong', { class: 'why' }, tx('work_late')) : null,
      t.detail && !t.card ? h('span', { class: t.stage === 'asking' ? 'why his' : 'progress' }, t.detail) : null,
      session ? null : h('span', { class: 'meta' }, meta)),
    t.card ? h('p', { class: 'why his' }, notes.toCard(t.card, t.detail)) : null,
    session ? h('details', { class: 'told', 'data-k': `assigned:${session.name}` },
      h('summary', { class: 'meta' }, meta, h('span', { class: 'open' }, tx('work_window'))),
      h('ul', { class: 'rows' }, lane(session))) : null);
}

// The server sends fixed deadlines. The page clock advances even on a 304.
function currentTasks() {
  const at = now();
  return (state.work || []).filter((t) => t.until == null || at < t.until)
    .map((t) => ({ ...t, late: t.reply_due != null && at >= t.reply_due }));
}

function renderDoing() {
  const b = body('lanes'), data = LANES.map(([key]) => lanesIn(key));
  const tasks = currentTasks(), groups = WORK.map((g) => tasks.filter((t) => t.group === g[0]));
  const assigned = new Set(tasks.map((t) => t.who).filter(Boolean));
  const other = data.map((group) => group.filter((l) => !assigned.has(l.name)));
  const sections = tasks.length ? LANES.map(([key, label, mark]) => [key, tx('work_session', { label }), mark]) : LANES;
  const windows = new Map(data.flat().map((l) => [l.name, l]));
  const more = WORK.map(([key]) => opened.has('work:' + key));
  one($('doing'), { data, tasks, expanded: more, more: keysOf('doing'), f: freshness('lanes'), day: dayOf.format(now() * 1000) }, () => h('div', {},
    h('div', { class: 'sum' }, tasks.length ? [
      h('p', { class: 'dots', 'aria-hidden': 'true' }, groups.flatMap((items, i) => items.map(() => h('i', { class: WORK[i][0] })))),
      h('p', { class: 'counts' }, groups.map((items, i) => items.length ? heading(WORK[i], items.length) : null)),
    ] : [fresh('lanes'), b ? [laneDots(), counts(data)] : null]),
    h('div', { class: 'list' },
      groups.map((items, i) => !items.length ? null : h('section', { class: 'block' },
        h('h3', { 'data-section': WORK[i][1], 'data-count': items.length }, heading(WORK[i], items.length)),
        rows('work:' + WORK[i][0], items, (t) => {
          const session = windows.get(t.who);
          windows.delete(t.who);
          return taskRow(t, session);
        }, SHOWN))),
      tasks.length && b ? h('section', { class: 'block' },
        other.some((group) => group.length) ? h('h2', {}, tx('work_unassigned')) : null, fresh('lanes')) : null,
      b && !b.lanes?.length && !tasks.length ? h('p', { class: 'empty' }, tx('lanes_none')) : null,
      b?.incomplete ? h('p', { class: 'quiet' }, tx('lanes_incomplete')) : null,
      sections.map((g, i) => (!other[i].length ? null
        : i < 3 ? h('section', { class: 'block' }, h('h3', { 'data-section': g[1], 'data-count': other[i].length }, heading(g, other[i].length)),
          i < 2 && !waitsForHim(other[i]) ? h('p', { class: 'quiet' }, tx('lanes_in_hand')) : null, h('ul', { class: 'rows' }, other[i].map((l) => lane(l))))
          : h('details', { class: 'fold', 'data-k': `group:${g[0]}` }, h('summary', { 'data-section': g[1], 'data-count': other[i].length }, heading(g, other[i].length)), h('ul', { class: 'rows' }, other[i].map((l) => lane(l))))))), nodesOf('doing')));
  const urgent = [...data[1], ...data[0]].slice(0, 2), top = [...urgent, ...data[2].slice(0, 3 - urgent.length)];
  one($('brief-doing'), { top, n: data.map((d) => d.length), f: freshness('lanes') }, () => brief('doing', b ? [laneDots(), counts(data),
    data[0].length + data[1].length && !waitsForHim([...data[0], ...data[1]]) ? h('p', { class: 'quiet' }, tx('lanes_stopped_in_hand')) : null,
    h('ul', { class: 'rows' }, top.map((l) => lane(l, true)))] : null, freshness('lanes').bad ? fresh('lanes') : null));
}

// ─── 接下来 ───────────────────────────────────────────────────────────

const DIRECTION = Object.fromEntries(['choosing', 'started', 'finished', 'dropped'].map((k) => [k, tx(`way_${k}`)]));
/** What is being tried stands first, the ones with a result before the others; what is over comes last. */
const RANK = ['started', 'choosing', 'finished', 'dropped'];
const byNews = (list) => { const at = (x) => RANK.indexOf(x.state) * 2 + (x.result ? 0 : 1); return [...list].sort((x, y) => at(x) - at(y)); };
const way = (x) => h('li', { class: `row way ${x.state}` }, h('p', { class: 'state' }, h('span', { class: 'mark', 'aria-hidden': 'true' }), DIRECTION[x.state] || x.state),
  h('div', {}, h('h4', {}, x.title), h('p', {}, x.why), x.result ? h('p', { class: 'after' }, tx('way_result', { text: x.result })) : null));
function renderNext() {
  const d = byNews(body('directions')?.items || []), root = $('next'), day = dayOf.format(now() * 1000), more = added.filter((p) => p.next);
  if (!root.firstChild) root.append(h('section', { class: 'directions' }), ...more.map((p) => p.next.root));
  const over = d.filter((x) => RANK.indexOf(x.state) > 1), going = d.filter((x) => !over.includes(x));
  one(root.firstChild, { d, f: state.directions?.error, day, open: opened.has('ways') }, () => h('div', {}, h('h3', { 'data-section': tx('ways'), 'data-count': going.length }, tx('ways')),
    state.directions?.at ? h('p', { class: 'fresh' }, tx('ways_changed', { when: when(state.directions.at) })) : null,
    going.length ? rows('ways', going, way, SHOWN) : h('p', { class: 'quiet' }, tx('ways_none')),
    over.length ? h('details', { class: 'fold', 'data-k': 'over' }, h('summary', { 'data-section': tx('ways_over'), 'data-count': over.length }, h('span', { class: 'title' }, tx('ways_over'), ' ', h('span', { class: 'px' }, over.length))), h('ul', { class: 'rows' }, over.map(way))) : null));
  for (const p of more) guard(p.next.render);
  const top = d.filter((x) => x.state !== 'dropped').slice(0, 2);
  one($('brief-next'), { top, more: keysOf('next') }, () => brief('next',
    top.length ? h('ul', { class: 'rows' }, top.map((x) => h('li', { class: 'row' }, h('p', { class: 'say' }, x.title), h('p', { class: 'meta alone' }, DIRECTION[x.state])))) : more.length ? null : h('p', { class: 'quiet' }, tx('ways_none')),
    nodesOf('next')));
}

// ─── The sentence on top, the tabs, and everything together ──────────

function renderRest() {
  const l = body('lanes'), size = (k) => l?.counts?.[k] ?? lanesIn(k).length, f = freshness('lanes');
  one($('rest'), { l: l && LANES.map(([k]) => size(k)), him: waitsForHim(lanesIn('stuck')), f, more: keysOf('top'), day: dayOf.format(now() * 1000) }, () => h('span', {},
    l ? [tx('rest_working', { n: size('working') }), size('stuck') ? [TEXT.comma, waitsForHim(lanesIn('stuck')) ? h('b', { class: 'bad' }, tx('rest_stuck_his', { n: size('stuck') })) : tx('rest_stuck', { n: size('stuck') })] : '', size('asks') ? [TEXT.comma, tx('rest_asks', { n: size('asks') })] : '', f.bad ? tx('rest_behind', { at: clock(state.lanes.at) }) : '', TEXT.stop] : tx('rest_unread'),
    TEXT.gap, nodesOf('top')));
}
function renderTop() {
  // A note that waits for his words is a thing that waits for him: counted here, once. One with a card is that question.
  const own = notes && state.notes ? notes.titles() : [], n = state.cards.filter((c) => !my(c.id).saved).length + own.filter((t) => !t.done && !t.gone).length;
  one($('verdict'), n, () => h('span', {}, figures(n ? tx('verdict', { n }) : tx('verdict_none'))));
  const count = { need: n, notes: state.notes?.count }, at = views().find((v) => v[0] === route());
  sync($('tabs'), views().map(([key, href, label]) => ({ key, href, label, on: key === at[0], n: count[key] })), (t) => t.key, (t) => {
    const count = h('span', { class: 'px count' });
    const a = h('a', { href: t.href }, dots(ICONS[t.key], 'icon'), h('span', {}, t.label), count);
    a.patch = (x) => {
      if (x.on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      count.textContent = x.n || '';
      count.hidden = !x.n;
    };
    return a;
  });
  const by = at[0] === 'notes' ? count.notes : n; // the number belongs to the name beside it
  document.title = `${by ? `(${by}) ` : ''}${at[2]}`;
  $('jot').hidden = !notes || !state.notes;
  $('jot').classList.toggle('here', at[0] === 'notes');
  document.body.dataset.at = at[0];
}

function render() {
  broken = lacking;
  if (!state) one($('verdict'), tx(unreachable ? 'nothing_read' : 'reading'), (t) => h('span', {}, t));
  else {
    const box = typingIn(), id = box?.closest('[data-card]')?.dataset.card, caret = id && [box.selectionStart, box.selectionEnd];
    for (const part of [renderTop, renderRest, renderNeed, renderDecided, () => notes?.render(), renderDoing, renderNext, ...added.filter((p) => p.view).map((p) => p.render)]) guard(part);
    one($('foot'), { at: clock(readAt + skew) }, (f) => h('p', { class: 'meta' }, run(tx('foot', { at: f.at }), window.boardZone && tx('foot_zone', { zone: window.boardZone }))));
    show();
    guard(renderContents);
    sideStop();
    if (!drawnOnce && current === 'notes') setTimeout(() => notes.aim());
    drawnOnce = true;
    // The box he types in was built anew: he goes on where he was.
    const next = id && !box.isConnected && document.querySelector(`[data-card="${CSS.escape(id)}"] textarea`);
    if (next) { next.focus({ preventScroll: true }); next.setSelectionRange(...caret); }
  }
  const odd = unreachable || (broken ? tx('odd_part') : '');
  if (odd || state) {
    one($('offline'), odd ? { odd, at: unreachable && state ? readAt : 0 } : null, (o) => h('p', {},
      tx(o.at ? 'banner_old' : o.odd === tx('offline') ? 'banner_again' : 'banner', { odd: o.odd.replace(/[。.]$/, ''), at: clock(o.at + skew) }),
      h('button', { type: 'button', class: 'btn ghost', onclick: () => { if (lacking && !unreachable) location.reload(); else { misses = 0; poll(); } } }, tx('try_again'))));
    $('offline').hidden = !odd;
  }
}
/** The short column follows the questions; one taller than the window stops at its own end. */
function sideStop() {
  const side = document.querySelector('.side');
  const top = $('offline').offsetHeight + $('tabs').offsetHeight + 16;
  side.style.top = `${Math.min(top, innerHeight - side.offsetHeight - 24)}px`;
}

// One list for the current view. A part can opt in by marking its headings
// with data-section and data-count. Keep the actual nodes out of sync's keys.
const contents = $('contents'), toggle = $('section-toggle'), links = $('sections');
let sections = [], chosen = null, frame = 0;
function expand(open) {
  toggle.setAttribute('aria-expanded', String(open));
}
function markSection() {
  frame = 0;
  if (!sections.length) return;
  const edge = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) + 4;
  const end = scrollY > 0 && scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
  // Two headings can stand side by side. Honour a jump to either, and to
  // a short last section which cannot scroll all the way to the top.
  const tops = sections.map((node) => node.getBoundingClientRect().top);
  let at = 0;
  for (let i = 1; i < tops.length; i++) {
    if ((end || tops[i] <= edge) && tops[i] > tops[at] + 1) at = i;
  }
  if (chosen && Math.abs(chosen.y - scrollY) < 2 && sections.includes(chosen.node)) at = sections.indexOf(chosen.node);
  else chosen = null;
  const button = links.children[at]?.firstElementChild;
  if (!button || button.hasAttribute('aria-current')) return;
  links.querySelector('[aria-current]')?.removeAttribute('aria-current');
  button.setAttribute('aria-current', 'location');
  toggle.replaceChildren(...Array.from(button.children, (c) => c.cloneNode(true)));
  if (toggle.offsetHeight || links.contains(document.activeElement)) return;
  const box = links.getBoundingClientRect(), r = button.getBoundingClientRect();
  if (r.top < box.top) links.scrollTop += r.top - box.top;
  else if (r.bottom > box.bottom) links.scrollTop += r.bottom - box.bottom;
}
function scheduleMark() {
  if (!frame && sections.length) frame = requestAnimationFrame(markSection);
}
function renderContents() {
  const view = document.querySelector('.view:not([hidden])');
  sections = view ? [...view.querySelectorAll('[data-section]')].filter((n) => n.getClientRects().length) : [];
  contents.hidden = !sections.length;
  sync(links, sections.map(({ dataset: { section, count } }, i) => ({ section, count, i })),
    (item) => item.section, ({ section, count, i }) => h('li', {}, h('button', { type: 'button', onclick: () => {
      const target = sections[i];
      expand(false);
      if (!target.matches('summary')) target.tabIndex = -1;
      if (target.matches('summary')) target.parentElement.open = true;
      target.focus({ preventScroll: true });
      touchedAt += 1;
      byHand(() => target.scrollIntoView({ block: 'start' }));
      chosen = { node: target, y: scrollY };
      scheduleMark();
    } }, h('span', {}, section), count == null ? null : h('span', { class: 'px' }, count))), false);
  scheduleMark();
}
toggle.addEventListener('click', () => expand(toggle.getAttribute('aria-expanded') !== 'true'));
contents.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && toggle.offsetHeight) { expand(false); toggle.focus({ preventScroll: true }); }
});
for (const event of ['focusin', 'pointerdown']) document.addEventListener(event, (e) => {
  if (!contents.contains(e.target)) expand(false);
});
addEventListener('scroll', scheduleMark, { passive: true });
const bars = new ResizeObserver(() => {
  const style = document.documentElement.style;
  const height = $('offline').offsetHeight;
  style.setProperty('--banner', height + 'px');
  style.setProperty('--tabs', (getComputedStyle($('tabs')).position === 'sticky' ? $('tabs').offsetHeight : 0) + 'px');
  style.setProperty('--strip', toggle.offsetHeight + 'px');
  sideStop();
  scheduleMark();
});
for (const node of [$('main'), $('tabs'), $('offline'), toggle]) bars.observe(node);

// ─── Routes: the hash names the part, back works, places are kept ────

const OWN = { notes: () => notes && state?.notes }; // what is there for the owner only
const views = () => VIEWS.filter(([key]) => !OWN[key] || OWN[key]());
const address = () => location.hash || (location.pathname.startsWith('/notes') ? '#/notes' : '#/');
const route = () => (views().find((v) => v[1] === address().replace(/^(#\/notes)\/\d+$/, '$1')) || VIEWS[0])[0];
const places = (() => { try { return JSON.parse(sessionStorage.getItem('board.places')) || {}; } catch { return {}; } })();
let current = null;
function show() {
  const to = route();
  if (to === current) return;
  current = to;
  expand(false);
  chosen = null;
  for (const v of document.querySelectorAll('.view')) v.hidden = v.dataset.view !== to;
  for (const box of document.querySelectorAll('.view:not([hidden]) textarea')) fit(box); // what is hidden has no height to fit
  const { y = 0, id, by, top } = places[to] || {}, then = touchedAt;
  history.scrollRestoration = 'manual'; // Safari forgets it with every new entry
  const back = () => {
    shiftedAt = tick();
    scrollTo(0, y);
    // What stood above his question may have left meanwhile: the question comes back to its place, not the number.
    const spot = id && document.querySelector(`#cards [data-card="${CSS.escape(id)}"] ${by}`);
    if (spot?.getClientRects().length) scrollBy(0, spot.getBoundingClientRect().top - top);
  };
  back();
  document.fonts?.ready.then(() => { if (touchedAt === then && current === to) back(); }); // letters that come late move things
}
/** Where he is: how far down, and the question he is at with the place of its buttons, or of its title. */
function place() {
  const card = atCard(), by = ['.options', 'h3'].find((q) => inSight(card?.querySelector(q)));
  return by ? { y: scrollY, id: card.dataset.card, by, top: card.querySelector(by).getBoundingClientRect().top } : { y: scrollY };
}
const focusOf = {};
/** What had the focus when a part was left; its link again when the row was built anew. */
function heldIn(el) {
  if (el?.closest?.('.view:not([hidden])')) return el;
  const href = el?.getAttribute?.('href');
  return href ? document.querySelector(`.view:not([hidden]) a[href="${CSS.escape(href)}"]`) : null;
}
/** The part that the address names comes into sight. */
function go() {
  const from = current, was = document.activeElement, back = popped;
  if (from === route()) { popped = false; if (from === 'notes') notes.aim(back); return; }
  places[from] = place();
  focusOf[from] = was;
  // A click opens a part at its top; "back" returns to the place that was left.
  if (!popped) places[route()] = { y: 0 };
  byHand(render);
  popped = false;
  if (was?.closest?.('.view[hidden]')) (heldIn(focusOf[current]) || $(`h-${current}`)).focus({ preventScroll: true });
  if (current === 'notes') notes.aim(back);
}
addEventListener('hashchange', () => { enter(); entering?.then(poll); if (state) go(); });
/** The same at once, inside his press: only then does a phone bring its keyboard for a box that the page goes to. */
function lead(e, then) { e.preventDefault(); location.hash = e.currentTarget.getAttribute('href'); go(); then(); }
let popped = false;
addEventListener('popstate', () => {
  popped = !clicked; clicked = false;
  // Moving between different paths need not fire hashchange, even when the old entry had a hash.
  if (popped && state && (current === 'notes' || route() === 'notes')) go();
});
function visit(path, replace = false) {
  if (location.pathname !== path || location.hash) history[replace ? 'replaceState' : 'pushState'](null, '', path);
  popped = clicked = false;
  go();
}
document.addEventListener('click', (e) => {
  const a = e.target.closest?.('a[href^="/notes/"]');
  if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  visit(a.pathname);
  // A mouse selection can go straight to typing. Let keyboard users read from
  // the heading first, and keep the on-screen keyboard down on touch screens.
  if (a.dataset.id && e.detail && matchMedia('(min-width: 720px) and (hover: hover)').matches) focusOn($('note-say-' + a.dataset.id));
});
// A key that is held down is one press, not many.
let onButton = false; // where it went down: the press may have put the keyboard somewhere else
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  if (!e.repeat) onButton = !!e.target.closest?.('button');
  else if (onButton || e.target.closest?.('button')) e.preventDefault();
}, true);
// A phone's keyboard comes or goes, or he zooms, and what is under his finger moves. The bar of the browser is lower than this.
let tall = visualViewport?.height, calm;
visualViewport?.addEventListener('resize', () => {
  if (Math.abs(visualViewport.height - tall) > 120) for (const key of aims().keys()) rest(key, SLIP);
  clearTimeout(calm);
  calm = setTimeout(() => { tall = visualViewport.height; }, 500);
});
let clicked = false;
document.addEventListener('click', (e) => { const a = e.target.closest?.('a[href^="#/"]'); clicked = !!a && a.getAttribute('href') !== (location.hash || '#/'); }, true);
$('tabs').addEventListener('click', (e) => { if (!clicked && e.target.closest('a')) scrollTo(0, 0); });
addEventListener('pagehide', () => { if (current) places[current] = place(); try { sessionStorage.setItem('board.places', JSON.stringify(places)); } catch { /* private window */ } });

// ─── Notes, in notes.js ───────────────────────────────────────────────

const notes = window.boardNotes?.({
  tx, txn, run, $, h, sync, one, figures, link, loader, arrow, ask, uuid, tick, when, clock, quote: said1, stray, missed, tellLow, focusOn, keepStill, byHand, typingIn, inSight, render, poll, goTo, lead, fit, opened, sends, keys, KEYS,
  state: () => state, today: () => dayOf.format(now() * 1000), sent: () => { lastSave = tick(); etag = null; }, REASONS, LINGER, READ, SLIP, MAX_TEXT, REFUSED, MASKED,
  visit, now, currentTasks, here: () => route() === 'notes' && !document.hidden,
});

// ─── Parts from other files ──────────────────────────────────────────

/* A file that is loaded before this one may add parts: it puts functions into `window.boardParts`, and its last line puts
   its own address into `window.boardFiles`: without it the page says that something is missing. Each function gets the helpers
   and returns what it adds, all of it optional:
     view, name, icon, root, render()   a part of its own, `#/view`. `root` holds its content; `before` names the part it
                                        stands before, else it comes last; `own`: only the owner sees it
     brief: {key(), build()}            the same in short beside the questions; `go` is the text of its link
     top, doing: {key(), build()}       more of the sentence on top; more under the lanes
     next: {root, render(), key(), build()}   more under the new directions, and in their short form
     old: {reading: seconds}            from when on a reading counts as behind
   `build` returns what `h` takes; it runs again when `key` returns something else. */
const helpers = {
  tx, h, one, sync, link, loader, ask, tick, now, clock, when, plainDay, dayOf, keepStill, render, typingIn, body, fresh, freshness, rows, opened,
  today: () => dayOf.format(now() * 1000), here: (view) => !!state && route() === view, away: () => Date.now() - touchedAt > AWAY,
};
if ([...document.querySelectorAll('script[data-part]')].some((s) => !window.boardFiles?.includes(s.src))) lacking = true;
for (const make of window.boardParts || []) {
  let part = null;
  guard(() => { part = make(helpers); });
  if (!part) { lacking = true; continue; }
  added.push(part);
  Object.assign(OLD, part.old);
  if (!part.view) continue;
  const { view, name } = part, next = VIEWS.findIndex(([key]) => key === part.before);
  VIEWS.splice(next < 0 ? VIEWS.length : next, 0, [view, `#/${view}`, name]);
  Object.assign(ICONS, { [view]: part.icon || ['.......', '.#####.', '.#...#.', '.#...#.', '.#...#.', '.#####.', '.......'] });
  if (part.own) OWN[view] = canAnswer;
  const section = h('section', { class: 'view', 'data-view': view, 'aria-labelledby': `h-${view}` }, h('h2', { id: `h-${view}`, tabindex: '-1' }, name), part.root);
  section.hidden = true;
  $('main').insertBefore(section, document.querySelector(`.view[data-view="${part.before}"]`));
  if (!part.brief) continue;
  GO[view] = part.go;
  const place = h('section', { class: 'brief', id: `brief-${view}` }), { render: draw } = part;
  document.querySelector('.side').insertBefore(place, $(`brief-${part.before}`));
  part.render = () => { draw(); one(place, part.brief.key(), () => brief(view, part.brief.build())); };
}

// ─── Start ───────────────────────────────────────────────────────────

document.querySelector('.skip').addEventListener('click', (e) => { e.preventDefault(); $('main').focus(); });
$('toast').addEventListener('click', () => { $('toast').hidden = true; });
$('decided-more').addEventListener('click', () => {
  const shut = opened.delete('decided');
  if (!shut) opened.add('decided');
  keepStill(render, $('h-decided'), SLIP);
  if (shut) byHand(() => $('h-decided').scrollIntoView({ block: 'nearest' }));
});
$('find').addEventListener('input', () => keepStill(render, $('find'), SLIP));
document.addEventListener('visibilitychange', () => { if (!document.hidden) { shownAt = tick(); poll(); } else clearTimeout(pollTimer); });
addEventListener('focus', () => poll());
addEventListener('resize', sideStop);
addEventListener('scroll', () => { scrolledAt = tick(); if (scrolledAt - shiftedAt > 200) touchedAt = Date.now(); }, { passive: true });
for (const by of ['pointerdown', 'keydown']) addEventListener(by, () => { touchedAt = Date.now(); }, true);
addEventListener('keydown', () => { if (typingIn()) mouse = null; }, true);
for (const by of ['pointerdown', 'pointermove']) addEventListener(by, (e) => { mouse = e.pointerType === 'mouse' ? { x: e.clientX, y: e.clientY } : null; }, { passive: true, capture: true });
document.documentElement.addEventListener('mouseleave', () => { mouse = null; });
// Before any button hears of it: this press, and the one before it.
document.addEventListener('click', (e) => { prior = last; last = { at: tick(), x: e.clientX, y: e.clientY, counted: !!e.target.closest?.('button, a, summary') }; }, true);
// Two tabs of one browser show the same words, so that a key in one does not replace those of the other.
addEventListener('storage', (e) => {
  const id = /^board\.draft\.(.+)$/.exec(e.key || '')?.[1];
  if (notes && state?.notes && e.key?.startsWith('board.note.')) { notes.heard(e.key, e.newValue || ''); keepStill(render, typingIn()); }
  if (!id || !state) return;
  const u = my(id), text = e.newValue || '';
  if (u.mode === 'saving') { u.heard = text; return; }
  // The part that he has just asked for on this page stays.
  Object.assign(u, { draft: [text, inBox(id).bare].filter(Boolean).join('\n'), strange: !!text });
  keepStill(render, typingIn());
});
addEventListener('online', () => poll());
setInterval(leave, 500);

enter();
render();
poll();
})();
