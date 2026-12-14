"""Exercise the queue and archive through the same CLI a maintainer runs."""
import json
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).resolve().parents[2] / "configs/scripts/todo.py"


def run(root, *args, ok=True):
    proc = subprocess.run([sys.executable, str(SCRIPT), "--json", *args], cwd=root,
                          capture_output=True, text=True, timeout=10)
    assert proc.returncode == (0 if ok else 2), proc.stderr
    return json.loads(proc.stdout) if ok else proc.stderr


def test_archive_preserves_mixed_trees_examples_and_queue_source_lines(tmp_path):
    path = tmp_path / "TODO.md"
    sample = """# TODO — Clade

```md
## Execution queue
- [x] Example
```

## Execution queue
- [x] Closed [note](docs/note.md)
  evidence
- [ ] Next
  details
  - [x] Done child

### Subsection
- [ ] Later
## Backlog
- [x] Held
  - [x] Intermediate
    - [ ] Still open
- [ ] Outside
"""
    path.write_text(sample)
    before = run(tmp_path)
    assert before["open_top_level"] == 3
    assert before["mixed_trees"] == before["archivable"] == 1
    assert path.read_text() == sample and not (tmp_path / "docs").exists()
    result = run(tmp_path, "--archive", "2026-12-13")
    saved = path.read_text()
    assert result["archived"] == 1
    assert [r["text"] for r in result["queue"]] == ["- [ ] Next\n  details\n  - [x] Done child", "- [ ] Later"]
    assert saved.splitlines()[result["queue"][0]["line"]-1] == "- [ ] Next"
    assert "Example" in saved and "[x] Closed" not in saved and "Held" in saved and "Still open" in saved
    dest = tmp_path / "docs/archive/TODO-2026-12-13.md"
    assert "[note](../../docs/note.md)\n  evidence" in dest.read_text()
    assert "Still open" not in dest.read_text()
    assert run(tmp_path, "--archive", "2026-12-13")["archived"] == 0
    assert path.read_text() == saved


def test_archive_refuses_collision_and_duplicate_queue(tmp_path):
    path = tmp_path / "TODO.md"
    sample = "# TODO — Clade\n## Execution queue\n- [x] Closed\n"
    path.write_text(sample)
    dest = tmp_path / "docs/archive/TODO-2026-12-13.md"
    dest.parent.mkdir(parents=True)
    dest.write_text("original")
    run(tmp_path, "--archive", "2026-12-13", ok=False)
    assert path.read_text() == sample and dest.read_text() == "original"
    path.write_text(sample + "## Execution queue\n")
    assert "duplicate" in run(tmp_path, "--archive", "2026-12-14", ok=False)
    assert not (dest.parent / "TODO-2026-12-14.md").exists()


def test_lanes_include_nested_work_without_claiming_it(tmp_path):
    path = tmp_path / "TODO.md"
    path.write_text("""# TODO — Clade
## Execution queue
- [ ] Start here
  - [ ] **Owner** Decide first
## Backlog
- [x] Kept parent
  - [ ] **Evidence** Wait for runs
  ~~~md
  - [ ] Example only
  ~~~
- [ ] Reproduce
  on two hosts
""")
    before = path.read_bytes()
    assert "items" not in run(tmp_path)
    report = run(tmp_path, "--lane", "all")
    assert [(i["line"], i["lane"]) for i in report["items"]] == [
        (3, "queue"), (4, "owner"), (7, "evidence"), (11, "backlog")]
    for item in report["items"]:
        assert run(tmp_path, "--lane", item["lane"])["items"] == [item]
    assert report["items"][-1]["text"] == "- [ ] Reproduce\n  on two hosts"
    assert path.read_bytes() == before
    assert "invalid choice" in run(tmp_path, "--lane", "typo", ok=False)


def test_inventory_includes_unchecked_children_of_plain_lists_and_skips_fences(tmp_path):
    path = tmp_path / "TODO.md"
    path.write_text("""# TODO — Clade
## Execution queue
- Group
  * [ ] Review release notes
    + [ ] **Owner** Approve
## Follow-ups
- [x] Completed
  ```md
  - [ ] example only
  ```
+ [ ] Queue later
""")
    report = run(tmp_path, "--lane", "all")
    assert [(i["line"], i["lane"]) for i in report["items"]] == [
        (4, "queue"), (5, "owner"), (11, "backlog")]
    assert report["mixed_trees"] == 0
    assert report["archivable"] == 1
    moved = run(tmp_path, "--lane", "all", "--archive", "2026-12-14")
    assert [i["text"] for i in moved["items"]] == [i["text"] for i in report["items"]]
    assert moved["items"][-1]["line"] == 9


def test_ambiguous_fence_cannot_archive_open_work(tmp_path):
    path = tmp_path / "TODO.md"
    source = "# TODO — Clade\n- [x] Held\n  ~~~md\n  - [ ] Unclear\n"
    path.write_text(source)
    assert "unclosed" in run(tmp_path, "--archive", "2026-12-14", ok=False)
    assert path.read_text() == source
    assert not (tmp_path / "docs").exists()


def test_archive_moves_fenced_example_as_one_piece(tmp_path):
    path = tmp_path / "TODO.md"
    example = "  ~~~md\n- [x] sample [demo](sample.md)\n- [ ] also a sample\n  ~~~"
    path.write_text(f"# TODO — Clade\n- [x] Finished\n{example}\n- [ ] Next\n")
    result = run(tmp_path, "--lane", "all", "--archive", "2026-12-14")
    assert result["archived"] == 1
    assert [i["text"] for i in result["items"]] == ["- [ ] Next"]
    assert example in (tmp_path / "docs/archive/TODO-2026-12-14.md").read_text()
    assert "sample" not in path.read_text()
