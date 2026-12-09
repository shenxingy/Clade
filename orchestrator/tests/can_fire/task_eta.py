"""task-eta.py's mutations, loaded into test_self_tests_can_fire.py's MUTATIONS.

Each one removes one guard the status-line task timer claims, and its
--self-test must turn red. The self-test builds every transcript it reads
(a seeded heavy-tailed history for the fit, then one transcript per case);
nothing derived from a real transcript is involved. The four guards the
feature exists for are the survival lookup, the human-prompt task boundary,
background work in flight, and no estimate past the 4 h horizon.

The code lives in three files: task-eta.py (the live estimate, the line, the
refit trigger and the self-test), task_eta_tail.py (records into tasks and
jobs, and the tail reader) and task_eta_fit.py (the model's lookup and fit).
A mutation is keyed by the file its anchor is in; the harness runs that file
with --self-test, and the two modules hand --self-test to task-eta.py, which
imports the mutated module from beside itself. NO_OP_CONTROLS holds one
mutation per file that must stay green.

Not mutated, and why: the one-second deadline (timing, not behaviour), the
atomic tmp+rename write (a reader cannot observe the difference in-process),
and the light tool-result parser (a speed path; json.loads gives the same
records when it is skipped).
"""

from __future__ import annotations

S = "configs/scripts/task-eta.py"
TAIL = "configs/scripts/task_eta_tail.py"
FIT = "configs/scripts/task_eta_fit.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {
  S: [
    ("background work in flight — an idle task never shows its Workflow",
     "    inflight = live_background(tl, T)",
     "    inflight = []"),
    ("idle prints nothing — an idle pane shows its elapsed time",
     "    if state not in ('active', 'idle') or (state == 'idle' and not bg):",
     "    if state not in ('active', 'idle'):"),
    ("a running turn hides the job beside it",
     "    if state == 'active':                 # a running turn",
     "    if not bg:                            # a running turn"),
    ("a Monitor's declared timeout bounds what is left",
     "'left_max_s': None if expire is None else (expire - T) / 1000.0}",
     "'left_max_s': None}"),
    ("--forms reaches the status line — it gets the longest form only",
     "'\\n'.join(fmt_forms(est)) if '--forms' in argv else fmt_line(est)",
     "fmt_line(est)"),
    ("a Monitor is open-ended — the estimate carries a range for it",
     "'range': None if kind == 'monitor' else lookup(model, 'bg', age)",
     "'range': lookup(model, 'bg', age)"),
    ("a Workflow is named before older background Bash",
     "    launch, kind, expire = min(inflight, key=lambda x: (rank.get(x[1], len(rank)), x[0]))",
     "    launch, kind, expire = min(inflight, key=lambda x: x[0])"),
    ("in flight means launched during the last three tasks — every task's jobs are searched",
     "    for ep in tl.episodes[-TAIL_EPISODES:]:",
     "    for ep in tl.episodes:"),
    ("a launch a day old with no completion is not in flight",
     "and T - launch < BG_STALE_S * 1000:",
     ":"),
    ("O_EXCL — a second refit takes the lock",
     "os.O_CREAT | os.O_EXCL | os.O_WRONLY",
     "os.O_CREAT | os.O_WRONLY"),
    ("a stale lock is broken",
     "    return age is not None and age < LOCK_STALE_S",
     "    return age is not None"),
    ("a lock younger than the stale timeout holds",
     "    return age is not None and age < LOCK_STALE_S",
     "    return age is not None and age < 0"),
    ("breaking a stale lock checks its age again — a lock another caller just made is broken",
     "        if _held(_age(path, now)):\n            return None",
     "        if False:\n            return None"),
    ("breaking a stale lock is exclusive — two callers break it at once",
     "    if not _create_excl(brk, token):",
     "    if False:"),
    ("a break lock left by a killed breaker is cleared",
     "            _unlink(brk)                     # a breaker killed",
     "            pass                             # a breaker killed"),
    ("a lock is released only by its owner",
     "            if f.read().strip() != token:",
     "            if False:"),
    ("a day-old model is refitted",
     "    if model is None or age is None or age > MODEL_MAX_AGE_S:",
     "    if model is None:"),
    ("a failed spawn releases the lock",
     "            except Exception:  # noqa: BLE001 — no refit this time; do not leave the lock behind\n"
     "                release_lock(lock_path(cfg), token)",
     "            except Exception:  # noqa: BLE001 — no refit this time; do not leave the lock behind\n"
     "                pass"),
    ("a missing or read-only config dir — the lock error blanks --json",
     "        except OSError:                  # a missing or read-only config dir",
     "        except FileExistsError:          # a missing or read-only config dir"),
    ("the line loads no model — a line call refits, and a corrupt model blanks it",
     "model_for_json(config_dir(), time.time()) if '--json' in argv else None",
     "model_for_json(config_dir(), time.time())"),
    ("fail soft — an exception inside the estimate escapes",
     "    except BaseException:  # noqa: BLE001 — fail soft",
     "    except _Deadline:  # noqa: BLE001 — fail soft"),
    ("a duration that rounds to 60 minutes prints as hours, not '60m'",
     "    if round(s / 60) < 60:",
     "    if s < 3600:"),
    ("a duration that rounds to 10 hours prints '10h', not '10.0h'",
     "h < 9.95",
     "h < 10"),
    ("a duration that rounds to 24 hours prints as days",
     "    if round(s / 3600) < 24:",
     "    if s < 86400:"),
  ],
  TAIL: [
    ("the task boundary — every turn, notification turns included, starts a task",
     "            if kind in EP_STARTERS or not self.episodes:",
     "            if True:"),
    ("a Monitor's timeout ends it",
     "                    self.bg_by_tuid[tuid][3] = c[0] + tm",
     "                    pass"),
    ("a TaskStop ends the job it names",
     "                self._stop(inp.get('task_id') or inp.get('shell_id'), ts)",
     "                pass"),
    ("KillShell is a stop too",
     "            elif name in ('TaskStop', 'KillShell'):",
     "            elif name == 'TaskStop':"),
    ("KillShell names its job by shell_id",
     "inp.get('task_id') or inp.get('shell_id')",
     "inp.get('task_id')"),
    ("a stop ends only the job it names",
     "        if bg is not None and bg[1] is None:\n            bg[1] = ts\n",
     "        for bg in self.bg_by_tuid.values():\n            bg[1] = bg[1] or ts\n"),
    ("a launch whose call failed never ran",
     "                self._unlaunch(b.get('tool_use_id'))",
     "                pass"),
    ("an interrupt ends the turn",
     "            self.cur['last'] = max(self.cur['last'], ts)\n            if self.cur['t1'] is None:\n"
     "                self.cur['t1'] = ts\n",
     "            self.cur['last'] = max(self.cur['last'], ts)\n"),
    ("the tail goes back three prompts — a Workflow from the previous prompt disappears",
     "TAIL_EPISODES = 3 ",
     "TAIL_EPISODES = 1 "),
    ("a sparse key — turn ends are no longer read",
     "b'\"subtype\":\"turn_duration\"', ",
     ""),
    ("a sparse key — a queued completion notice is no longer read",
     "b'<task-notification>', ",
     ""),
    ("a sparse key — an interrupt is no longer read",
     ", b'[Request interrupted by user')",
     ")"),
    ("a sparse key — a TaskStop is no longer read",
     "b'\"name\":\"TaskStop\"', ",
     ""),
    ("a sparse key — a KillShell is no longer read",
     "b'\"name\":\"KillShell\"',",
     ""),
    ("a sparse key — a failed call is no longer read",
     "b'\"is_error\":true', b'[Request",
     "b'[Request"),
    ("the light parser keeps is_error — a refused launch with a long result stays in flight",
     "    if b'\"is_error\":true' in line[:m.start()]:\n        block['is_error'] = True\n",
     ""),
    ("the auto-backgrounded call lookup — its launch moves to its result",
     "        if b'\"backgroundTaskId\"' in line or b'\"isAsync\":true' in line:",
     "        if False:"),
    ("malformed lines are skipped",
     "        except ValueError:\n            return None\n    return r if isinstance(r, dict) else None",
     "        except ValueError:\n            raise\n    return r if isinstance(r, dict) else None"),
  ],
  FIT: [
    ("the survival lookup — every task gets the global median",
     "    got = survival_quantiles(block, elapsed_s)\n",
     "    got = ([block['p0_median_s']] * 3, block['n_items'])\n"),
    ("the 4 h horizon — a number prints where held-out items were never within 2x",
     "    if elapsed_s >= HORIZON_S:\n        return BEYOND\n",
     ""),
    ("past the history's support — the last cell with data is reused",
     "    if not cell:\n        return None\n    q = [float(v) for v in cell[:3]]",
     "    if not cell:\n        cell = next(c for c in reversed(block['global'][:gi]) if c)\n"
     "    q = [float(v) for v in cell[:3]]"),
    ("the 30-day window",
     "transcripts.find_transcripts(roots, FIT_WINDOW_DAYS)\n    seen = set()",
     "transcripts.find_transcripts(roots, None)\n    seen = set()"),
    ("the last task of a transcript written in the last 2 h is censored",
     "    eps = tl.episodes[:-1] if censor else tl.episodes",
     "    eps = tl.episodes"),
    ("a forked session's repeated tasks count once",
     "            if ('task', slug, t0) not in seen:",
     "            if True:"),
  ],
}

# Mutations that change nothing the self-test may notice: it must stay GREEN on them.
NO_OP_CONTROLS: dict[str, list[tuple[str, str, str]]] = {
  S: [
    ("a comment reworded",
     "# ─── Live estimate ───",
     "# ─── The live estimate ───"),
  ],
  TAIL: [
    ("a comment reworded",
     "# ─── Tail reader ───",
     "# ─── The tail reader ───"),
  ],
  FIT: [
    ("a comment reworded",
     "# Elapsed grid in seconds; the evaluation checkpoints",
     "# Elapsed grid, in seconds; the evaluation checkpoints"),
  ],
}
