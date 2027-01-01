"""This folder is public: nothing in it may tell of somebody's machine, address, ticket or unpublished repository.

It knows forms, not names. Whoever publishes from a private copy looks for the names on their own side.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FORMS = {
    "a home folder": r"/(?:home|Users)/(?!you\b|name\b)[a-z][\w.-]*",
    "a private address": r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}\b",
    "a private name of a machine": r"\b[\w-]+\.(?:internal|corp|lan|ts\.net)\b",
    "a mail address": r"\b[\w.+-]+@(?!(?:[\w-]+\.)*example\.(?:com|org|net)\b)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b",
    "a ticket": r"\b(?!TASK-|UTF-|SHA-|ISO-|AES-|RFC-|OFL-)[A-Z]{2,6}-\d+\b",
    "a request of a repository": r"(?<![\w&/])#\d{3,5}\b(?![\da-fA-F])|\b(?:PR|pull)[ /]#?\d+",
    "a commit": r"(?<![\w#/-])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{10,40}\b(?!-)",
}
# Put together here, so that this file holds none of them itself.
SAMPLES = {
    "a home folder": ["/home/" + "sam/notes", "/Users/" + "sam"],
    "a private address": ["100." + "100.1.2", "10." + "1.2.3", "192." + "168.1.20"],
    "a private name of a machine": ["http://wiki." + "internal/x", "box.tail1234." + "ts.net"],
    "a mail address": ["sam@" + "shop.test.com"],
    "a ticket": ["see ABC" + "-123"],
    "a request of a repository": ["since #" + "1234", "PR " + "12"],
    "a commit": ["at 1a2b" + "3c4d5e"],
}


def texts():
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".woff2", ".ttf", ".png") and not path.name.startswith("OFL-"):
            yield path, path.read_text(encoding="utf-8")


@pytest.mark.parametrize("form", FORMS)
def test_nothing_private_is_told(form):
    seen = list(texts())
    assert len(seen) > 40  # the folder was read, not another one
    found = [f"{path.relative_to(ROOT)}:{n}: {hit[0]}" for path, text in seen for n, line in enumerate(text.splitlines(), 1)
             for hit in re.finditer(FORMS[form], line)]
    assert not found, "\n".join(found)


def test_the_pictures_hold_only_the_picture():
    """A picture can carry a date, a program, a place or a text beside what one sees."""
    pictures = sorted(ROOT.rglob("*.png"))
    assert len(pictures) >= 2
    for path in pictures:
        data, at, parts = path.read_bytes(), 8, set()
        while at < len(data):
            parts.add(data[at + 4:at + 8])
            at += 12 + int.from_bytes(data[at:at + 4], "big")
        assert parts <= {b"IHDR", b"PLTE", b"tRNS", b"sRGB", b"gAMA", b"pHYs", b"IDAT", b"IEND"}, path


@pytest.mark.parametrize(("form", "text"), [(form, text) for form, all_ in SAMPLES.items() for text in all_])
def test_each_form_is_seen(form, text):
    assert re.search(FORMS[form], text)
