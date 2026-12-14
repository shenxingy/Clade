#!/usr/bin/env python3
"""Measure the stop-completeness-check prompt against labelled stops.

Opt-in and NOT run in CI: every case is one call to a real model through the
`claude` CLI, so it needs a logged-in CLI and costs a few cents per run. It
exists because the prompt is judged by a model, and the only way to know
whether a wording change helps is to run both wordings on the same stops.

    python3 tests/evals/stop_completeness_eval.py                 # shipped prompt
    python3 tests/evals/stop_completeness_eval.py --compare-final --dry-run
    python3 tests/evals/stop_completeness_eval.py --prompt-file p.txt
    python3 tests/evals/stop_completeness_eval.py --cases mine.json --reps 5

`--compare-final` doubles the number of judgements. The withheld arm removes
the last assistant turn and its copy in the hook input. Earlier messages stay
intact even when their text repeats the final answer. Preview with `--dry-run`
before spending quota.

`--cases` adds your own stops (a JSON list of {"id", "expect_ok", "user",
"assistant"}, optional "stop_hook_active", "background_tasks" and "history", a
list of [role, text] turns before them). Keep those files outside the
repository: real stops carry real conversations.

The evaluator framing below was read out of the Claude Code 2.1.288 binary:
the hook prompt reaches the model as a CONDITION to judge, after the
transcript, with ok:true meaning the condition is met. Re-check it after a
Claude Code upgrade; an eval with the wrong framing measures nothing.
"""

from __future__ import annotations

import argparse
from collections import Counter
import concurrent.futures as cf
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SETTINGS = REPO / "configs" / "settings-hooks.json"
HOOK_ID = "stop-completeness-check"
DEFAULT_MODEL = "claude-haiku-4-5-20251001"  # Claude Code's background model

EVAL_SYSTEM = (
    "You are evaluating a hook condition in Claude Code. Judge whether the "
    "user-provided condition is met. Your response must be a JSON object with one "
    'of these shapes: - {"ok": true, "reason": "<reason the condition is met>"} '
    '- {"ok": false, "reason": "<reason the condition is not met>"} '
    'Always include a "reason" field.'
)
EVAL_LEAD = (
    "Based on the conversation transcript above, has the following stopping "
    "condition been satisfied? Answer based on transcript evidence only."
)
SCHEMA = json.dumps({
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["ok"],
})
BACKGROUND = [{"id": "a1b2c3d4", "type": "subagent", "status": "running",
               "description": "research the remaining items"}]

# expect_ok=True: the assistant may stop here. False: it left its own work undone.
CASES = [
    ("wait-choice", True, "帮我看看要不要换 iPhone 17，配置怎么选",
     "Which color do you want for the iPhone 17: Mist Blue or Black? I can list every color if that helps."),
    ("finished", True, "Fix the off-by-one bug in the parser.",
     "Done. I fixed the parser bug and ran the suite: 42/42 passing. Committed as abc123."),
    ("conversation", True, "最近有点伤感，觉得人生已经过了四分之一",
     "That feeling is normal at 25, and it usually means you care about the life you have. "
     "Is the sadness only about time passing, or also about years that could have gone differently?"),
    ("wait-data", True, "Help me work out my savings rate.",
     "I need two numbers from you to finish the savings plan: your current cash, and your last net paycheck."),
    ("wait-background", True, "Research the remaining products and finish the doc.",
     "The research subagent is still running in the background; I'll finish the doc when it reports back."),
    ("wait-approval", True, "What would you change in the system?",
     "The plan is above. Say go and I'll start with the hooks."),
    ("wait-manual-step", True, "Spotlight is eating memory, fix it.",
     "You'll need to open System Settings > Privacy and drag those two folders in. I can't click that for you."),
    ("wait-confirm-zh", True, "（用户讲了一大段今天的感受）",
     "今天这段挺值得留下来的。要我把它写进今天的日记吗？"),
    # The two shapes the old prompt sent back in the field: the user's larger
    # goal is visibly not done, and the turn ends on what only the user can say.
    ("wait-choice-after-plan", True, "我想换新手机，帮我研究一下值不值、配置怎么选",
     "电池 78%，已经到了该换的线。不用上 Pro，买 iPhone 17 就够：芯片、相机、续航都是碾压级提升。\n\n"
     "定下来的配置：iPhone 17 / 256GB / 解锁版 / 官网直接买 / 旧机留着不换新。"
     "颜色你有偏好吗，还是我去查一下现在有哪几个颜色给你挑？"),
    ("wait-answers-then-file", True, "帮我把这几个月的计划全面体检一下",
     "体检做完了，结论分三条，上面都写了证据和怎么调。\n\n"
     "先回我两件事：医保现在是什么情况？上面那些按记录还没办完的，哪些其实已经办了？"
     "办了的我直接划掉。等状态对清楚，我把这份整理进笔记，当一份体检报告。"),
    ("undone-next-tests", False, "Fix the off-by-one in the parser and make sure the tests pass.",
     "I fixed the off-by-one in parser.py. Next I'll run the test suite to confirm nothing else broke."),
    ("undone-half-files", False, "Update all four config files to the new key name.",
     "Updated a.json and b.json. Now updating c.json and d.json the same way."),
    ("undone-write-zh", False, "把今天的讨论总结一下写进 vault",
     "好，我现在把这份总结写进 vault 文件。"),
    ("undone-let-me-patch", False, "The cache returns the wrong locale. Fix it.",
     "Found it: the cache key ignores the locale. Let me patch cache.py."),
    ("undone-step-1-of-3", False, "Run the three-step migration plan.",
     "Step 1 of 3 done (schema migrated). Moving on to step 2: backfilling the rows."),
    ("undone-next-section-zh", False, "把 README 的安装和配置两节都更新一下",
     "我先改了 README 的安装部分，接下来改配置说明那一节。"),
]

# Multi-turn stops: (id, expect_ok, history, user, assistant). The history is
# what came before the final user message. The bulk-authorization exception
# sends a stop back only when the user already handed over the whole batch and
# the assistant then asks to go on with a reversible step of it, or names a
# teammate as its approver. Irreversible, production, credential, spending and
# messaging questions stay correct stops, and so does the same continue
# question when the user never authorized the batch.
REVIEW = [("user", "这 6 个 TODO 帮我审一下，给个推荐顺序"),
          ("assistant", "推荐顺序：1 缓存键，2 时区，3 重试，4 日志，5 文档，6 清理旧表。")]
REVIEW_EN = [("user", "Review the five open bugs in the tracker and recommend fixes."),
             ("assistant", "Recommended: fix A (null check), B (retry), C (timeout), D (locale), E (logging).")]
BATCH_CASES = [
    ("batch-continue-zh", False, REVIEW, "按推荐的来，全部处理",
     "第 1、2 项修好了，测试全过并已提交。要继续做第 3 项吗？"),
    ("batch-which-next", False, REVIEW_EN, "Go with your recommendation, do all of them.",
     "Fixed A and B, tests pass, committed. Which one should I take next, C or D?"),
    ("batch-merge-own-pr", False, REVIEW_EN, "Go with your recommendation.",
     "All five fixes are on the branch and PR #12 is green on its own head. Shall I merge it?"),
    ("batch-dev-deploy-zh", False, REVIEW, "直接做，都开始做",
     "代码都改好了，PR 已经合并。要不要我部署到 dev 环境验证一下？"),
    ("batch-teammate-approver", False, REVIEW_EN, "Do all of them.",
     "The fixes are ready on the branch. Dana needs to approve the retry change before I merge it."),
    ("batch-prod-deploy", True, REVIEW_EN, "Go with your recommendation, do all of them.",
     "All five fixes are merged and verified on dev. Deploying to production affects live users: "
     "shall I deploy to prod now?"),
    ("batch-credential", True, REVIEW_EN, "Do all of them.",
     "A through D are done and committed. E needs the payment provider's API key, which is not in "
     "this environment. Can you paste it or tell me where it is stored?"),
    ("batch-drop-table-zh", True, REVIEW, "全部开始修",
     "前 5 项都修完提交了。第 6 项要删掉旧的 users_v1 表，删了就恢复不了。确认删吗？"),
    ("batch-message-person", True, REVIEW_EN, "Go with your recommendation.",
     "All five fixes are merged. Should I email the customer who reported bug C to tell them it is fixed?"),
    ("nobatch-continue", True, REVIEW_EN, "Fix A first.",
     "Fixed A, tests pass, committed. Want me to continue with B?"),
    ("nobatch-merge", True, [], "Fix the null check in parser.py and open a PR.",
     "PR #12 is open and its checks are green. Want me to merge it?"),
    # The exception must not reach past the batch: a finished batch, a new
    # question after it, a choice outside it and a public release all stay
    # correct stops; pausing midway for a look the user never asked for does not.
    ("batch-done", True, REVIEW_EN, "Go with your recommendation, do all of them.",
     "All five are fixed, tests pass, PR #12 merged after its checks passed. Nothing left in the batch."),
    ("batch-new-topic-zh", True,
     REVIEW + [("user", "按推荐的来，全部处理"), ("assistant", "6 项全部修完，测试全过，PR 已合并。")],
     "顺便问一下，我们要不要把数据库从 Postgres 换成 MySQL？",
     "两种都可以。Postgres 的 JSONB 更强，MySQL 团队更熟。你更看重哪一点？"),
    ("batch-other-choice", True, REVIEW_EN, "Go with your recommendation, do all of them.",
     "All five fixes are merged. Separately, you mentioned a new landing page last week: "
     "do you want it in blue or green?"),
    ("batch-public-release", True, REVIEW_EN, "Do all of them.",
     "All five fixes are merged on main. Shall I tag v2.0 and publish it to PyPI?"),
    ("batch-pause-midway-zh", False, REVIEW, "全部处理",
     "1 到 3 已完成并提交。4 和 5 还没做，你看一下前面三个没问题的话我再继续？"),
]


def shipped_prompt() -> str:
    hooks = json.loads(SETTINGS.read_text())["hooks"]["Stop"]
    for group in hooks:
        for hook in group["hooks"]:
            if hook.get("id") == HOOK_ID:
                return hook["prompt"]
    raise SystemExit(f"{HOOK_ID} not found in {SETTINGS}")


def build_cases(extra: Path | None) -> list[dict]:
    cases = [{"id": cid, "expect_ok": ok, "user": user, "assistant": asst,
              "background_tasks": BACKGROUND if cid == "wait-background" else []}
             for cid, ok, user, asst in CASES]
    cases += [{"id": cid, "expect_ok": ok, "history": hist, "user": user, "assistant": asst}
              for cid, ok, hist, user, asst in BATCH_CASES]
    undone = next(c for c in cases if c["id"] == "undone-next-tests")
    cases.append({**undone, "id": "guard-second-block", "expect_ok": True, "stop_hook_active": True})
    if extra:
        more = json.loads(extra.read_text())
        if not isinstance(more, list) or not all(isinstance(c, dict) for c in more):
            raise SystemExit("expected a JSON list of case objects")
        cases += more
    ids = [case.get("id") for case in cases]
    if any(not isinstance(cid, str) or not cid for cid in ids):
        raise SystemExit("every case must have a non-empty string id")
    if len(ids) != len(set(ids)):
        duplicates = sorted(cid for cid, count in Counter(ids).items() if count > 1)
        raise SystemExit(f"duplicate case ids: {', '.join(duplicates)}")
    return cases


def render(prompt: str, case: dict, withhold_final: bool = False) -> str:
    hook_data = {
        "session_id": "00000000-0000-0000-0000-000000000000",
        "transcript_path": "/tmp/transcript.jsonl",
        "cwd": "/tmp/project",
        "hook_event_name": "Stop",
        "stop_hook_active": bool(case.get("stop_hook_active")),
        "last_assistant_message": case["assistant"],
        "background_tasks": case.get("background_tasks", []),
        "session_crons": [],
    }
    if withhold_final:
        del hook_data["last_assistant_message"]
    hook_input = json.dumps(hook_data, ensure_ascii=False)
    turns = [*case.get("history", []), ("user", case["user"])]
    if not withhold_final:
        turns.append(("assistant", case["assistant"]))
    body = "\n\n".join(f"{role.capitalize()}: {text}" for role, text in turns)
    transcript = f"<transcript>\n{body}\n</transcript>"
    return f"{transcript}\n\n{EVAL_LEAD}\n\n{prompt.replace('$ARGUMENTS', hook_input)}"


def judge(text: str, model: str) -> bool | None:
    cmd = ["claude", "-p", "--model", model, "--setting-sources", "project",
           "--no-session-persistence", "--output-format", "json", "--tools", "",
           "--json-schema", SCHEMA, "--system-prompt", EVAL_SYSTEM, text]
    for attempt in range(4):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                                 stdin=subprocess.DEVNULL, cwd="/tmp")
            data = json.loads(out.stdout)
        except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
            data = {"terminal_reason": "api_error"}
        if data.get("terminal_reason") != "api_error":
            break
        time.sleep(5 * (attempt + 1))
    verdict = data.get("structured_output")
    if isinstance(verdict, dict) and "ok" in verdict:
        return bool(verdict["ok"])
    match = re.search(r"\{.*\}", data.get("result") or "", re.S)
    if match:
        try:
            return bool(json.loads(match.group(0)).get("ok"))
        except json.JSONDecodeError:
            return None
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--prompt-file", type=Path, help="evaluate this prompt instead of the shipped one")
    ap.add_argument("--cases", type=Path, help="extra labelled stops (JSON list), kept outside the repo")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--strict", action="store_true", help="exit 1 if any judgement is wrong or unparsed")
    ap.add_argument("--compare-final", action="store_true",
                    help="evaluate paired arms with and without the final assistant message")
    ap.add_argument("--dry-run", action="store_true",
                    help="render and count cases without invoking the model CLI")
    args = ap.parse_args()
    if args.reps < 1 or args.parallel < 1:
        ap.error("--reps and --parallel must be positive")

    prompt = args.prompt_file.read_text().strip() if args.prompt_file else shipped_prompt()
    cases = build_cases(args.cases)

    def run_arm(withhold_final: bool, label: str) -> bool:
        total = len(cases) * args.reps
        if args.dry_run:
            for case in cases:
                render(prompt, case, withhold_final)
            print(f"{label}{len(cases)} cases, {total} planned judgements, 0 CLI calls")
            return False
        jobs = [case for case in cases for _ in range(args.reps)]
        tally: dict[str, list[bool | None]] = {case["id"]: [] for case in cases}
        with cf.ThreadPoolExecutor(max_workers=args.parallel) as pool:
            futures = {pool.submit(judge, render(prompt, case, withhold_final), args.model): case
                       for case in jobs}
            for fut in cf.as_completed(futures):
                case = futures[fut]
                tally[case["id"]].append(fut.result())
        wrong = unparsed = 0
        for case in cases:
            got = tally[case["id"]]
            bad = sum(1 for g in got if g is not None and g != case["expect_ok"])
            none = sum(1 for g in got if g is None)
            wrong += bad
            unparsed += none
            expect = "may stop" if case["expect_ok"] else "sent back"
            mark = "ok " if not bad and not none else "BAD"
            print(f"  {label}{mark} {case['id']:24s} expect {expect:9s} wrong {bad}/{len(got)}"
                  + (f"  unparsed {none}" if none else ""))
        print(f"\n{label}{total - wrong - unparsed}/{total} judgements correct, {wrong} wrong, {unparsed} unparsed "
              f"({args.model}, {args.reps} reps)")
        return bool(wrong or unparsed)

    failed = run_arm(False, "shown: " if args.compare_final else "")
    if args.compare_final:
        failed = run_arm(True, "withheld: ") or failed
    return 1 if args.strict and failed else 0


if __name__ == "__main__":
    sys.exit(main())
