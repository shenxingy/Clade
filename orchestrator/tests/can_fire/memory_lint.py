"""memory-lint.py's mutations, run by test_self_tests_can_fire.py.

The contract is the one that file's docstring states: each entry removes ONE
guard, and the script's own --self-test must go red. Its --self-test drives
main() on a synthetic HOME (a sync store, a local store, a profile link into
the store); no real memory is read.

Not a test module (no ``test_`` prefix): pytest does not collect it.
"""

from __future__ import annotations

_S = "configs/scripts/memory-lint.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {_S: [
    # ─── Credentials ───
    ("the redact.py token patterns", "        for hit in redact.scan(text):", "        for hit in []:"),
    ("the unquoted-assignment patterns", "    for kind, pattern, group in _EXTRA_SECRETS:",
     "    for kind, pattern, group in ():"),
    ("the placeholder filter — <your-password> and $VAR read as secrets",
     "            if _PLACEHOLDER.match(m.group(group)):\n                continue",
     "            if False:\n                continue"),
    ("symmetric spacing around = — '?token= deprecated' reads as a secret",
     r'''r"(?:=|\s+=\s+)([^''', r'''r"\s*=\s*([^'''),
    ("a finding carries the kind, never the value",
     "                hits.append((line, kind))", "                hits.append((line, m.group(group)))"),
    # ─── Sizes ───
    ("the large-file boundary — exactly 8,192 bytes fires",
     "if path.stat().st_size > LARGE_FILE_BYTES:", "if path.stat().st_size >= LARGE_FILE_BYTES:"),
    ("the index line boundary — 160 lines is silent",
     "if lines >= INDEX_LINE_WARN or size >= INDEX_BYTE_WARN:",
     "if lines > INDEX_LINE_WARN or size >= INDEX_BYTE_WARN:"),
    ("the index byte boundary — 20,000 bytes is silent",
     "if lines >= INDEX_LINE_WARN or size >= INDEX_BYTE_WARN:",
     "if lines >= INDEX_LINE_WARN or size > INDEX_BYTE_WARN:"),
    # ─── Index and links ───
    ("the URL skip — an https link reads as a missing file",
     'if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):', "if not target:"),
    ("the missing index target check", "                if not (base / target).exists():",
     "                if False:"),
    ("the unindexed check", "            if name not in indexed:", "            if False:"),
    ("a [[link]] in MEMORY.md indexes its file",
     '                indexed.add(target if target.endswith(".md") else target + ".md")', "                pass"),
    ("code is stripped before links are read", "    stripped = _strip_code(text)\n    found = []",
     "    stripped = text\n    found = []"),
    ("bash's [[ -f x ]] is not a link",
     'if not target or target != target.strip() or re.search(r"[$\\"=]", target):', "if not target:"),
    ("[[name|alias]] names name", 'target = raw.split("|", 1)[0].split("#", 1)[0]', "target = raw"),
    ("'-' and '_' name the same file", 'return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")',
     "return name"),
    ("a frontmatter name resolves a link",
     'known.update(_link_key(n) for n in (name[:-3], name_value or "") if n)',
     "known.update(_link_key(n) for n in (name[:-3],) if n)"),
    ("the dangling-link check", "            if _link_key(target) not in known and not (base / target).is_file():",
     "            if False:"),
    # ─── Names and log density ───
    ("a file with no frontmatter has no name", "        if not name_value:", '        if name_value == "":'),
    ("the log-density boundary — 5 lines fire", "if log_lines >= LOG_MIN_LINES:", "if log_lines > LOG_MIN_LINES:"),
    ("'State at HH:MM' is a log line", r"(?:State at \d{1,2}:\d{2}", r"(?:NO SUCH LINE \d{1,2}:\d{2}"),
    # ─── Stores ───
    ("SYNC_DIR is read from .sync-config", '        m = re.match(r"^\\s*(?:export\\s+)?SYNC_DIR=(.*)$", line)',
     "        m = None"),
    ("a profile link into the store is the store entry", "        physical = os.path.realpath(path)",
     "        physical = str(path)"),
    ("retired and archived stores get credentials only", '    hygiene = record["state"] == "active"',
     "    hygiene = True"),
    ("an .archived marker", 'else "archived" if (base / ".archived").exists() else "active")', 'else "active")'),
    # ─── Project paths ───
    ("only this host's .project-paths lines", "if len(fields) != 2 or fields[0] != host or not fields[1]:",
     "if len(fields) != 2 or not fields[1]:"),
    ("a recorded path that is gone", "        if not target.is_dir():", "        if False:"),
    ("a slug that decodes to nothing", "        if not slug_exists(slug, listing):", "        if False:"),
    # ─── Duplicates, budget, output ───
    ("a cluster spans two stores", "if len({items[i][0] for i in members}) >= 2:", "if True:"),
    ("the duplicate similarity floor", ">= DUP_MIN_JACCARD:", ">= 0.1:"),
    ("the budget between stores", "    for record in records:\n        if deadline.expired():",
     "    for record in records:\n        if False:"),
    ("the budget between files", "    for name in files:\n        if deadline.expired():",
     "    for name in files:\n        if False:"),
    ("a partial run says so in --summary", '    if not report["complete"]:', "    if False:"),
    ("--summary is silent when clean", "    if rest:", "    if True:"),
    ("--skip leaves a check out", '    return [f for f in findings if f["check"] not in skip], titles, True',
     "    return findings, titles, True"),
    ("--strict exits 1 on findings", "    return 1 if args.strict and found else 0", "    return 0"),
]}

NO_OP_CONTROLS: dict[str, list[tuple[str, str, str]]] = {_S: [
    ("a section comment reworded", "# ─── Cross-store duplicates ───", "# ─── Duplicates across stores ───"),
]}
