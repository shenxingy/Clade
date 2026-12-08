"""artifact_lint_eval.py's mutations, run by test_self_tests_can_fire.py.

artifact_lint_eval.py holds artifact-lint.py's `eval-claim` check: a detection
rate printed without its false-positive side. Each entry removes ONE guard of
its vocabulary or unit rules, and the module's own --self-test must go red. The
call site and the units artifact-lint.py's parser hands it are mutated in
can_fire/artifact_lint.py.

Not a test module (no ``test_`` prefix): pytest does not collect it.
"""

from __future__ import annotations

_SCRIPT = "configs/scripts/artifact_lint_eval.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {_SCRIPT: [
    ("the false-positive side pairs a claim",
     "if _FALSE_SIDE.search(unit) or (is_row and _FALSE_SIDE_ROW.search(unit)):",
     "if False:"),
    ("a negative class named anywhere in a row pairs that row",
     " or (is_row and _FALSE_SIDE_ROW.search(unit))",
     ""),
    ("the row reading stays out of prose",
     "(is_row and _FALSE_SIDE_ROW.search(unit))",
     "_FALSE_SIDE_ROW.search(unit)"),
    ("precision is not the false-positive side",
     'r"\\bFPRs?\\b|\\bFPs?\\b|',
     'r"\\bFPRs?\\b|precision|\\bFPs?\\b|'),
    ("'no negative class' pairs a measure that has none",
     'r"|no negative class"',
     'r""'),
    ("the Chinese false side",
     'r"|误报|误判|误杀|误检|假阳|特异|虚警|真人|真样本|真件|无负类"',
     'r""'),
    ("a rate word needs a rate shape, not any digit",
     "if _RATE_WORD.search(unit) and _RATE_SHAPE.search(unit):",
     "if _RATE_WORD.search(unit) and any(c.isdigit() for c in unit):"),
    ("'recall the' is the verb",
     'r"\\brecall\\b(?!\\s+(?:the|that|this|these|those|how|what|when|why|where|from)\\b)"',
     'r"\\brecall\\b"'),
    ("a catch's rate is within reach of it",
     "_CATCH_REACH = 30",
     "_CATCH_REACH = 1000"),
    ("catch-up is not a catch",
     'r"\\bcatch(?:es)?\\b(?!-)|',
     'r"\\bcatch(?:es)?\\b|'),
    ("N of M fakes needs a detection verb",
     "return bool(_N_OF_M_POSITIVES.search(unit) and _DETECT_VERB.search(unit))",
     "return bool(_N_OF_M_POSITIVES.search(unit))"),
    ("N of M fakes found is a detection rate",
     "return bool(_N_OF_M_POSITIVES.search(unit) and _DETECT_VERB.search(unit))",
     "return False"),
    ("a positive noun ends at a hyphen too",
     "tampered)(?![\\w-])",
     "tampered)\\b"),
    ("prose is read a sentence at a time",
     '_SENTENCE_END = re.compile(r"(?<=[.!?])\\s+|(?<=[。！？])")',
     '_SENTENCE_END = re.compile(r"$^")'),
    ("a decimal point does not end a sentence",
     '_SENTENCE_END = re.compile(r"(?<=[.!?])\\s+|(?<=[。！？])")',
     '_SENTENCE_END = re.compile(r"(?<=[.!?])\\s*|(?<=[。！？])")'),
    ("a CJK stop ends a sentence",
     '_SENTENCE_END = re.compile(r"(?<=[.!?])\\s+|(?<=[。！？])")',
     '_SENTENCE_END = re.compile(r"(?<=[.!?])\\s+")'),
    ("'all' and 'none of the' negatives count as the false side",
     r'r"|\b(?:\d[\d,]*|all|none of the)\s+',
     r'r"|\b(?:\d[\d,]*)\s+'),
    ("a bare claim is a FAIL",
     '("eval-claim", "FAIL",',
     '("eval-claim", "WARN",'),
]}

# The self-test must stay GREEN on these, or its red mutations prove nothing.
NO_OP_CONTROLS: dict[str, list[tuple[str, str, str]]] = {_SCRIPT: [
    ("the PASSED line's wording", "both languages)", "English and Chinese)"),
]}
