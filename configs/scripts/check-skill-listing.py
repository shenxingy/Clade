#!/usr/bin/env python3
"""check-skill-listing.py — does every model-facing skill keep its description?

What Claude Code does (read from the 2.1.258 binary, 2026-09-20)
-----------------------------------------------------------------
The skill listing the model sees is one line per skill,

    - <name>: <description>[ - <when_to_use>]        (capped at 1536 chars)

under a budget of `window_tokens × bytes_per_token × skillListingBudgetFraction`
(default 0.01; `SLASH_COMMAND_TOOL_CHAR_BUDGET` overrides it in characters).
bytes_per_token is 4 for the Claude 4.x family and 3 for later models. When the
listing exceeds the budget, Claude Code keeps every bundled skill in full,
lists any `skillOverrides: name-only` skill as `- <name>`, then walks the rest
in DESCENDING usage score — `usageCount × max(0.5^(days_since_use/7), 0.1)`,
stored per machine in ~/.claude.json — and keeps a description only while it
fits. Everything else becomes name-only. A never-used skill scores 0.

Measured on this machine: a 200k-context model gets 8,000 chars; the listing
was 66,408 chars over 166 skills; 103 of Clade's 144 skills had never been
used. Under those numbers a fresh install cannot auto-select a single Clade
skill on a 200k model — the bundled skills alone fill the budget.

What this checks
----------------
Recomputes the listing from configs/skills with Clade's shipped
configs/settings-skill-overrides.json applied, and asks, for a FRESH install
(no usage history) on a 200k model at the shipped fraction: does the whole
model-facing listing fit, so that no description is dropped? That is the gate
— it depends only on things this repository controls (descriptions, the
overrides file, the fraction). It also reports the 1M-window case, the minimum
fraction that would fit, and, with --usage, what THIS machine's history would
keep.

What the gate cannot see, and --transcript reads
------------------------------------------------
The gate counts Clade's skills and charges everything else a flat
RESERVED_CHARS. The real listing also carries plugin skills and the user's own
skills, which this repository does not control, and on a host with plugins
installed they can outweigh the reserve several times over (the 2026-11-26
sweep, docs/research/2026-11-26-sweep.md). `--transcript PATH` (or
`--transcript` alone: the newest main-thread transcript under the Claude Code
projects directories that holds one) reads the
`skill_listing` attachment Claude Code writes into the session transcript — the
listing exactly as the model received it — and reports its size by source
(Clade, plugin `name:skill`, other), what it spends beyond the reserve, whether
it fits each budget at the shipped fraction, and which entries arrived
name-only or truncated. It exits 1 when a Clade skill arrived name-only without
a name-only override (its description was dropped), 2 when no transcript holds
a listing (NOT MEASURED), else 0. Host-dependent, so CI never runs it.

Stdlib only: the syntax-check CI job installs no dependencies.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skill_frontmatter as sf  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SKILLS = REPO / "configs" / "skills"
OVERRIDES = REPO / "configs" / "settings-skill-overrides.json"

DESC_CAP = 1536              # skillListingMaxDescChars default
DEFAULT_FRACTION = 0.01      # skillListingBudgetFraction default
# The bundled skills (dataviz, code-review, artifact-*, claude-api, …) always
# keep their description and are counted BEFORE anything of ours. Measured
# from one session's listing on 2026-09-20; re-measure when it looks wrong.
RESERVED_CHARS = 8000
SCENARIOS = (
    # label, window tokens, bytes per token
    ("200k window · 4 bytes/token (Sonnet 4.x, Haiku 4.5)", 200_000, 4),
    ("1M window · 3 bytes/token (Fable 5.1, Opus 5)", 1_000_000, 3),
)
GATE_SCENARIO = 0            # the fresh-install 200k case is the one that must fit


# ─── Listing arithmetic (mirrors the binary) ───


def entry_text(skill: dict, name_only: bool) -> str:
    if name_only:
        return f"- {skill['name']}"
    desc = skill["description"]
    if skill.get("when_to_use"):
        desc = f"{desc} - {skill['when_to_use']}"
    if len(desc) > DESC_CAP:
        desc = desc[:DESC_CAP - 1] + "…"
    return f"- {skill['name']}: {desc}"


def budget_chars(window: int, bytes_per_token: int, fraction: float) -> int:
    env = os.environ.get("SLASH_COMMAND_TOOL_CHAR_BUDGET")
    if env and env.isdigit() and int(env) > 0:
        return int(env)
    return max(1, math.floor(window * bytes_per_token * fraction))


def usage_score(entry: dict | None, now_ms: float) -> float:
    if not entry:
        return 0.0
    days = (now_ms - float(entry.get("lastUsedAt", 0))) / 86_400_000
    return float(entry.get("usageCount", 0)) * max(0.5 ** (days / 7), 0.1)


def simulate(skills: list[dict], overrides: dict[str, str], budget: int,
             reserved: int, usage: dict[str, dict] | None) -> dict:
    """Return which skills keep a description under the binary's greedy fill."""
    now_ms = time.time() * 1000
    forced = {s["name"] for s in skills if overrides.get(s["name"]) == "name-only"}
    full = {s["name"]: entry_text(s, False) for s in skills}
    short = {s["name"]: entry_text(s, True) for s in skills}
    total = sum(len(short[n]) if n in forced else len(full[n]) for n in full) + (len(skills) - 1)
    listing = total + reserved
    if listing <= budget:
        return {"fits": True, "chars": total, "listing": listing, "budget": budget,
                "kept": sorted(n for n in full if n not in forced), "dropped": [],
                "forced": sorted(forced)}
    # Over budget: base cost is every name plus the reserved bundled block, then
    # descriptions are added in descending usage score while they fit.
    base = sum(len(short[n]) for n in full) + (len(skills) - 1) + reserved
    remaining = budget - base
    candidates = [s["name"] for s in skills if s["name"] not in forced]
    scores = {n: usage_score((usage or {}).get(n), now_ms) for n in candidates}
    candidates.sort(key=lambda n: -scores[n])            # stable: ties stay alphabetical
    kept, dropped = [], []
    for n in candidates:
        extra = len(full[n]) - len(short[n])
        if extra <= remaining:
            kept.append(n)
            remaining -= extra
        else:
            dropped.append(n)
    return {"fits": False, "chars": total, "listing": listing, "budget": budget,
            "kept": sorted(kept), "dropped": sorted(dropped), "forced": sorted(forced)}


def min_fraction(total_chars: int, reserved: int, window: int, bytes_per_token: int) -> float:
    return (total_chars + reserved) / (window * bytes_per_token)


# ─── Loading ───


def load_overrides(path: Path | None) -> tuple[dict[str, str], float]:
    if path is None or not path.exists():
        return {}, DEFAULT_FRACTION
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return {}, DEFAULT_FRACTION
    data = json.loads(text)
    return dict(data.get("skillOverrides") or {}), float(data.get("skillListingBudgetFraction") or DEFAULT_FRACTION)


def load_usage(path: Path | None) -> dict[str, dict] | None:
    if path is None:
        return None
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")).get("skillUsage") or {})
    except (OSError, ValueError):
        return None


# ─── Report ───


def run(skills_dir: Path, overrides_path: Path | None, usage_path: Path | None,
        reserved: int, fraction_override: float | None, as_json: bool) -> int:
    skills = sf.iter_skills(skills_dir)
    if not skills:
        print(f"check-skill-listing: no skills under {skills_dir}", file=sys.stderr)
        return 2
    overrides, fraction = load_overrides(overrides_path)
    if fraction_override is not None:
        fraction = fraction_override
    usage = load_usage(usage_path)
    results = []
    for label, window, bpt in SCENARIOS:
        b = budget_chars(window, bpt, fraction)
        fresh = simulate(skills, overrides, b, reserved, None)
        row = {"scenario": label, "window": window, "bytes_per_token": bpt, "fraction": fraction,
               "budget": b, "reserved": reserved, "listing_chars": fresh["listing"],
               "fits": fresh["fits"], "name_only_by_override": len(fresh["forced"]),
               "dropped_fresh": fresh["dropped"],
               "min_fraction": round(min_fraction(fresh["chars"], reserved, window, bpt), 4)}
        if usage is not None:
            row["dropped_with_usage"] = simulate(skills, overrides, b, reserved, usage)["dropped"]
        results.append(row)
    gate = results[GATE_SCENARIO]
    ok = gate["fits"]
    if as_json:
        print(json.dumps({"ok": ok, "skills": len(skills), "results": results}, indent=2, ensure_ascii=False))
        return 0 if ok else 1
    print(f"check-skill-listing: {len(skills)} skills under {skills_dir.relative_to(REPO) if skills_dir.is_relative_to(REPO) else skills_dir}; "
          f"{sum(1 for v in overrides.values() if v == 'name-only')} name-only overrides; fraction {fraction}; reserved {reserved} chars for bundled skills")
    for r in results:
        verdict = "fits" if r["fits"] else f"OVER — {len(r['dropped_fresh'])} skill(s) would be name-only on a fresh install"
        print(f"  {r['scenario']}: budget {r['budget']:,} chars, listing {r['listing_chars']:,} → {verdict} "
              f"(minimum fraction {r['min_fraction']})")
        if r["dropped_fresh"]:
            print("    dropped (fresh install, alphabetical tie-break): " + ", ".join(r["dropped_fresh"][:12])
                  + (f" … +{len(r['dropped_fresh']) - 12} more" if len(r["dropped_fresh"]) > 12 else ""))
        if "dropped_with_usage" in r:
            d = r["dropped_with_usage"]
            print(f"    with this machine's usage history: {len(d)} dropped" + (": " + ", ".join(d[:12]) if d else ""))
    if not ok:
        print(f"check-skill-listing: FAIL — the model-facing listing does not fit the fresh-install "
              f"200k budget; raise BUDGET_FRACTION in regen-skill-overrides.py to at least "
              f"{gate['min_fraction']} or shorten descriptions / add name-only overrides", file=sys.stderr)
        return 1
    print("check-skill-listing: OK — every model-facing skill keeps its description on a fresh 200k install")
    return 0


# ─── Real listing from a transcript ───
# Claude Code writes the listing it sends into the session transcript as an
# attachment record (read from 2.1.283 and 2.1.331 transcripts, 2026-12-08):
#   {"type": "attachment", "isSidechain": false, "version": "2.1.331",
#    "attachment": {"type": "skill_listing", "isInitial": true, "skillCount": N,
#                   "names": [...], "digests": [...], "content": "- a: …\n- b"}}
# A later record with "isInitial": false carries only skills added mid-session.
# `digests` is absent on 2.1.283; `names` is present on both.

LISTING_TYPE = "skill_listing"
LATEST = "latest"
MAX_TRANSCRIPTS = 200        # newest main-thread transcripts searched for a listing


def default_projects_dirs() -> list[Path]:
    """Where Claude Code keeps transcripts: $CLAUDE_CONFIG_DIR, ~/.claude, and
    each ~/.claude-profiles/<name> config dir, deduplicated."""
    home = Path.home()
    cands = []
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        cands.append(Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects")
    cands.append(home / ".claude" / "projects")
    cands.extend(sorted((home / ".claude-profiles").glob("*/projects")))
    seen, out = set(), []
    for c in cands:
        key = os.path.realpath(c)
        if c.is_dir() and key not in seen:
            seen.add(key)
            out.append(c)
    return out


def newest_transcripts(projects_dirs: list[Path], limit: int = MAX_TRANSCRIPTS) -> list[Path]:
    """Main-thread transcripts (<projects>/<slug>/<session>.jsonl), newest first.
    Subagent transcripts live one level deeper and are not the listing a session got."""
    found = []
    for root in projects_dirs:
        for path in root.glob("*/*.jsonl"):
            try:
                found.append((path.stat().st_mtime, str(path), path))
            except OSError:
                continue
    found.sort(reverse=True)
    return [p for _, _, p in found[:limit]]


def _find_entry(content: str, prefix: str, pos: int) -> int:
    """Offset of the line `prefix` starts at or after pos, where the name ends at
    `: `, ` (` (a display alias: `- ship-local (ship): …` on 2.1.331), a newline
    or the end, so `- ads` never matches `- ads-amazon`; -1 if none."""
    at = pos
    while True:
        if at == 0 and content.startswith(prefix):
            cand = 0
        else:
            hit = content.find("\n" + prefix, at)
            if hit < 0:
                return -1
            cand = hit + 1
        end = cand + len(prefix)
        if end == len(content) or content[end] == "\n" or content.startswith((": ", " ("), end):
            return cand
        at = cand + 1


def _entry_starts(content: str, names: list[str]) -> list[int] | None:
    """Offset of each `- <name>` entry, in order; None when one is not found."""
    starts, pos = [], 0
    for name in names:
        at = _find_entry(content, f"- {name}", pos)
        if at < 0:
            return None
        starts.append(at)
        pos = at + len(name) + 2
    return starts


def parse_entries(content: str, names: list | None) -> list[tuple[str, str]]:
    """Split a listing into (name, entry text). Entries are joined by one newline,
    and a description may itself span lines, so the names the record carries
    locate the entries; without them, lines that look like `- name: ` do."""
    if isinstance(names, list) and names and all(isinstance(n, str) for n in names):
        starts = _entry_starts(content, names)
        if starts is not None:
            ends = [s - 1 for s in starts[1:]] + [len(content)]
            return [(n, content[a:b]) for n, a, b in zip(names, starts, ends)]
    marks = [(m.start(), m.group(1)) for m in re.finditer(r"^- (\S+?)(?=: | \(|$)", content, re.M)]
    ends = [s - 1 for s, _ in marks[1:]] + [len(content)]
    return [(n, content[s:e]) for (s, n), e in zip(marks, ends)]


def is_name_only(name: str, text: str) -> bool:
    """`- name`, or `- name (alias)` — an entry that carries no description."""
    return text == f"- {name}" or re.fullmatch(rf"- {re.escape(name)} \([^)\n]*\)", text) is not None


def read_listing(path: Path) -> dict | None:
    """The last initial listing in a transcript plus the additions after it."""
    current = None
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return None
    with handle:
        for line in handle:
            if LISTING_TYPE not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            att = rec.get("attachment") if isinstance(rec, dict) else None
            if not isinstance(att, dict) or att.get("type") != LISTING_TYPE or rec.get("isSidechain"):
                continue
            content = att.get("content")
            if not isinstance(content, str):
                continue
            entries = parse_entries(content, att.get("names"))
            if att.get("isInitial", True) is not False or current is None:
                current = {"path": str(path), "version": rec.get("version"),
                           "timestamp": rec.get("timestamp"), "initial_chars": len(content),
                           "added_chars": 0, "additions": 0, "entries": entries}
            else:
                current["entries"] = current["entries"] + entries
                current["added_chars"] += len(content)
                current["additions"] += 1
    return current


def find_listing(projects_dirs: list[Path]) -> tuple[dict | None, int]:
    searched = 0
    for path in newest_transcripts(projects_dirs):
        searched += 1
        listing = read_listing(path)
        if listing and listing["entries"]:
            return listing, searched
    return None, searched


def analyse_listing(listing: dict, clade_names: set[str], overrides: dict[str, str],
                    fraction: float, reserved: int = RESERVED_CHARS) -> dict:
    groups: dict[str, dict[str, Any]] = {g: {"entries": 0, "chars": 0, "name_only": []}
                                         for g in ("clade", "plugin", "other")}
    truncated, dropped_clade, listed = [], [], set()
    for name, text in listing["entries"]:
        group = "clade" if name in clade_names else ("plugin" if ":" in name else "other")
        listed.add(name)
        g = groups[group]
        g["entries"] += 1
        g["chars"] += len(text)
        if is_name_only(name, text):
            g["name_only"].append(name)
            if group == "clade" and overrides.get(name) != "name-only":
                dropped_clade.append(name)
        elif text.endswith("…"):
            truncated.append(name)
    total = listing["initial_chars"] + listing["added_chars"]
    non_clade = total - groups["clade"]["chars"]
    budgets = []
    for label, window, bpt in SCENARIOS:
        b = budget_chars(window, bpt, fraction)
        budgets.append({"scenario": label, "budget": b, "fits": total <= b, "over_by": max(0, total - b)})
    missing = sorted(n for n in clade_names - listed if overrides.get(n) != "off")
    return {"path": listing["path"], "version": listing["version"], "timestamp": listing["timestamp"],
            "entries": len(listing["entries"]), "chars": total, "additions": listing["additions"],
            "groups": groups, "non_clade_chars": non_clade, "reserved": reserved,
            "beyond_reserve": non_clade - reserved, "fraction": fraction, "budgets": budgets,
            "dropped_clade": sorted(dropped_clade), "truncated": sorted(truncated),
            "clade_not_listed": missing}


def run_transcript(target: str, projects_dirs: list[Path], skills_dir: Path, overrides_path: Path | None,
                   reserved: int, fraction_override: float | None, as_json: bool) -> int:
    if target == LATEST:
        listing, searched = find_listing(projects_dirs)
        where = (f"the {searched} newest transcript(s) under " + ", ".join(str(d) for d in projects_dirs)
                 if projects_dirs else "")
    else:
        listing, where = read_listing(Path(target)), target
    if not listing or not listing["entries"]:
        msg = f"check-skill-listing --transcript: NOT MEASURED — no {LISTING_TYPE} attachment in {where or 'no projects directory'}"
        print(json.dumps({"ok": None, "verdict": "not-measured", "searched": where}) if as_json else msg)
        return 2
    overrides, fraction = load_overrides(overrides_path)
    if fraction_override is not None:
        fraction = fraction_override
    clade_names = {s["name"] for s in sf.iter_skills(skills_dir)}
    rep = analyse_listing(listing, clade_names, overrides, fraction, reserved)
    ok = not rep["dropped_clade"]
    if as_json:
        print(json.dumps({"ok": ok, **rep}, indent=2, ensure_ascii=False))
        return 0 if ok else 1
    print(f"check-skill-listing --transcript: {rep['path']} (Claude Code {rep['version']}, {rep['timestamp']})")
    extra = f", {rep['additions']} later addition(s)" if rep["additions"] else ""
    print(f"  real listing: {rep['entries']} entries, {rep['chars']:,} chars{extra}")
    for key, label in (("clade", "Clade"), ("plugin", "plugin (name:skill)"), ("other", "other (built-in, non-Clade user skills)")):
        g = rep["groups"][key]
        print(f"    {label}: {g['entries']} entries, {g['chars']:,} chars, {len(g['name_only'])} name-only")
    print(f"  the gate charges every non-Clade skill a flat {rep['reserved']:,} chars together; this listing spent "
          f"{rep['non_clade_chars']:,} ({rep['beyond_reserve']:+,})")
    for b in rep["budgets"]:
        verdict = "fits" if b["fits"] else f"OVER by {b['over_by']:,} — descriptions would drop by usage score"
        print(f"  {b['scenario']} at fraction {rep['fraction']}: budget {b['budget']:,} → {verdict}")
    if rep["truncated"]:
        print(f"  truncated at the {DESC_CAP}-char cap: " + ", ".join(rep["truncated"]))
    if rep["clade_not_listed"]:
        print(f"  Clade skills not in this listing ({len(rep['clade_not_listed'])}): "
              + ", ".join(rep["clade_not_listed"][:12]) + (" …" if len(rep["clade_not_listed"]) > 12 else ""))
    if not ok:
        print("check-skill-listing --transcript: FAIL — Clade skill(s) arrived name-only without a name-only "
              "override, so their descriptions were dropped: " + ", ".join(rep["dropped_clade"]), file=sys.stderr)
        return 1
    print("check-skill-listing --transcript: OK — every Clade skill in this listing kept its description "
          "unless an override made it name-only")
    return 0


# ─── Self-test: one positive and one negative control per property ───


def _write_skill(root: Path, name: str, desc: str, wtu: str = "") -> None:
    d = root / name
    d.mkdir(parents=True)
    fm = f"---\nname: {name}\ndescription: {desc}\n" + (f'when_to_use: "{wtu}"\n' if wtu else "") + "---\nbody\n"
    (d / "SKILL.md").write_text(fm, encoding="utf-8")


def _listing_record(names: list[str], content: str, initial: bool = True, sidechain: bool = False) -> str:
    return json.dumps({"type": "attachment", "isSidechain": sidechain, "version": "9.9.9",
                       "timestamp": "2026-12-08T00:00:00Z",
                       "attachment": {"type": LISTING_TYPE, "isInitial": initial, "skillCount": len(names),
                                      "names": names, "content": content}}) + "\n"


def _transcript_main(argv: list[str]) -> tuple[int, dict]:
    """Drive --transcript through main(), the entry point the CLI uses."""
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(argv + ["--json"])
    try:
        return code, json.loads(out.getvalue())
    except ValueError:
        return code, {}


def _self_test_transcript(tmp: Path, skills_root: Path) -> list[str]:
    failures: list[str] = []

    def check(cond: bool, what: str) -> None:
        (failures.append(what) if not cond else None)

    ovr = tmp / "overrides.json"
    ovr.write_text(json.dumps({"skillListingBudgetFraction": 0.01,
                               "skillOverrides": {"beta": "name-only", "gamma": "off"}}), encoding="utf-8")
    base = ["--skills", str(skills_root), "--overrides", str(ovr)]
    # 9. entries are located by the names the record carries: a name that prefixes
    #    another (`a` / `a-b`), a display alias, and a description spanning lines —
    #    one of them shaped like an entry whose name a later name prefixes — all split right
    names = ["alpha", "alpha-two", "stripe:pay", "ship-local", "beta"]
    content = ("- alpha: first\n- alpha-two: line one\n- stripe:payments: y\n- stripe:pay: pays\n"
               "- ship-local (ship): aliased\n- beta")
    entries = parse_entries(content, names)
    check([n for n, _ in entries] == names and entries[1][1] == "- alpha-two: line one\n- stripe:payments: y"
          and sum(len(t) for _, t in entries) + len(entries) - 1 == len(content), "entries split by record names")
    check([n for n, _ in parse_entries("- alpha: a\n- stripe:pay: b\n- s (t): c", None)] == ["alpha", "stripe:pay", "s"],
          "entries split without names")
    check(is_name_only("s", "- s (t)") and is_name_only("s", "- s") and not is_name_only("s", "- s (t): c"),
          "an aliased bare name is name-only")
    proj = tmp / "projects" / "-repo"
    proj.mkdir(parents=True)
    # 10. the last initial listing wins, later additions append, sidechain and junk lines are ignored
    t1 = proj / "s1.jsonl"
    t1.write_text("not json skill_listing\n"
                  + _listing_record(["zeta"], "- zeta: stale")
                  + _listing_record(names, content)
                  + _listing_record(["omega"], "- omega: sidechain", sidechain=True)
                  + _listing_record(["late:one"], "- late:one: added", initial=False), encoding="utf-8")
    code, rep = _transcript_main(["--transcript", str(t1)] + base)
    check(code == 0 and rep.get("entries") == 6 and rep.get("additions") == 1
          and rep.get("chars") == len(content) + len("- late:one: added"), "last initial listing plus additions")
    # 11. sources: Clade by configs/skills, plugin by `:`; the override-forced name-only Clade skill is
    #     not a drop, an off one is not missing, a plugin's name-only entry is not a Clade drop
    g = rep.get("groups") or {}
    check(g.get("clade", {}).get("entries") == 2 and g.get("plugin", {}).get("entries") == 2
          and g.get("other", {}).get("entries") == 2, "entries grouped by source")
    check(rep.get("dropped_clade") == [] and rep.get("clade_not_listed") == [], "override name-only is not a drop")
    check(rep.get("non_clade_chars") == rep.get("chars", 0) - g.get("clade", {}).get("chars", -1),
          "non-Clade chars are what the reserve stands in for")
    # 12. a Clade skill listed name-only WITHOUT an override is a dropped description → exit 1
    t2 = proj / "s2.jsonl"
    t2.write_text(_listing_record(["alpha", "beta", "x:y", "z"], "- alpha\n- beta\n- x:y\n- z: cut…"), encoding="utf-8")
    code, rep = _transcript_main(["--transcript", str(t2)] + base)
    check(code == 1 and rep.get("dropped_clade") == ["alpha"], "dropped Clade description fails")
    check(rep.get("truncated") == ["z"], "an entry ending at the cap's ellipsis is truncated, a bare name is not")
    # 14. fit per budget uses the real listing's size, --fraction and --reserved reach this mode:
    #     at 0.0001 the 200k budget is 80 chars (over) and the 1M budget 300 (fits)
    code, rep = _transcript_main(["--transcript", str(t1), "--fraction", "0.0001", "--reserved", "5"] + base)
    b = rep.get("budgets") or [{}, {}]
    check(rep.get("fraction") == 0.0001 and b[0].get("budget") == 80 and b[0].get("fits") is False
          and b[0].get("over_by") == rep.get("chars", 0) - 80 and b[1].get("budget") == 300 and b[1].get("fits") is True,
          "fit per budget at the fraction under test")
    check(rep.get("beyond_reserve") == rep.get("non_clade_chars", 0) - 5, "--reserved is the reserve compared against")
    # 13. bare --transcript takes the newest main-thread transcript that HAS a listing: a newer one
    #     without a listing, and a newer subagent transcript one level down, are both passed over
    t3 = proj / "s3.jsonl"
    t3.write_text('{"type": "user"}\n', encoding="utf-8")
    sub = proj / "s3" / "subagents"
    sub.mkdir(parents=True)
    (sub / "agent-1.jsonl").write_text(_listing_record(["alpha"], "- alpha"), encoding="utf-8")
    now = time.time()
    for i, path in enumerate((t1, t2, t3, sub / "agent-1.jsonl")):
        os.utime(path, (now + i, now + i))
    code, rep = _transcript_main(["--transcript", "--projects-dir", str(tmp / "projects")] + base)
    check(code == 1 and rep.get("path") == str(t2), "newest transcript with a listing is read")
    empty = tmp / "empty-projects"
    empty.mkdir()
    code, rep = _transcript_main(["--transcript", "--projects-dir", str(empty)] + base)
    check(code == 2 and rep.get("verdict") == "not-measured", "no listing is NOT MEASURED, not a pass")
    return failures


def self_test() -> int:
    failures: list[str] = []

    def check(cond: bool, what: str) -> None:
        (failures.append(what) if not cond else None)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "skills"
        _write_skill(root, "alpha", "a" * 100)
        _write_skill(root, "beta", "b" * 100, "trigger words")
        _write_skill(root, "gamma", "g" * 100)
        skills = sf.iter_skills(root)
        # 1. entry text mirrors the binary: `- name: desc - when_to_use`, cap at 1536
        beta = next(s for s in skills if s["name"] == "beta")
        check(entry_text(beta, False) == "- beta: " + "b" * 100 + " - trigger words", "entry text format")
        long = {"name": "l", "description": "x" * 2000, "when_to_use": ""}
        check(len(entry_text(long, False)) == len("- l: ") + DESC_CAP, "1536-char cap applies")
        check(entry_text(beta, True) == "- beta", "name-only entry is the bare name")
        # 2. budget arithmetic
        check(budget_chars(200_000, 4, 0.01) == 8000, "200k × 4 × 1% = 8000")
        check(budget_chars(1_000_000, 3, 0.05) == 150_000, "1M × 3 × 5% = 150000")
        # 3. everything fits → nothing dropped, nothing forced
        fit = simulate(skills, {}, 100_000, 0, None)
        check(fit["fits"] and not fit["dropped"] and len(fit["kept"]) == 3, "fits when under budget")
        # 4. the reserved bundled block counts against the budget
        total = fit["chars"]
        check(simulate(skills, {}, total + 10, 0, None)["fits"], "fits at exactly the listing size")
        check(not simulate(skills, {}, total + 10, 50, None)["fits"], "reserved chars push it over")
        # 5. over budget, fresh install: alphabetical tie-break keeps alpha, drops the tail
        over = simulate(skills, {}, len("- alpha: " + "a" * 100) + len("- beta") + len("- gamma") + 2 + 5, 0, None)
        check(over["kept"] == ["alpha"] and over["dropped"] == ["beta", "gamma"], "fresh-install greedy fill by name")
        # 6. usage score reorders: a recently used gamma beats never-used alpha
        now = time.time() * 1000
        usage = {"gamma": {"usageCount": 20, "lastUsedAt": now}}
        used = simulate(skills, {}, len("- gamma: " + "g" * 100) + len("- alpha") + len("- beta") + 2 + 5, 0, usage)
        check(used["kept"] == ["gamma"], "usage score ranks a used skill first")
        check(usage_score({"usageCount": 10, "lastUsedAt": now - 7 * 86_400_000}, now) == 5.0, "score halves per 7 days")
        check(usage_score({"usageCount": 10, "lastUsedAt": now - 700 * 86_400_000}, now) == 1.0, "score floors at 0.1×")
        check(usage_score(None, now) == 0.0, "unknown skill scores 0")
        # 7. a name-only override costs only the name and never takes a description slot
        forced = simulate(skills, {"beta": "name-only"}, 100_000, 0, None)
        check(forced["forced"] == ["beta"] and "beta" not in forced["kept"], "name-only override is honoured")
        check(forced["chars"] == fit["chars"] - (len(entry_text(beta, False)) - len("- beta")), "name-only saves the description chars")
        # 8. minimum fraction is the listing + reserved over the window bytes
        check(abs(min_fraction(7000, 1000, 200_000, 4) - 0.01) < 1e-9, "minimum fraction arithmetic")
        failures.extend(_self_test_transcript(Path(tmp), root))

    if failures:
        for f in failures:
            print(f"  ✗ {f}")
        print(f"check-skill-listing --self-test: FAILED ({len(failures)})")
        return 1
    print("check-skill-listing --self-test: PASSED (14 properties, positive and negative controls)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skills", type=Path, default=SKILLS, help="skills directory (default: configs/skills)")
    parser.add_argument("--overrides", type=Path, default=OVERRIDES,
                        help="settings file with skillOverrides / skillListingBudgetFraction")
    parser.add_argument("--no-overrides", action="store_true", help="simulate without any override (stock Claude Code)")
    parser.add_argument("--usage", type=Path, default=None,
                        help="~/.claude.json to also report what this machine's usage history keeps")
    parser.add_argument("--fraction", type=float, default=None, help="override the fraction under test")
    parser.add_argument("--reserved", type=int, default=RESERVED_CHARS,
                        help=f"chars the bundled skills take first (default {RESERVED_CHARS}, measured)")
    parser.add_argument("--transcript", nargs="?", const=LATEST, default=None, metavar="PATH",
                        help="report the real listing from a session transcript's skill_listing "
                             "attachment; alone, the newest transcript that holds one")
    parser.add_argument("--projects-dir", type=Path, action="append", default=None,
                        help="Claude Code projects directory to search with a bare --transcript "
                             "(repeatable; default: $CLAUDE_CONFIG_DIR, ~/.claude, ~/.claude-profiles/*)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    overrides = None if args.no_overrides else args.overrides
    fraction = args.fraction if args.fraction is not None else (DEFAULT_FRACTION if args.no_overrides else None)
    if args.transcript is not None:
        dirs = args.projects_dir if args.projects_dir is not None else default_projects_dirs()
        return run_transcript(args.transcript, dirs, args.skills, overrides, args.reserved, fraction, args.json)
    return run(args.skills, overrides, args.usage, args.reserved, fraction, args.json)


if __name__ == "__main__":
    sys.exit(main())
