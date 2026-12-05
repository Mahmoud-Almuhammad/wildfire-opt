"""Committed outputs must not contain absolute local paths (user names, drive letters)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ABSOLUTE = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/](?!/)|[\\/]Users[\\/]|/home/[^/\s\"]+/")
FILES = sorted((ROOT / "results" / "summary").glob("*.json")) + sorted((ROOT / "results" / "summary").glob("*.csv"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_absolute_paths_in_committed_summaries(path):
    text = path.read_text(encoding="utf-8")
    hits = [m.group(0) for m in ABSOLUTE.finditer(text)]
    assert not hits, f"{path.name}: absolute path fragments {hits[:3]}"


def test_pattern_catches_windows_and_posix_paths_but_not_urls():
    assert ABSOLUTE.search(r"C:\Users\someone\x")
    assert ABSOLUTE.search("C:/data/x")
    assert ABSOLUTE.search("/home/someone/x")
    assert not ABSOLUTE.search("https://example.org/a")
    assert not ABSOLUTE.search("data/raw/kaggle")
