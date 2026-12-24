"""Audit every blog lock, including its transitive pins, without installing it."""

import json
import re
import subprocess
from datetime import date
from pathlib import Path

NOTICE = "CVE-2026-137940"
REVIEW = date(2027, 1, 24)


def package(name, version):
    if not isinstance(name, str) or not isinstance(version, str):
        raise ValueError("invalid package or version")
    return re.sub(r"[-_.]+", "-", name.lower()), version


def pins(lock):
    for line in lock.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "--hash=")):
            continue
        match = re.fullmatch(r"([\w.-]+)==([\w.+!-]+)(?:\s*\\)?", line)
        if not match:
            raise ValueError("expected a pinned requirement")
        yield package(*match.groups())


def audit(lock, today):
    result = subprocess.run(
        ["pip-audit", "--strict", "--disable-pip", "--no-deps", "--progress-spinner=off",
         "--format", "json", "-r", str(lock)],
        stdout=subprocess.PIPE, text=True, timeout=300,
    )
    dependencies = json.loads(result.stdout)["dependencies"]
    if not dependencies or any("skip_reason" in dep for dep in dependencies):
        raise ValueError("empty report or skipped package")
    checked = sorted(package(dep["name"], dep["version"]) for dep in dependencies)
    if checked != sorted(pins(lock)):
        raise ValueError("reported packages do not match the lock")

    found = failed = False
    for dep in dependencies:
        name, version = package(dep["name"], dep["version"])
        if not isinstance(dep["vulns"], list):
            raise ValueError("invalid advisory list")
        for issue in dep["vulns"]:
            found = True
            if (lock.parent.parent.name == "blog-google" and (name, version) == ("pillow", "13.0.0")
                    and NOTICE in [issue["id"], *issue.get("aliases", [])]
                    and issue["fix_versions"] == [] and today < REVIEW):
                print(f"  {name} {version} {NOTICE}: no fix available, review by {REVIEW}")
            else:
                print(f"  {name} {version} {issue['id']}")
                failed = True
    if result.returncode != int(found):
        raise ValueError(f"unexpected pip-audit exit {result.returncode}")
    print(f"  checked {len(checked)} pins")
    return failed


def main(today):
    locks = sorted(Path("configs/skills").glob("blog-*/scripts/requirements.lock"))
    if not locks:
        print("No blog locks found")
        return 1
    failed = False
    for lock in locks:
        print(lock, flush=True)
        try:
            failed |= audit(lock, today)
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as error:
            print(f"  audit failed: {error}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main(date.today()))
