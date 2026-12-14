"""Exercise the read-only checker with private-looking local data."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "configs/scripts/rule-evidence.py"
RULE = "- [2026-10-20] cli (constraint-violation): private-example"
EVENT = {"type": "explicit", "timestamp": "2026-10-20T10:00:00Z",
         "prompt": "private-example\u2028next", "project": "tmp"}
OTHER = dict(EVENT, timestamp="2026-10-21T14:00:00Z")


def check(root, *args, status=0):
    before = {p: p.read_bytes() for p in root.iterdir()}
    proc = subprocess.run([sys.executable, "-I", str(SCRIPT), "--rules", "rules",
                           "--history", "events", *args],
                          cwd=root, capture_output=True, text=True, timeout=10)
    assert proc.returncode == status, proc.stderr
    assert "private-example" not in proc.stdout + proc.stderr
    assert proc.stderr == ""
    assert before == {p: p.read_bytes() for p in root.iterdir()}
    return json.loads(proc.stdout)


def review(root, links, status=1):
    (root / "links").write_text(json.dumps(links))
    return check(root, "--links", "links", "--rule-line", "2", status=status)


@pytest.fixture
def sample(tmp_path):
    (tmp_path / "rules").write_text("# rules\n" + RULE + "\n")
    rows = [dict(EVENT, type="probe"), EVENT, OTHER]
    (tmp_path / "events").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    catalog = check(tmp_path, "--catalog")
    assert catalog["rules"] == [{"line": 2, "id": hashlib.sha256(RULE.encode()).hexdigest()}]
    assert [i["line"] for i in catalog["incidents"]] == [2, 3]
    return [{"rule": catalog["rules"][0]["id"], "incident": incident["id"],
             "pr": f"team/repo#{number}"} for number, incident in enumerate(catalog["incidents"], 1)]


def test_reordered_records_and_keys_still_match(tmp_path, sample):
    (tmp_path / "events").write_text(json.dumps(OTHER, sort_keys=True) + "\n" +
                                     json.dumps(EVENT, sort_keys=True))
    result = review(tmp_path, sample, status=0)
    assert result == {"status": "linked", "incidents": 2, "prs": 2}


def test_require_distinct_incidents_and_prs(tmp_path, sample):
    a, b = sample
    assert review(tmp_path, [])["status"] == "insufficient"
    assert review(tmp_path, [a, a])["incidents"] == 1
    assert review(tmp_path, [a, dict(b, pr="TEAM/Repo#1")])["prs"] == 1
    assert review(tmp_path, [a, dict(a, pr=b["pr"])])["status"] == "ambiguous"


def test_no_guess_from_similar_text_or_line_number(tmp_path, sample):
    (tmp_path / "rules").write_text("# rules\n" + RULE + " updated\n")
    assert review(tmp_path, sample)["status"] == "insufficient"
    (tmp_path / "rules").write_text("# rules\n" + RULE + "\n" + RULE + "\n")
    assert review(tmp_path, sample)["status"] == "ambiguous"
    (tmp_path / "rules").write_text("# rules\n# private-example\n")
    assert review(tmp_path, sample)["status"] == "missing"


def test_missing_or_duplicate_source_blocks_even_with_two_links(tmp_path, sample):
    extra = dict(sample[0], incident="0" * 64)
    assert review(tmp_path, sample + [extra])["status"] == "missing"
    with (tmp_path / "events").open("a") as out:
        print(json.dumps(EVENT), file=out)
    assert review(tmp_path, sample)["status"] == "ambiguous"


@pytest.mark.parametrize("bad", [None, {}, {"pr": "a/b#0"}, {"pr": "a/b#01"},
                                 {"pr": "a/b#2\nprivate-example"}, {"incident": "x"}])
def test_invalid_links_are_errors(tmp_path, sample, bad):
    links = sample + [dict(sample[0], **bad) if bad else bad]
    assert review(tmp_path, links, status=2)["status"] == "invalid"


@pytest.mark.parametrize("bad", [b"private-example\xff", b'{"type":"probe","type":"explicit"}',
                                 b'{"type":"explicit"}', b"null", b'{"num": NaN}'])
def test_corrupt_history_or_missing_file(tmp_path, sample, bad):
    (tmp_path / "events").write_bytes(bad)
    assert check(tmp_path, "--catalog", status=2)["status"] == "invalid"
    (tmp_path / "events").unlink()
    assert check(tmp_path, "--catalog", status=2)["status"] == "invalid"
