#!/usr/bin/env python3
"""task_eta_fit.py — the survival model behind ``task-eta.py --json``: lookup and fit.

Split out of task-eta.py (which imports it from beside itself) when that file
reached 1,470 of its 1,500 lines. The refit trigger (its O_EXCL lock, the
detached child and the fit log) stays in task-eta.py; this file holds what a
refit computes and what a lookup reads:

- the lookup: at elapsed t, the p25-p75 of the time that was left for past
  items that ran at least t, log-interpolated between grid points, and
  ``BEYOND`` past 4 h or where fewer than ``MIN_N`` past items survived;
- the fit: every main-thread transcript of the last 30 days, through the same
  ``Timeline`` the live estimate reads, into grids for tasks, pooled background jobs
  and Workflows with enough history at the elapsed checkpoint.

Its guards are checked by task-eta.py's --self-test, which this file runs
when executed with --self-test.

Stdlib only, python3 >= 3.8.
"""
# ─── Imports ───
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from task_eta_tail import Timeline, iter_all_records  # noqa: E402

# ─── Constants ───
MODEL_VERSION = 1
# Elapsed grid in seconds; the evaluation checkpoints (1/5/15/30/60 min) are grid points.
GRID_S = [0, 15, 30, 60, 120, 180, 300, 450, 600, 900, 1200, 1800, 2700, 3600,
          5400, 7200, 10800, 14400, 21600, 28800, 43200, 86400]
MIN_N = 20                    # a grid cell needs this many surviving past items, else "beyond history"
HORIZON_S = 4 * 3600          # from here on the line says "beyond history" (see task-eta.py's docstring)
FIT_WINDOW_DAYS = 30          # Claude Code deletes transcripts after 30 days
CENSOR_S = 2 * 3600           # a transcript written this recently may still be running its last episode
FIT_STARTERS = ('human', 'queued')                        # tasks the model is fitted on


# ─── Model: lookup ───
BEYOND = 'beyond'


def grid_index(e_s):
    i = 0
    for j, g in enumerate(GRID_S):
        if g <= e_s:
            i = j
    return i


def survival_quantiles(block, elapsed_s):
    """[p25, p50, p75] of the time left among past items that ran at least elapsed_s, and that n;
    log-interpolated between grid points. None where too few past items survived."""
    gi = grid_index(elapsed_s)
    cell = block['global'][gi]
    if not cell:
        return None
    q = [float(v) for v in cell[:3]]
    nxt = block['global'][gi + 1] if gi + 1 < len(GRID_S) else None
    if nxt and elapsed_s > GRID_S[gi]:
        g0, g1 = GRID_S[gi], GRID_S[gi + 1]
        w = (math.log1p(elapsed_s) - math.log1p(g0)) / (math.log1p(g1) - math.log1p(g0))
        w = min(1.0, max(0.0, w))
        q = [math.exp((1 - w) * math.log(max(a, 1.0)) + w * math.log(max(b, 1.0))) for a, b in zip(q, nxt[:3])]
    return q, int(cell[3])


def lookup(model, kind, elapsed_s):
    """{'p25','p50','p75','n'}, BEYOND past the history's support, or None without a model."""
    block = (model or {}).get(kind)
    if not block or not block.get('global') or not block['global'][0]:
        return None                      # no model, or too little history to say anything
    if elapsed_s >= HORIZON_S:
        return BEYOND
    got = survival_quantiles(block, elapsed_s)
    if got is None:
        return BEYOND
    q, n = got
    return {'p25': q[0], 'p50': q[1], 'p75': q[2], 'n': n}


def background_range(model, kind, elapsed_s):
    """Use Workflow survivors when supported. Other jobs and older fits use the pool."""
    if kind == 'workflow':
        estimate = lookup(model, 'workflow', elapsed_s)
        if isinstance(estimate, dict):
            return estimate
    return lookup(model, 'bg', elapsed_s)


def load_model(path):
    """The model, or None when it is missing, unreadable or of another version or grid."""
    try:
        with open(path) as f:
            m = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(m, dict) or m.get('version') != MODEL_VERSION or m.get('grid_s') != GRID_S:
        return None
    return m


# ─── Model: fit ───
def _quantiles(xs):
    xs = sorted(xs)
    n = len(xs)
    q = lambda p: xs[min(n - 1, int(p * (n - 1) + 0.5))]  # noqa: E731
    return [round(q(0.25), 1), round(q(0.5), 1), round(q(0.75), 1), n]


def survival_grid(durations):
    """Per grid point: quantiles of the time left among items that ran longer, or None below MIN_N."""
    out = []
    for g in GRID_S:
        rem = [d - g for d in durations if d > g]
        out.append(_quantiles(rem) if len(rem) >= MIN_N else None)
    return out


def file_items(path, censor):
    """Durations (seconds) a transcript contributes: human-started tasks and background jobs.
    censor drops the last task, which may still be running."""
    tl = Timeline()
    for r in iter_all_records(path):
        tl.feed(r)
    tl.finish()
    eps = tl.episodes[:-1] if censor else tl.episodes
    tasks, bgs = [], []
    for ep in eps:
        ends = [tl.turns[i]['t1'] for i in ep['turns'] if tl.turns[i]['t1'] is not None]
        if ep['starter'] in FIT_STARTERS and ends and max(ends) > ep['t0']:
            tasks.append((ep['t0'], (max(ends) - ep['t0']) / 1000.0))
        for launch, done, kind, expire in ep['bgs']:
            end = done if done is not None else expire      # done includes a stop; a Monitor may expire
            if end is not None and end > launch:
                bgs.append((launch, kind, (end - launch) / 1000.0))
    return tasks, bgs


def fit_model(roots=None, now=None):
    """Fit the survival grids from main-thread transcripts modified in the last FIT_WINDOW_DAYS."""
    sys.path.insert(0, HERE)
    import transcripts  # noqa: E402  (beside this file; the status-line path never imports it)
    from pathlib import Path
    now = time.time() if now is None else now
    roots = transcripts.default_roots() if roots is None else [Path(r) for r in roots]
    files = transcripts.find_transcripts(roots, FIT_WINDOW_DAYS)
    seen = set()
    tasks, bgs, workflows = [], [], []
    n_files = n_errors = 0
    for p in files:
        try:
            censor = now - os.path.getmtime(p) < CENSOR_S
            t, b = file_items(str(p), censor)
        except OSError:
            n_errors += 1
            continue
        n_files += 1
        slug = p.parent.name
        for t0, d in t:
            if ('task', slug, t0) not in seen:          # a forked session repeats its triggers
                seen.add(('task', slug, t0))
                tasks.append(d)
        for launch, kind, d in b:
            if ('bg', slug, launch, kind) not in seen:
                seen.add(('bg', slug, launch, kind))
                bgs.append(d)
                if kind == 'workflow':
                    workflows.append(d)
    return {
        'version': MODEL_VERSION, 'grid_s': GRID_S, 'min_n': MIN_N, 'horizon_s': HORIZON_S,
        'fitted_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now)),
        'window_days': FIT_WINDOW_DAYS, 'n_files': n_files, 'n_unreadable': n_errors,
        'episode': {'p0_median_s': sorted(tasks)[len(tasks) // 2] if tasks else None,
                    'n_items': len(tasks), 'global': survival_grid(tasks)},
        'bg': {'n_items': len(bgs), 'global': survival_grid(bgs)},
        'workflow': {'n_items': len(workflows), 'global': survival_grid(workflows)},
    }


def write_model(model, path):
    """Write atomically: a reader sees the old model or the new one, never half of one."""
    tmp = '%s.tmp.%d' % (path, os.getpid())
    try:
        with open(tmp, 'w') as f:
            json.dump(model, f, separators=(',', ':'))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ─── Self-test entry: task-eta.py's ───
if __name__ == '__main__':
    import runpy
    if sys.argv[1:] != ['--self-test']:
        print('usage: task_eta_fit.py --self-test   (the modes are task-eta.py\'s)')
        sys.exit(2)
    runpy.run_path(os.path.join(HERE, 'task-eta.py'), run_name='__main__')
