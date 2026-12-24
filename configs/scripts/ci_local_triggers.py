#!/usr/bin/env python3
"""
ci_local_triggers.py — which events start a workflow, read from its `on:`.
Imported by ci-local.py; installed and bundled beside it.

ci-local.py runs a job, or leaves it out, by these events, so a trigger lost
here is a test that never ran in a run that reads `pass`. That happened: the
reader before this one counted the brackets inside quotes, so in

    on: {push: {tags: ["v}"]}, pull_request: {}}

it saw a workflow only a tag starts, and a failing pull request job was left
out of a green run. So this reader has two answers, the whole `on:` or None,
and ci-local.py reports a workflow it answers None for as not tested. It reads
what workflows are written in: a name, a `[…]` or `{…}` over any number of
lines, a `- ` list, and a block mapping. An event behind an anchor, a merge key
or an escape, or a second `on:` — None. Text YAML refuses may get any answer,
because GitHub starts nothing for it.

Stdlib only, like ci-local.py. test_ci_local_not_tested.py holds it to PyYAML.
"""

from __future__ import annotations

import re

_ON_KEY = re.compile(r"""^(?:on|"on"|'on')\s*:(?=\s|$)""")
_QUOTED = r"""'(?:[^']|'')*'|"(?:[^"\\]|\\.)*\""""
# A plain value inside […] or {…}: it ends at , [ ] { } or a colon before one of them or a space.
_FLOW_SCALAR = re.compile(_QUOTED + r"""|(?:[^\s,\[\]{}"'#&*!|>%@`?:-]|-(?=[^\s,\[\]{}]))"""
                          r"""(?:[^,\[\]{}:#]|:(?![\s,\[\]{}]|$)|(?<!\s)#)*""")
_BLOCK_KEY = re.compile(rf"({_QUOTED}|\w[\w .-]*?)\s*:(?=\s|$)")
_EVENT = re.compile(r"[a-z_]+")
_NOTHING = ("", "null", "~")
# Events that never start a run for a branch push or a pull request. Any event
# not named here (workflow_call, workflow_run, merge_group, create …) may, so a
# workflow that has one is run here like a push or pull request workflow.
_OFF_PUSH_PR = frozenset({"workflow_dispatch", "schedule", "release", "repository_dispatch"})


class _Unreadable(ValueError):
    pass


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _name(text: str) -> str:
    """A key or a list entry without its quotes; an escape in it is not decoded."""
    if text[:1] in ("'", '"'):
        if "\\" in text or "''" in text:
            raise _Unreadable(text)
        return text[1:-1]
    return text.strip()


# ─── […] and {…} ─────────────────────────────────────────────────────────────

def _join(lines: list[str], i: int, text: str) -> tuple[str, int]:
    """A `[…]` or `{…}` that starts with `text` on line i, as one line without its
    comments, and the line after it. A bracket or a # inside quotes is text."""
    out, depth, quote = "", 0, ""
    while True:
        j = 0
        while j < len(text):
            c = text[j]
            if quote:
                if c == "\\" and quote == '"':
                    out, j = out + c, j + 1
                    c = text[j:j + 1]
                elif c == quote:
                    quote = ""              # '' inside '…' closes and opens again
            elif c in "'\"" and (out.rstrip()[-1:] in tuple("[{,:") or out[-1:] == c == "'"):
                quote = c
            elif c == "#" and out[-1:] in (" ", ""):
                break
            else:
                depth += (c in "[{") - (c in "]}")
            out, j = out + c, j + 1
        i += 1
        if depth <= 0:
            return out.strip(), i
        text, out = lines[i].strip(), out + " "     # no line left: read() answers None


def _skip(text: str, i: int) -> int:
    while text[i] == " ":
        i += 1
    return i


def _flow(text: str, i: int = 0) -> tuple[int, dict[str, str]]:
    """Where the value at text[i] ends, and its entries: name -> the text of its value."""
    if text[i] not in "[{":
        scalar = _FLOW_SCALAR.match(text, i)
        if scalar is None:
            raise _Unreadable(text[i:])
        return scalar.end(), {}
    close = "]" if text[i] == "[" else "}"
    entries: dict[str, str] = {}
    i = _skip(text, i + 1)
    while text[i] != close:
        start = i
        i, _ = _flow(text, i)
        entry, value = text[start:i].strip(), ""
        i = _skip(text, i)
        if text[i] == ":" and close == "}":
            start = _skip(text, i + 1)
            i = start
            if text[i] not in ",}":
                i, _ = _flow(text, i)
                value = text[start:i].strip()
                i = _skip(text, i)
        if close == "}" and entry in entries:
            raise _Unreadable(f"{entry} twice")
        entries[entry] = value
        if text[i] == ",":
            i = _skip(text, i + 1)
        elif text[i] != close:
            raise _Unreadable(text[i:])
    return i + 1, entries


def _entries(text: str) -> dict[str, str]:
    """The entries of a whole `[…]` or `{…}`, their names unquoted."""
    return {_name(k): v for k, v in _flow(text)[1].items()}


# ─── The block under `on:` ───────────────────────────────────────────────────

def _value(lines: list[str], i: int, text: str) -> tuple[str, int]:
    """The value `text` starts on line i, without its comment, and the line after it."""
    text = text.strip()
    if not text or text[0] == "#":
        return "", i + 1
    if text[0] in "[{":
        value, after = _join(lines, i, text)
        _entries(value)
        return value, after
    if text[0] in "'\"":
        quoted = re.fullmatch(rf"({_QUOTED})(?:\s+#.*)?", text)
        if quoted is None:
            raise _Unreadable(text)
        return quoted.group(1), i + 1
    if text[0] in "|>":                     # its text is every deeper line
        pad, i = _indent(lines[i]), i + 1
        while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > pad):
            i += 1
        return "|", i
    return re.sub(r"\s#.*$", "", text).strip(), i + 1


def _rows(lines: list[str]) -> list[tuple[int, bool, str, str]]:
    """(indent, is it a `- ` entry, its key or "", its value) for each line that starts one."""
    rows: list[tuple[int, bool, str, str]] = []
    i = 0
    while i < len(lines):
        text, pad = lines[i].strip(), _indent(lines[i])
        if not text or text[0] == "#":
            i += 1
            continue
        if lines[i][pad].isspace():
            raise _Unreadable("a tab")
        dash = text.startswith("- ")
        text = text[2:].strip() if dash else text
        key = _BLOCK_KEY.match(text)
        if key is None and not dash:
            # The rest of a plain value: deeper than its key, and no key itself.
            if not rows or pad <= rows[-1][0] or rows[-1][3][:1] in tuple("[{'\"|") + ("",):
                raise _Unreadable(text)
            i += 1
            continue
        value, i = _value(lines, i, text[key.end():] if key else text)
        rows.append((pad, dash, _name(key.group(1)) if key else "", value))
    return rows


def _filters(value: str, rows: list[tuple[int, bool, str, str]]) -> dict[str, str]:
    """An event's filters, name -> the text of its value ("" when it is on the lines below)."""
    if value not in _NOTHING:
        if value[0] not in "[{" or rows:
            raise _Unreadable(value)
        return _entries(value)
    filters: dict[str, str] = {}
    for pad, dash, key, text in rows:
        if pad == rows[0][0] and not dash:
            if key in filters:
                raise _Unreadable(f"{key} twice")
            filters[key] = text
    return filters


def _block(lines: list[str]) -> dict[str, dict[str, str]]:
    rows = _rows(lines)
    if not rows:
        raise _Unreadable("no event")
    pad, listed = rows[0][0], rows[0][1]
    if listed:
        return {_name(row[3]): {} for row in rows}
    starts = [i for i, row in enumerate(rows) if row[0] == pad and not row[1]]
    events: dict[str, dict[str, str]] = {}
    for start, end in zip(starts, starts[1:] + [len(rows)]):
        _, _, name, value = rows[start]
        if name in events:
            raise _Unreadable(f"{name} twice")
        events[name] = _filters(value, rows[start + 1:end])
    return events


def read(lines: list[str]) -> dict[str, dict[str, str]] | None:
    """A workflow's events, each with its filters: {"push": {"tags": '["v*"]'}}.
    {} when the file has no `on:`, None when it has one this cannot read whole."""
    starts = [i for i, line in enumerate(lines) if _ON_KEY.match(line)]
    if not starts:
        return {}
    start = starts[0]
    # At column 0 a comment, `- push` or `]` does not end the block; a key does.
    end = next((i for i in range(start + 1, len(lines))
                if lines[i] and not lines[i][0].isspace() and not re.match(r"[]#}]|-(\s|$)", lines[i])),
               len(lines))
    try:
        if len(starts) > 1:                 # one of them is inside a string
            raise _Unreadable("a second on:")
        text = lines[start].split(":", 1)[1]
        value, after = _value(lines[:end], start, text)
        rest = [line for line in lines[after:end] if line.strip() and line.lstrip()[0] != "#"]
        if not value:
            events = _block(lines[after:end])
        elif rest:
            raise _Unreadable(rest[0])
        elif value[0] in "[{":
            events = {name: _filters(v, []) for name, v in _entries(value).items()}
        else:
            events = {_name(value): {}}
        if not events or not all(_EVENT.fullmatch(name) for name in events):
            raise _Unreadable("an event name")
    except (_Unreadable, IndexError):       # IndexError: the text ended inside a bracket
        return None
    return events


# ─── Workflows no push or pull request starts ────────────────────────────────

def tag_tier(events: dict[str, dict[str, str]]) -> str | None:
    """The tag filter of a workflow that only a tag push starts — e.g.
    `tags: ["v*"]` — or None."""
    filters = events.get("push", {})
    if not filters.keys() & {"tags", "tags-ignore"} or filters.keys() & {"branches", "branches-ignore"}:
        return None
    if not events.keys() - {"push"} <= _OFF_PUSH_PR:
        return None
    key = "tags" if "tags" in filters else "tags-ignore"
    return f"{key}: {filters[key]}" if filters[key] else key   # a block list shows its key


def scheduled_tier(events: dict[str, dict[str, str]]) -> bool:
    """A schedule starts this workflow, and no push or pull request does. A workflow
    only a manual run starts is not one: some repositories keep the tests of every
    change in one, and their local run is the only gate those tests have."""
    return "schedule" in events and events.keys() <= _OFF_PUSH_PR
