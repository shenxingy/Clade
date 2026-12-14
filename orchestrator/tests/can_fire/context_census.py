"""Mutations for configs/scripts/context-census.py, merged into test_self_tests_can_fire.MUTATIONS.

Same contract as the entries in that file: each removes ONE guard, and
`context-census.py --self-test` must go red. The self-test drives main() on
synthetic transcripts under a temporary --root with --now pinned: a session
before and one after the split, a forked copy, subagents with good, missing
and broken meta, and records outside the window, undated and without usage.
"""

from __future__ import annotations

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {"configs/scripts/context-census.py": [
    ("main session report missing from JSON", '"session_summary": census.main_sessions.summary()',
     '"session_summary": {}'),
    # The window and the split.
    ("the window by record time — a call before --since counted",
     "            if not self.start <= when < self.end:\n",
     "            if False:\n"),
    ("an undated record is skipped and tallied, not dropped silently",
     '                self.bump("undated")\n',
     ""),
    ("the split is by session start — every session read as after",
     '        return "after" if session_start >= self.split_at else "before"',
     '        return "after"'),
    ("a subagent takes its lead's start — it is grouped by its own",
     "            begun = self.session_start.get(session)\n            if begun is None:",
     "            begun = None\n            if begun is None:"),
    ("a subagent whose lead was not read is tallied lead_unseen",
     '                self.bump("lead_unseen")\n',
     ""),
    ("main transcripts are read before subagents — a lead's start unknown to its agents",
     "    for path in main_paths + sub_paths:",
     "    for path in sub_paths + main_paths:"),
    # Dedupe across files.
    ("a compaction a forked session repeats is counted once",
     '                if self._once(f"compact:{record[\'uuid\']}" if isinstance(record.get("uuid"), str) else None):',
     "                if True:"),
    ("an API call a forked session repeats is counted once",
     '            if msg_id and not self._once(f"call:{msg_id}"):   # _once(None) is always True',
     "            if False:"),
    ("a call's blocks are one call — each content-block record counted as its own call",
     "        call = calls.get(key) if key else None\n",
     "        call = None\n"),
    # What a call holds.
    ("a call without usage is tallied, not read as zero context",
     '                self.bump("no_usage")\n',
     ""),
    ("context tokens include the cache reads",
     '                                                                 "cache_read_input_tokens")),',
     "                                                                 )),"),
    ("a missing thinking field is not a zero",
     '"thinking": thinking if isinstance(thinking, int) else None, "edits": []}',
     '"thinking": thinking if isinstance(thinking, int) else 0, "edits": []}'),
    ("only file-writing tools are edits — a Bash call counted",
     "    if name not in EDIT_TOOLS or not isinstance(tool_input, dict):\n        return None",
     "    if not isinstance(tool_input, dict):\n        return None"),
    ("Write's size is its content",
     '        return len(str(tool_input.get("content") or ""))',
     '        return len(str(tool_input.get("new_string") or ""))'),
    ("MultiEdit's size is every edit's new text",
     '        return sum(len(str(e.get("new_string") or "")) for e in edits if isinstance(e, dict)) \\',
     '        return sum(len(str(e.get("new_string") or "")) for e in edits[:1] if isinstance(e, dict)) \\'),
    # Summary.
    ("compactions split by scope — subagent compactions counted as main",
     '        scope = "subagents" if tr.is_subagent_transcript(path) else "main"',
     '        scope = "main"'),
    ("Workflow agents and plain agents apart",
     '    return "workflow" if "workflows" in below else "agent"',
     '    return "agent"'),
    ("a root under a directory named workflows makes no agent a Workflow one",
     '    return "workflow" if "workflows" in below else "agent"',
     '    return "workflow" if "workflows" in path.parts else "agent"'),
    ("a subagent with no record in the window is not in the agentType mix",
     "            if not active:  ",
     "            if False:  "),
    ("activity is judged by the window, not by any dated record",
     "                if when is not None and self.start <= when < self.end:\n                    active = True\n",
     "                if when is not None:\n                    active = True\n"),
    ("a subagent with no meta file is kept as (no meta)",
     '    if not meta.exists():\n        return "(no meta)"',
     '    if not meta.exists():\n        return "Explore"'),
    ("meta that will not parse is kept as (unreadable meta)",
     '        return "(unreadable meta)"',
     '        return "(no meta)"'),
    ("proxy 8's bins — 317K belongs above the policy's compaction point",
     "        if tokens >= low:\n",
     "        if tokens > low:\n"),
    ("volume per main session counts only the main thread",
     '            if call["scope"] == "main":\n                per_session',
     '            if True:\n                per_session'),
    # Entry point.
    ("--main-only reads no subagent transcript",
     "    sub_paths = [] if args.main_only else tr.find_subagent_transcripts(roots, file_days)",
     "    sub_paths = tr.find_subagent_transcripts(roots, file_days)"),
    ("--snapshot never overwrites a baseline",
     '    with open(path, "x", encoding="utf-8") as handle:',
     '    with open(path, "w", encoding="utf-8") as handle:'),
    ("nothing to read is NOT MEASURED, not an empty census",
     "    if not main_paths and not sub_paths:\n        return _unmeasured(",
     "    if False:\n        return _unmeasured("),
    ("nothing readable is NOT MEASURED, not an empty census",
     "    if census.unreadable and len(census.unreadable) == len(main_paths) + len(sub_paths):",
     "    if False:"),
]}

# Edits the self-test must stay GREEN on: a reworded caveat changes no count.
NO_OP_CONTROLS: dict[str, list[tuple[str, str, str]]] = {"configs/scripts/context-census.py": [
    ("the report's caveat reworded",
     'CAVEAT = ("Report-only. Proxy 8',
     'CAVEAT = ("Report only. Proxy 8'),
]}
