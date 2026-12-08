#!/usr/bin/env python3
"""artifact_lint_eval — a detection rate is not a result without its false-positive side.

artifact-lint.py's `eval-claim` check, in its own module beside it because
that file stood at 1,435 of the 1,500-line cap (test_conventions.py).
artifact-lint.py imports it from beside itself; it also runs alone:

    python3 artifact_lint_eval.py --self-test

The rule, stated in prose in configs/skills/artifact/references/eval-report.md:
a sentence or table row that claims a detection rate — recall, TPR, a
detection rate, "catches 40 of 50", "N of M fakes", 召回 / 检出 / 抓到 —
carries its false-positive side in the same sentence or row: an FPR,
specificity, false alarms, or "N of M reals / controls". Precision does not
count: it moves with the base rate, so it hides what the negatives did. A
measure with no negative class says so in the same place ("no negative
class"), which is visible to the reader, not a silenced lint.

Why: an audit of agent memory across nine repositories on 2026-12-07 found
about 30 lessons of one kind, the largest cluster of all: a detection number
reported without the matched negatives at the deployed decision logic, and
at least one owner-facing claim was retracted for it. Prose rules already
said "pair TPR with FPR"; nothing checked a page for it.

Measured on 2026-12-08 over one company artifact hub (1,784 pages with
a manifest, none over 3 MB): it fires on 314. The vocabulary was tuned on
three samples of 40 fired pages, then a fourth sample of 40 it had not seen
was labelled by hand: 26 were real misses (a recall, TPR or "caught N%" with
no false-positive figure beside it), 3 wrote the false side in a form since
accepted ("genuine 13/2,381", 正常样本收到警告, 真件), and 11 were not
detection rates at all (a quoted list of banned claims, a question, "caught
the edited total", a plan). So roughly 3 fires in 4 are real. A false fire is
fixed by rewording; it is cheap, and the miss it exists for is not.

Limits, and they are real: it reads one sentence or one table row at a time
(a table row is read together with the table's first row, its header, and a
negative class named anywhere in a row counts). It cannot tell whether the
FPR was measured on the right negatives, at the deployed operating point, or
on distinct samples; those stay prose in eval-report.md. A rate with no rate
shape ("about a quarter", "recall 4" as a bare digit) is not seen.

stdlib only.
"""
from __future__ import annotations

import re
import sys
from typing import Iterable

Finding = tuple[str, str, str]   # (id, level, message), as artifact-lint.py

# ─── Vocabulary ──────────────────────────────────────────────────────────────

# A rate word claims a detection rate beside a rate shape anywhere in the unit:
# a percentage, N of M, N/M, M 个中的 N, or a decimal (recall 0.91). A bare
# digit is not enough: on one company hub it was a timestamp, a model size
# ("4B"), a row number or a date in most of the fires it caused. "recall the"
# and its kin are the verb.
_RATE_WORD = re.compile(
    r"\brecall\b(?!\s+(?:the|that|this|these|those|how|what|when|why|where|from)\b)"
    r"|\bTPRs?\b|true[- ]positive rate|detection rate|召回|检出率", re.I)
_RATE_SHAPE = re.compile(r"\d\s?%|\b(?:\d[\d,]*|none|all|no)\s+(?:out\s+)?of\s+(?:the\s+)?\d|\d\s*/\s*\d"
                         r"|\d\s*个?[中里]的?\s*\d|(?<![\w.])\d{0,3}\.\d+(?!\w|\.\d)", re.I)
# "catches" and 检出 are common words ("what it catches", "catch-up", "检出了"),
# so they claim a rate only with the rate shape within _CATCH_REACH characters.
_CATCH_WORD = re.compile(r"\bcatch(?:es)?\b(?!-)|\bcaught\b|检出|抓到", re.I)
_CATCH_REACH = 30
# "N of M fakes" with a detection verb in the unit; without one it counts how
# many there are ("8 of 102 attacks change the file"), not what was found.
_N_OF_M_POSITIVES = re.compile(
    r"\b\d[\d,]*\s*(?:(?:out\s+)?of|/)\s*(?:the\s+)?\d[\d,]*\s+(?:[\w-]+\s+)?"
    r"(?:fakes?|frauds?|forger(?:y|ies)|deepfakes?|(?:face-?)?swaps?|positives|attacks?|spoofs?|scams?|tampered)(?![\w-])",
    re.I)
_DETECT_VERB = re.compile(r"\b(?:caught|catch(?:es)?|detect(?:s|ed)?|flag(?:s|ged)?|miss(?:es|ed)?|found|identified)\b"
                          r"|抓|检出|识别|漏", re.I)
# The negative class: what a detector must leave alone.
_NEG = r"(?:reals?|controls?|ctrls?|genuine|benign|negatives?|originals?|authentic|bona[- ]?fide|legit(?:imate)?)"
# The false-positive side, or the stated absence of a negative class: an FPR,
# specificity, false alarms or flags, recall@1% or "at a 1% budget" (an
# operating point named by its FPR), a rate or count over the negatives
# ("2 of 400 reals", "flags 5.7% of genuine ones", "all 80 genuine files
# clear", "genuine flagged 0.9%", "genuine 13/2,381").
_FALSE_SIDE = re.compile(
    r"\bFPRs?\b|\bFPs?\b|false[- ]?(?:positive|alarm|flag)s?|\bspecificity\b|\bTNR\b|true[- ]negative rate"
    r"|(?:recall|TPR)\s?@\s?[\w-]*?\d[\d.]*\s?%|\d\s?%\s+(?:FPR\s+|false[- ]positive\s+)?budget"
    r"|(?:\bof|/)\s*(?:the\s+)?\d[\d,]*\s+(?:[\w-]+\s+)?(?:" + _NEG + r"|clean)\b"
    r"|\d\s?%\s+of\s+(?:the\s+)?(?:[\w-]+\s+)?" + _NEG + r"\b"
    r"|\b(?:\d[\d,]*|all|none of the)\s+(?:[\w-]+\s+)?" + _NEG + r"\b"
    r"|\b" + _NEG + r"\s+(?:[\w-]+\s+){0,4}(?:flagged|flags?|fires?|alarms?)\b|\b" + _NEG + r"\s*[:=]?\s*\d[\d,]*\s*/\s*\d"
    r"|no negative class"
    r"|误报|误判|误杀|误检|假阳|特异|虚警|真人|真样本|真件|无负类"
    r"|(?:正常|真实|良性)[^，。；！？,;]{0,10}(?:标|判|拦|报|警)", re.I)
# A table row also counts a negative class named anywhere in it, header included:
# a "Clean flagged" or "ctrl" column is the false-positive side of every row.
_FALSE_SIDE_ROW = re.compile(r"\b" + _NEG + r"\b|\bclean\b|真实|正常|良性", re.I)
# A sentence ends at . ! ? followed by space, or at a CJK stop. A decimal
# point has no space after it, so 30.9% stays whole.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|(?<=[。！？])")

_FIX = ("state its false-positive side in the same sentence or row — FPR or specificity at the deployed "
        "decision logic, or 'N of M reals/controls flagged' — or write 'no negative class' where the measure "
        "has none (references/eval-report.md)")


# ─── Check ───────────────────────────────────────────────────────────────────

def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def claims_detection(unit: str) -> bool:
    """The unit states a detection rate: a rate word with a rate, a catch beside one, or N of M fakes found."""
    if _RATE_WORD.search(unit) and _RATE_SHAPE.search(unit):
        return True
    for m in _CATCH_WORD.finditer(unit):
        if _RATE_SHAPE.search(unit[max(0, m.start() - _CATCH_REACH):m.end() + _CATCH_REACH]):
            return True
    return bool(_N_OF_M_POSITIVES.search(unit) and _DETECT_VERB.search(unit))


def unpaired(prose: Iterable[str], rows: Iterable[str]) -> list[str]:
    """Each sentence of `prose` and each table row in `rows` that claims a detection rate with no false-positive side."""
    units = [(s, False) for block in prose for s in sentences(block)] + [(r, True) for r in rows if r.strip()]
    out = []
    for unit, is_row in units:
        if not claims_detection(unit):
            continue
        if _FALSE_SIDE.search(unit) or (is_row and _FALSE_SIDE_ROW.search(unit)):
            continue
        out.append(re.sub(r"\s+", " ", unit).strip())
    return out


def findings(prose: Iterable[str], rows: Iterable[str]) -> list[Finding]:
    bare = unpaired(prose, rows)
    if not bare:
        return []
    return [("eval-claim", "FAIL", f"{len(bare)} detection-rate claim(s) with no false-positive side, first: "
                                   f"{bare[0][:100]!r}; {_FIX}")]


# ─── Self-test ───────────────────────────────────────────────────────────────

# (unit, flagged?, why) — each guard above is the reason one of these holds
_CASES = (
    ("Recall is 45% and precision 90%.", True, "precision is not the false-positive side"),
    ("Recall 30.9% of 12,152 forgeries at 1% real-clean FPR (n=1,921).", False, "an FPR on the same line pairs it"),
    ("It catches 40 of 50 at the shipped threshold.", True, "a catch with N of M is a detection rate"),
    ("The radar catches 5 new concepts a week.", False, "a catch with no rate shape is ordinary English"),
    ("The new model detected 44 of 50 deepfakes.", True, "N of M fakes found is a detection rate"),
    ("8 of 102 whiteout attacks change the file.", False, "N of M fakes with no detection verb is a count"),
    ("A spot check found 8 of 12 scam-ed leads.", False, "scam-ed is not a scam"),
    ("Total after two weeks (catch-up) is exactly 40/25/15.", False, "catch-up is not a catch"),
    ("Its catches are listed below; the self-test scored 0.28 on the old suite.", False,
     "a rate more than 30 characters from the catch is not its rate"),
    ("44/50 deepfakes detected, and 2 of 400 held-out reals flagged.", False, "'of N reals' is the false side"),
    ("TPR 0.91 with specificity 0.99.", False, "specificity is the false side"),
    ("Detection rate 88% with 3 false alarms.", False, "false alarms are the false side"),
    ("Attention recall was 8 of 40 sources (no negative class).", False, "a stated absent negative class"),
    ("Recall is stuck at about a quarter.", False, "no digit, no rate the check can see"),
    ("The 4B model fails on recall, not on instruction-following.", False, "a bare digit is not a rate"),
    ("Also recall the finding: v4 ranks these fakes at 0.99.", False, "recall the is the verb"),
    ("The 0.5 threshold yields 19% recall.", True, "a percentage beside recall"),
    ("TPR 0.91 at the shipped threshold.", True, "a decimal is a rate"),
    ("Recall reached 0.91.", True, "a decimal at a sentence's end is a rate"),
    ("Recall moved from build 1.11.3 to build 2.0.1.", False, "a version number is not a rate"),
    ("The vendor flagged 10 / 98 forgeries and 0 / 15 originals.", False, "originals are the negatives"),
    ("Genuine flagged 1.39%, edits caught 71%.", False, "genuine flagged is the false side"),
    ("Genuine sent to review or flagged 5.8%, edits caught 63%.", False, "up to four words between genuine and flagged"),
    ("模型抓到了 7/122，但把真人也判成假的。", False, "真人 judged fake is the false side"),
    ("She recalled 3 meetings.", False, "recalled is not recall"),
    ("召回率 92%。", True, "a Chinese rate word"),
    ("召回率 92%，误报率 1%。", False, "a Chinese false side"),
    ("新模型在 50 个中抓到 11 个。", False, "抓到 without a rate shape is not a rate"),
    ("新模型抓到 11/50。", True, "抓到 with a rate shape"),
    ("什么都没检出，见 2026-10-19 的文档。", False, "检出 beside a date is not a rate"),
    ("Net gain over v8: +0.05 recall@1%.", False, "recall@1% names its FPR operating point"),
    ("v8: recall@matched-5%-benign 0.507.", False, "recall@<label>-5% names its operating point"),
    ("Recall at a 1% budget is 0.813.", False, "a 1% budget is the FPR operating point"),
    ("号码核查抓到骗局电话的 24–35%，同时把 8–11% 的正常电话也标了出来。", False, "正常…标 is the false side"),
    ("两轮检出约 83% 的诈骗样本，有 2/164 条正常样本收到警告。", False, "正常…警告 is the false side"),
    ("Pooled caught 0.48 -> 0.55; genuine 13/2,381 = 0.55%.", False, "genuine N/M is the false side"),
    ("It caught 89% of scams with 1.9% false flags.", False, "false flags are the false side"),
    ("It catches 71% of forgeries and flags 5.7% of genuine ones.", False, "a rate over the genuine ones"),
    ("All 80 genuine files cleared, and 95 of 149 forgeries too.", False, "a count of the negatives"),
    ("It caught 40 of 50 forgeries and none of the genuine files.", False, "'none of the genuine' is the false side"),
    ("Recall 80%, and all genuine files cleared.", False, "'all genuine' is the false side"),
)
# (table row, flagged?, why) — a row reads a negative class anywhere in it, header included
_ROWS = (
    ("System | Forgeries caught | Clean flagged || 25 / 33 (76%) | 0 / 17", False, "a Clean flagged column"),
    ("rule set | dev recall | ctrl || set A | 0.431 (255) | 0/60", False, "a ctrl column"),
    ("Generator | n | Recall % || gen-a | 150 | 100.0", True, "a recall column alone"),
)
# (paragraph, flagged?, why) — prose only: the sentence is the unit
_PARAGRAPHS = (
    ("Recall is 45%. FPR is 2% on another set.", True, "an FPR in the next sentence does not pair the recall"),
    ("Recall 45% at 0.5% FPR. Next we score v10.", False, "a decimal point does not end a sentence"),
    ("召回率 92%。误报率另算。", True, "a CJK stop ends a sentence"),
    ("95 of the 149 forgeries were missed: they came back clean.", True, "in prose, clean as a verdict on positives is no negative class"),
)


def _self_test() -> int:
    failures = []
    for unit, flagged, why in _CASES:
        got = bool(unpaired([unit], []))
        if got != flagged:
            failures.append(f"{unit!r}: flagged={got}, want {flagged} ({why})")
        got_row = bool(unpaired([], [unit]))
        if got_row != flagged:
            failures.append(f"as a table row, {unit!r}: flagged={got_row}, want {flagged} ({why})")
    for row, flagged, why in _ROWS:
        if bool(unpaired([], [row])) != flagged:
            failures.append(f"row {row!r}: want flagged={flagged} ({why})")
        if flagged is False and not unpaired([row], []):
            failures.append(f"{row!r} as prose must still be flagged: the column reading is for rows only")
    for para, flagged, why in _PARAGRAPHS:
        got = bool(unpaired([para], []))
        if got != flagged:
            failures.append(f"{para!r}: flagged={got}, want {flagged} ({why})")
    row = "Recall is 45%. FPR is 2%."
    if unpaired([], [row]):
        failures.append("a table row is one unit: its sentences are not split apart")
    found = findings(["Recall is 45% and precision 90%.", "Recall 31% at 1% FPR."], [])
    if not (len(found) == 1 and found[0][:2] == ("eval-claim", "FAIL") and "1 detection-rate claim" in found[0][2]
            and "Recall is 45%" in found[0][2]):
        failures.append(f"one FAIL names the count and the first bare claim, got {found}")
    if findings(["Recall 31% at 1% FPR."], ["Model | Recall | FPR"]):
        failures.append("a page with every claim paired has no finding")
    if failures:
        print("artifact_lint_eval --self-test: FAIL")
        for f in failures:
            print("  -", f)
        return 1
    print(f"artifact_lint_eval --self-test: PASSED ({len(_CASES)} units, {len(_ROWS)} rows, {len(_PARAGRAPHS)} paragraphs, both languages)")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(_self_test())
    print("usage: artifact_lint_eval.py --self-test   (the check runs inside artifact-lint.py)", file=sys.stderr)
    sys.exit(2)
