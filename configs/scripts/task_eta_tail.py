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
import json
import os
import re
import sys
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


def read_tail_records(path, n_starts=TAIL_EPISODES, cap_bytes=TAIL_CAP, chunk=CHUNK):
    """Read backwards one chunk at a time until n_starts task-starting prompts (human, queued, sdk or
    peer) or the cap, then decode only the SPARSE_KEYS lines of what was read.
    Returns (records in file order, found: at least the latest task start was seen)."""
    size = os.path.getsize(path)
    pos = size
    pieces = []          # complete-line byte runs, newest first
    carry = b''          # leading partial line of the data read so far
    n_found = 0
    latest_abs = None    # file offset of the latest task start
    with open(path, 'rb') as f:
        while pos > 0 and size - pos < cap_bytes and (latest_abs is None or latest_abs - pos < EARLIER_CAP):
            step = min(chunk, pos)
            pos -= step
            f.seek(pos)
            seg = f.read(step) + carry
            if pos > 0:
                nl = seg.find(b'\n')
                if nl < 0:          # one line longer than the chunk: keep reading
                    carry = seg
                    continue
                first = nl + 1
            else:
                first = 0
            starts = []
            k = seg.find(_TO_KEY, first)
            while k >= 0:
                v = seg[k + len(_TO_KEY):k + len(_TO_KEY) + 6]
                if v.startswith((b'human"', b'sdk"', b'peer"')):
                    ls = seg.rfind(b'\n', 0, k) + 1
                    le = seg.find(b'\n', k)
                    if _is_ep_start_line(seg[ls:le if le >= 0 else len(seg)]):
                        starts.append(ls)
                k = seg.find(_TO_KEY, k + 1)
            if starts and latest_abs is None:
                latest_abs = pos + starts[-1]
            need = n_starts - n_found
            if len(starts) >= need:
                pieces.append(seg[starts[-need]:])
                break
            n_found += len(starts)
            pieces.append(seg[first:])
            carry = seg[:first]
    return sparse_records(b''.join(reversed(pieces))), latest_abs is not None


def sparse_records(buf):
    """Decode only the lines carrying a SPARSE_KEYS key, in file order."""
    found = {}
    for key in SPARSE_KEYS:                    # bytes.find per key; decode only the matching lines
        k = buf.find(key)
        while k >= 0:
            ls = buf.rfind(b'\n', 0, k) + 1
            le = buf.find(b'\n', k)
            le = le if le >= 0 else len(buf)
            found.setdefault(ls, buf[ls:le])
            k = buf.find(key, le)
    # An auto-backgrounded call (its result carries backgroundTaskId or isAsync) was launched at its
    # tool_use line, which matches no key: find that line by its id, so the launch time is a full parse's.
    for ls, line in list(found.items()):
        if b'"backgroundTaskId"' in line or b'"isAsync":true' in line:
            m = _LR_ID.search(line)
            k = buf.rfind(b'"id":"' + m.group(1) + b'"', 0, ls) if m else -1
            if k >= 0:
                cs = buf.rfind(b'\n', 0, k) + 1
                ce = buf.find(b'\n', k)
                found.setdefault(cs, buf[cs:ce if ce >= 0 else len(buf)])
    recs = []
    for ls in sorted(found):
        r = decode_line(found[ls])
        if r is not None:
            recs.append(r)
    return recs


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
