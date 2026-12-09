#!/usr/bin/env python3
"""task_eta_tail.py — transcript records into tasks and background jobs, and the tail reader.

Split out of task-eta.py (which imports it from beside itself) when that file
reached 1,470 of its 1,500 lines. Two halves:

- ``Timeline`` turns transcript records, in file order, into turns, tasks
  (episodes) and background jobs. The live estimate and the fit both read it.
- The tail reader reads a transcript backwards until the last three task
  starts and decodes only the lines carrying a key the Timeline reads, so the
  status line never parses the whole file; ``iter_all_records`` is the full
  parse it must agree with.

Its guards are checked by task-eta.py's --self-test, which this file runs
when executed with --self-test, so a mutation written into this file is seen
by the self-test that imports it.

Stdlib only, python3 >= 3.8.
"""
# ─── Imports ───
import hashlib
import json
import os
import re
import stat
import sys
import time
from datetime import datetime as _dt

HERE = os.path.dirname(os.path.abspath(__file__))

# ─── Constants ───
TAIL_EPISODES = 3             # episode starts the tail reader goes back for earlier launches
TAIL_CAP = 32 << 20           # bytes read back from the end at most
EARLIER_CAP = 8 << 20         # bytes read before the latest episode start, looking for earlier launches
CHUNK = 1 << 20
LIGHT_MIN = 4000              # tool-result lines longer than this are cut, not decoded
EP_STARTERS = ('human', 'queued', 'sdk', 'peer')          # triggers that start a task


# ─── Transcript records -> turns, episodes, background jobs ───
def ts_ms(s):
    if not isinstance(s, str) or not s:
        return None
    try:
        return _dt.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000.0
    except ValueError:
        return None


_TUID = re.compile(r'<tool-use-id>([^<]+)</tool-use-id>')
_TASKID = re.compile(r'<task-id>([^<]{1,80})</task-id>')
_STATUS = re.compile(r'<status>([^<]{0,20})</status>')
_INTERRUPT = '[Request interrupted by user'


def trigger_kind(r):
    """human / queued / task-notification / wakeup / sdk / peer / auto-continuation / other."""
    o = r.get('turnOrigin')
    ok = r['origin'].get('kind') if isinstance(r.get('origin'), dict) else None
    if o == 'human':
        return 'queued' if r.get('promptSource') == 'queued' else 'human'
    if o == 'task_notification' or ok == 'task-notification':
        return 'task-notification'
    if o == 'scheduled':
        return 'wakeup'
    if o in ('sdk', 'peer'):
        return o
    if o == 'auto_continuation':
        return 'auto-continuation'
    return 'other'


def _text_of(cont):
    if isinstance(cont, str):
        return cont
    if isinstance(cont, list):
        return ''.join(b.get('text', '') for b in cont if isinstance(b, dict) and b.get('type') == 'text')
    return ''


def _bg_kind(name):
    return {'Workflow': 'workflow', 'Monitor': 'monitor', 'Agent': 'agent', 'Task': 'agent'}.get(name, 'bash')


class Timeline:
    """Consumes transcript records in file order.

    turns:    {t0, t1 (None while running), trig, last, ep}
    episodes: {t0, starter, turns: [turn index], bgs: [bg]}
    bg:       [launch_ms, done_ms or None, kind, expire_ms or None]
    """

    def __init__(self):
        self.turns = []
        self.episodes = []
        self.calls = {}           # tool_use id -> [start_ms, kind]
        self.bg_by_tuid = {}
        self.task_to_tuid = {}
        self.cur = None
        self.seen_triggers = set()

    def _close_turn_fallback(self):
        if self.cur is not None and self.cur['t1'] is None:
            self.cur['t1'] = self.cur['last']

    def _mark_done(self, text, ts):
        m = _TUID.search(text)
        tuid = m.group(1) if m else None
        if not tuid:
            m = _TASKID.search(text)
            tuid = self.task_to_tuid.get(m.group(1)) if m else None
        if tuid and _STATUS.search(text) and tuid in self.bg_by_tuid:
            bg = self.bg_by_tuid[tuid]
            if bg[1] is None:
                bg[1] = ts

    def _launch(self, tuid, ts, kind):
        bg = [ts, None, kind, None]
        self.bg_by_tuid[tuid] = bg
        if self.episodes:
            self.episodes[-1]['bgs'].append(bg)

    def _stop(self, task_id, ts):
        """TaskStop / KillShell: the job ends at the call. No completion notice follows a stop, so
        without this a stopped job stays in flight until it ages out."""
        bg = self.bg_by_tuid.get(self.task_to_tuid.get(task_id)) if isinstance(task_id, str) else None
        if bg is not None and bg[1] is None:
            bg[1] = ts

    def _unlaunch(self, tuid):
        """A launch whose call failed or was refused (a hook denial, a bad argument): it never ran."""
        bg = self.bg_by_tuid.pop(tuid, None)
        for ep in reversed(self.episodes if bg is not None else []):
            if any(b is bg for b in ep['bgs']):
                ep['bgs'] = [b for b in ep['bgs'] if b is not bg]
                return

    def feed(self, r):
        if not isinstance(r, dict):
            return
        t = r.get('type')
        if t not in ('user', 'assistant', 'system', 'attachment') or r.get('isSidechain'):
            return
        ts = ts_ms(r.get('timestamp'))
        if ts is None:
            return
        if t == 'user':
            self._feed_user(r, ts)
        elif t == 'assistant':
            self._feed_assistant(r, ts)
        elif t == 'system':
            if self.cur is None:
                return
            st = r.get('subtype')
            if st == 'turn_duration' and self.cur['t1'] is None:
                self.cur['t1'] = max(ts, self.cur['t0'])
            elif st in ('stop_hook_summary', 'compact_boundary') and self.cur['t1'] is None:
                self.cur['last'] = max(self.cur['last'], ts)
        else:
            a = r.get('attachment') if isinstance(r.get('attachment'), dict) else {}
            if a.get('type') == 'queued_command':
                p = a.get('prompt')
                ptxt = p if isinstance(p, str) else _text_of(p)
                if '<task-notification>' in (ptxt or '')[:300]:
                    self._mark_done(ptxt, ts)

    def _feed_user(self, r, ts):
        msg = r.get('message') if isinstance(r.get('message'), dict) else {}
        cont = msg.get('content')
        trs = [b for b in cont if isinstance(b, dict) and b.get('type') == 'tool_result'] \
            if isinstance(cont, list) else []
        if trs:
            self._feed_tool_results(r, ts, trs)
            return
        is_trig = (r.get('turnOrigin') or (isinstance(r.get('origin'), dict)
                                           and r['origin'].get('kind') == 'task-notification')) \
            and not r.get('isCompactSummary')
        if is_trig:
            u = r.get('uuid')
            if u is not None and u in self.seen_triggers:
                return
            self.seen_triggers.add(u)
            self._close_turn_fallback()
            kind = trigger_kind(r)
            text = _text_of(cont)
            if kind == 'task-notification' and '<task-notification>' in text[:300]:
                self._mark_done(text, ts)
            if kind in EP_STARTERS or not self.episodes:
                self.episodes.append({'t0': ts, 'starter': kind if kind in EP_STARTERS else 'none',
                                      'turns': [], 'bgs': []})
            self.cur = {'t0': ts, 't1': None, 'trig': kind, 'last': ts, 'ep': len(self.episodes) - 1}
            self.turns.append(self.cur)
            self.episodes[-1]['turns'].append(len(self.turns) - 1)
            return
        if self.cur is not None and _text_of(cont).lstrip().startswith(_INTERRUPT):
            # An interrupt ends the turn, and no turn_duration record follows one.
            self.cur['last'] = max(self.cur['last'], ts)
            if self.cur['t1'] is None:
                self.cur['t1'] = ts

    def _feed_tool_results(self, r, ts, blocks):
        tur = r.get('toolUseResult')
        trs = [b.get('tool_use_id') for b in blocks]
        if isinstance(tur, dict) and len(trs) == 1:
            tuid = trs[0]
            c = self.calls.get(tuid)
            for k in ('backgroundTaskId', 'taskId', 'agentId'):
                v = tur.get(k)
                if isinstance(v, str) and v:
                    self.task_to_tuid[v] = tuid
            auto_bg = isinstance(tur.get('backgroundTaskId'), str) or tur.get('isAsync') is True
            if auto_bg and tuid not in self.bg_by_tuid:
                if c is not None:
                    self._launch(tuid, c[0], 'agent' if c[1] == 'agent' else 'bash')
                elif self.episodes:
                    # the launching call was not decoded (a sparse read): it went to the background here
                    self._launch(tuid, ts, 'agent' if tur.get('isAsync') is True else 'bash')
            if c is not None and c[1] == 'monitor' and tuid in self.bg_by_tuid:
                tm = tur.get('timeoutMs')
                if isinstance(tm, (int, float)) and not tur.get('persistent'):
                    self.bg_by_tuid[tuid][3] = c[0] + tm
        for b in blocks:
            if b.get('is_error') is True:          # the launching call failed: the job never ran
                self._unlaunch(b.get('tool_use_id'))
        if self.cur is not None:
            self.cur['last'] = max(self.cur['last'], ts)

    def _feed_assistant(self, r, ts):
        if self.cur is None:
            return
        msg = r.get('message') if isinstance(r.get('message'), dict) else {}
        if msg.get('model') == '<synthetic>':
            return
        self.cur['last'] = max(self.cur['last'], ts)
        for b in msg.get('content') or []:
            if not isinstance(b, dict) or b.get('type') != 'tool_use':
                continue
            name = b.get('name') or '?'
            inp = b.get('input') if isinstance(b.get('input'), dict) else {}
            kind = _bg_kind(name)
            tid = b.get('id')
            self.calls[tid] = [ts, kind]
            if inp.get('run_in_background') is True or name in ('Workflow', 'Monitor'):
                self._launch(tid, ts, kind)
            elif name in ('TaskStop', 'KillShell'):
                self._stop(inp.get('task_id') or inp.get('shell_id'), ts)

    def finish(self):
        self._close_turn_fallback()


# ─── Tail reader ───
# Lines worth decoding outside a full parse: triggers, turn ends, interrupts, background launches,
# completions, stops and failed calls. Everything the live estimate reads comes from these. Inside a
# JSON string a quote is escaped, so a key pattern matches a real key, never text that quotes one.
SPARSE_KEYS = (b'"turnOrigin"', b'"subtype":"turn_duration"', b'<task-notification>', b'"backgroundTaskId"',
               b'"isAsync":true', b'"name":"Workflow"', b'"name":"Monitor"', b'"run_in_background":true',
               b'"timeoutMs"', b'"taskId"', b'"agentId"', b'"name":"TaskStop"', b'"name":"KillShell"',
               b'"is_error":true', b'[Request interrupted by user')
_SKIP_PREFIX = tuple(('{"type":"%s"' % t).encode() for t in (
    'last-prompt', 'mode', 'permission-mode', 'atis-latch', 'ai-title', 'pr-link',
    'file-history-snapshot', 'file-history-delta', 'queue-operation', 'cost-state'))
_TO_KEY = b'"turnOrigin":"'

# A large tool_result line is mostly stdout. Claude Code writes its top-level keys in a fixed order
# (..., message, uuid, timestamp, toolUseResult, ...), so the few fields the Timeline reads can be cut
# out without decoding the payload. Anything unexpected falls back to json.loads.
_LR_TS = re.compile(rb'"uuid":"[^"]+","timestamp":"([^"]+)","toolUseResult":')
_LR_ID = re.compile(rb'"tool_use_id":"([^"]+)"')
_LR_FIELDS = {k: re.compile(rb'"' + k.encode() + rb'":"([^"]{1,80})"') for k in ('backgroundTaskId', 'taskId', 'agentId')}
_LR_NUM = re.compile(rb'"timeoutMs":(\d+)')


def _light_tool_result(line):
    if not line.startswith(b'{"parentUuid"') or b'"type":"user"' not in line[:400]:
        return None
    m = _LR_TS.search(line)
    i = _LR_ID.search(line)
    if not m or not i or i.start() > m.start():
        return None
    part = line[m.end():]
    tur = None
    if part.startswith(b'{'):
        tur = {}
        for k, rx in _LR_FIELDS.items():
            mm = rx.search(part)
            if mm:
                tur[k] = mm.group(1).decode('utf-8', 'replace')
        if b'"isAsync":true' in part:
            tur['isAsync'] = True
        if b'"persistent":true' in part:
            tur['persistent'] = True
        mm = _LR_NUM.search(part)
        if mm:
            tur['timeoutMs'] = int(mm.group(1))
    block = {'type': 'tool_result', 'tool_use_id': i.group(1).decode('utf-8', 'replace')}
    if b'"is_error":true' in line[:m.start()]:
        block['is_error'] = True
    return {'type': 'user', 'isSidechain': b'"isSidechain":true' in line[:200],
            'timestamp': m.group(1).decode('utf-8', 'replace'), 'toolUseResult': tur,
            'message': {'content': [block]}}


def decode_line(line):
    """One transcript line -> record, or None (blank, skipped type, or not JSON)."""
    if not line or line.startswith(_SKIP_PREFIX):
        return None
    r = _light_tool_result(line) if len(line) > LIGHT_MIN else None
    if r is None:
        try:
            r = json.loads(line)
        except ValueError:
            return None
    return r if isinstance(r, dict) else None


def _is_ep_start_line(line):
    return (b'"isCompactSummary":true' not in line and b'"isSidechain":true' not in line
            and b'"type":"user"' in line)


def _starts_in(buf, first=0):
    """Offsets in buf of the task-starting lines (human, queued, sdk or peer prompts) at or after
    first, in file order: one entry per turnOrigin key that names a starter. A line with no newline
    yet (the file's last, still being written) counts as it is, as a full read counts it."""
    starts = []
    k = buf.find(_TO_KEY, first)
    while k >= 0:
        v = buf[k + len(_TO_KEY):k + len(_TO_KEY) + 6]
        if v.startswith((b'human"', b'sdk"', b'peer"')):
            ls = buf.rfind(b'\n', 0, k) + 1
            le = buf.find(b'\n', k)
            if _is_ep_start_line(buf[ls:le if le >= 0 else len(buf)]):
                starts.append(ls)
        k = buf.find(_TO_KEY, k + 1)
    return starts


def _line_start(f, x, size):
    """The first line start at or after offset x: x itself at 0 or after a newline, else just past
    the next newline; size when none follows. A cap lands on a line boundary this way, wherever
    the reads that found it began, so the window never depends on the chunk size."""
    if x <= 0:
        return 0
    pos = x - 1
    while pos < size:
        f.seek(pos)
        blk = f.read(min(CHUNK, size - pos))
        if not blk:
            break
        k = blk.find(b'\n')
        if k >= 0:
            return pos + k + 1
        pos += len(blk)
    return size


def _window_start(f, size, t, starts, n_starts):
    """Where the window begins: the n-th latest task start, but no earlier than EARLIER_CAP before
    the latest one, nor than t (the first line inside the last cap_bytes). starts must hold every
    start from that point to the end."""
    cands = [t]
    if starts:
        cands.append(_line_start(f, starts[-1] - EARLIER_CAP, size))
    if len(starts) >= n_starts:
        cands.append(starts[-n_starts])
    return max(cands)


def _read_back(path, n_starts, cap_bytes, chunk):
    """Read backwards one chunk at a time until n_starts task starts, EARLIER_CAP before the latest
    one, or cap_bytes from the end. Returns (buf, its file offset, the task starts in it, found:
    a task start was seen within the cap)."""
    with open(path, 'rb') as f:
        size = os.fstat(f.fileno()).st_size
        t = _line_start(f, size - cap_bytes, size)
        pos = size
        pieces = []      # complete-line byte runs, newest first
        carry = b''      # leading partial line of the data read so far
        starts = []      # file offsets of the task starts scanned so far, ascending
        scanned = size   # every line from here to the end has been scanned
        while scanned > t and len(starts) < n_starts and not (starts and scanned <= starts[-1] - EARLIER_CAP):
            step = min(chunk, pos - t)
            pos -= step
            f.seek(pos)
            seg = f.read(step) + carry
            if pos > t:
                nl = seg.find(b'\n')
                if nl < 0:          # one line longer than the chunk: keep reading
                    carry = seg
                    continue
                first = nl + 1
            else:
                first = 0
            starts = [pos + s for s in _starts_in(seg, first)] + starts
            pieces.append(seg[first:])
            carry = seg[:first]
            scanned = pos + first
        ws = _window_start(f, size, t, starts, n_starts)
    buf = b''.join(reversed(pieces))[ws - scanned:]
    return buf, ws, [s for s in starts if s >= ws], bool(starts)


def read_tail_records(path, n_starts=TAIL_EPISODES, cap_bytes=TAIL_CAP, chunk=CHUNK, cache=None):
    """Read backwards one chunk at a time until n_starts task-starting prompts (human, queued, sdk or
    peer) or a cap, then decode only the SPARSE_KEYS lines of what was read.
    Returns (records in file order, found: at least the latest task start was seen).
    With cache (a private directory, tail_cache_dir()), the read starts from where the last call
    left off: see the tail cache below. Its answer is the uncached read's."""
    if cache:
        got = _cached_tail(path, n_starts, cap_bytes, cache)
        if got is not None:
            CACHE_STATS['hit'] += 1
            return got
        CACHE_STATS['miss'] += 1
    buf, ws, starts, found = _read_back(path, n_starts, cap_bytes, chunk)
    spans = sparse_spans(buf, ws)
    recs = _decode_spans(spans, lambda ls, le: buf[ls - ws:le - ws])
    if cache:
        nl = buf.rfind(b'\n')
        if nl >= 0:
            _save_cache(cache, path, ws + nl + 1, ws, starts, spans, n_starts, cap_bytes,
                        lambda pos, n: buf[pos - ws:pos - ws + n])
        prune_tail_cache(cache)
    return recs, found


def sparse_spans(buf, base=0, older=None):
    """{line start: line end}, as file offsets (buf starts at base), of the lines carrying a
    SPARSE_KEYS key, plus the launching tool_use line of each auto-backgrounded call. older, when
    given, finds that line before buf: (start, end) of the last line holding the needle, or None."""
    found = {}
    for key in SPARSE_KEYS:                    # bytes.find per key; decode only the matching lines
        k = buf.find(key)
        while k >= 0:
            ls = buf.rfind(b'\n', 0, k) + 1
            le = buf.find(b'\n', k)
            le = le if le >= 0 else len(buf)
            found.setdefault(base + ls, base + le)
            k = buf.find(key, le)
    # An auto-backgrounded call (its result carries backgroundTaskId or isAsync) was launched at its
    # tool_use line, which matches no key: find that line by its id, so the launch time is a full parse's.
    for ls, le in list(found.items()):
        line = buf[ls - base:le - base]
        if b'"backgroundTaskId"' in line or b'"isAsync":true' in line:
            m = _LR_ID.search(line)
            needle = b'"id":"' + m.group(1) + b'"' if m else None
            k = buf.rfind(needle, 0, ls - base) if m else -1
            if k >= 0:
                cs = buf.rfind(b'\n', 0, k) + 1
                ce = buf.find(b'\n', k)
                found.setdefault(base + cs, base + (ce if ce >= 0 else len(buf)))
            elif m and older is not None:     # launched before buf: in the part a cached read skipped
                got = older(needle)
                if got is not None:
                    found.setdefault(got[0], got[1])
    return found


def _decode_spans(spans, line_at):
    recs = []
    for ls in sorted(spans):
        r = decode_line(line_at(ls, spans[ls]))
        if r is not None:
            recs.append(r)
    return recs


def sparse_records(buf):
    """Decode only the lines carrying a SPARSE_KEYS key, in file order."""
    return _decode_spans(sparse_spans(buf), lambda ls, le: buf[ls:le])


# ─── Tail cache: where the last call left off, per transcript ───
# The status line runs every 10 s, and between two calls a transcript grows by a few lines. Without
# a cache each call reads back to the third-latest task start (or a cap) and scans all of it for
# SPARSE_KEYS, which on a long task is tens of MB: the key scan, not the decode, is most of the time.
# The cache keeps, per transcript, the offset the last call read to (a line boundary), where its
# window began, the task starts and the spans of the sparse lines from there to that offset. The
# next call reads only what was appended, scans that for starts and keys, and reads the cached lines
# back by offset. It gives exactly what the uncached read gives: every bound of the window (the n-th
# latest start, EARLIER_CAP before the latest, the first line inside the last cap_bytes) only moves
# forward as the file grows, so the new window begins inside the cached one, and spans before it are
# dropped. A file that is not the one cached (other bytes just before where the last read ended) is
# read uncached. Spans are offsets, re-read from the file on every call; only the line boundaries and
# the starts are trusted from the cache.
CACHE_VERSION = 1
CACHE_KEEP_S = 2 * 86400       # cache files not written for this long are removed on a miss
_PROBE = 64                    # bytes before the cached end, compared with the file's
CACHE_STATS = {'hit': 0, 'miss': 0}   # the self-test reads these: equal answers alone cannot tell an unused cache


def tail_cache_dir():
    """A private per-user directory for the tail cache, or None (no cache). The root follows
    configs/hooks/lib/runtime-dir.sh: $CLADE_RUNTIME_DIR, else $XDG_RUNTIME_DIR/clade, else
    ${TMPDIR:-/tmp}/clade-<euid>; it must be a real directory (not a symlink) owned by this user,
    mode 0700, or there is no cache. A fixed /tmp path would be squattable on a shared host."""
    if not hasattr(os, 'geteuid'):
        return None                        # Windows: no cache
    uid = os.geteuid()
    root = os.environ.get('CLADE_RUNTIME_DIR', '')
    if not root:
        xdg = os.environ.get('XDG_RUNTIME_DIR', '')
        if xdg and os.path.isdir(xdg) and os.access(xdg, os.W_OK):
            root = os.path.join(xdg, 'clade')
        else:
            root = os.path.join(os.environ.get('TMPDIR') or '/tmp', 'clade-%d' % uid)
    try:
        for d in (root, os.path.join(root, 'task-eta-tail')):
            os.makedirs(d, mode=0o700, exist_ok=True)
            st = os.lstat(d)
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != uid:
                return None
            if stat.S_IMODE(st.st_mode) != 0o700:
                os.chmod(d, 0o700)
        return d
    except OSError:
        return None


def _cache_file(cache, path):
    return os.path.join(cache, hashlib.sha1(os.path.abspath(path).encode('utf-8', 'surrogateescape'))
                        .hexdigest()[:24] + '.json')


def _read_at(f, pos, n):
    f.seek(pos)
    return f.read(n)


def _valid_cache(c, path, n_starts, cap_bytes):
    """The cache's fields, or None when it is not a cache of this transcript with these settings."""
    try:
        end, ws, starts, spans = c['end'], c['ws'], c['starts'], c['spans']
        ok = (c['v'] == CACHE_VERSION and c['path'] == os.path.abspath(path) and c['n'] == n_starts
              and c['cap'] == cap_bytes and isinstance(end, int) and isinstance(ws, int) and 0 <= ws < end
              and len(starts) <= n_starts and starts == sorted(starts)
              and all(isinstance(s, int) and ws <= s < end for s in starts)
              and all(isinstance(a, int) and isinstance(b, int) and ws <= a < b < end for a, b in spans))
        return (end, ws, starts, spans, bytes.fromhex(c['tail'])) if ok else None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _cached_tail(path, n_starts, cap_bytes, cache):
    try:
        with open(_cache_file(cache, path)) as fc:
            got = _valid_cache(json.load(fc), path, n_starts, cap_bytes)
    except (OSError, ValueError):
        return None
    if got is None:
        return None
    end, ws0, starts, spans, tail = got
    with open(path, 'rb') as f:
        if _read_at(f, end - len(tail), len(tail)) != tail:
            return None                    # not the file that was cached: rewritten, or replaced
        new = _read_at(f, end, max(0, os.fstat(f.fileno()).st_size - end))
        size = end + len(new)
        t = _line_start(f, size - cap_bytes, size)
        starts = [s for s in starts + [end + s for s in _starts_in(new)] if s >= t]
        ws = _window_start(f, size, t, starts, n_starts)     # never before ws0: its bounds only move on
        old = {a: b for a, b in spans if a >= ws}
        before = []

        def older(needle):
            if not before:
                before.append(_read_at(f, ws, max(0, end - ws)))
            ob = before[0]
            k = ob.rfind(needle)
            if k < 0:
                return None
            ce = ob.find(b'\n', k)
            return ws + ob.rfind(b'\n', 0, k) + 1, ws + (ce if ce >= 0 else len(ob))
        fresh = sparse_spans(new[max(0, ws - end):], max(ws, end), older)
        merged = dict(old)
        merged.update(fresh)
        recs = _decode_spans(merged, lambda a, b: new[a - end:b - end] if a >= end else _read_at(f, a, b - a))
        nl = new.rfind(b'\n')
        if nl >= 0:                        # new whole lines: the next call starts after them
            _save_cache(cache, path, end + nl + 1, ws, [s for s in starts if s >= ws], merged, n_starts,
                        cap_bytes, lambda pos, n: _read_at(f, pos, n))
    return recs, bool(starts)


def _save_cache(cache, path, end, ws, starts, spans, n_starts, cap_bytes, at):
    """Record where this read ended (end: just past its last newline), where its window began, and the
    task starts and sparse spans between; at(pos, n) reads the transcript. A start on the last line,
    still being written, may not be one once it is whole, so then nothing is saved and the old cache
    stands. Nor is anything saved when the window begins at or past end: the cap moved inside an
    unfinished last line longer than itself, so no whole line of the window has been read yet."""
    if ws >= end or any(s >= end for s in starts):
        return
    tail = at(max(ws, end - _PROBE), end - max(ws, end - _PROBE))
    c = {'v': CACHE_VERSION, 'path': os.path.abspath(path), 'n': n_starts, 'cap': cap_bytes, 'end': end,
         'ws': ws, 'starts': starts, 'spans': sorted([a, b] for a, b in spans.items() if a >= ws and b < end),
         'tail': tail.hex()}
    dst = _cache_file(cache, path)
    tmp = '%s.tmp.%d' % (dst, os.getpid())
    try:
        with open(tmp, 'w') as fo:
            json.dump(c, fo, separators=(',', ':'))
        os.replace(tmp, dst)
    except OSError:
        pass
    finally:
        if os.path.exists(tmp):
            _unlink_quiet(tmp)


def _unlink_quiet(p):
    try:
        os.unlink(p)
    except OSError:
        pass


def prune_tail_cache(cache, now=None):
    """Remove cache files not written for CACHE_KEEP_S (a transcript no longer shown anywhere)."""
    now = time.time() if now is None else now
    try:
        names = os.listdir(cache)
    except OSError:
        return
    for n in names:
        p = os.path.join(cache, n)
        try:
            if now - os.path.getmtime(p) > CACHE_KEEP_S:
                os.unlink(p)
        except OSError:
            pass


def iter_all_records(path):
    """Every decodable record of a transcript, one at a time (the full parse the tail reader
    must agree with). A generator, so a fit holds one record of a large transcript, not all."""
    with open(path, 'rb') as f:
        for line in f:
            r = decode_line(line.rstrip(b'\n'))
            if r is not None:
                yield r


def read_all_records(path):
    return list(iter_all_records(path))


# ─── Self-test entry: task-eta.py's ───
if __name__ == '__main__':
    import runpy
    if sys.argv[1:] != ['--self-test']:
        print('usage: task_eta_tail.py --self-test   (the modes are task-eta.py\'s)')
        sys.exit(2)
    runpy.run_path(os.path.join(HERE, 'task-eta.py'), run_name='__main__')
