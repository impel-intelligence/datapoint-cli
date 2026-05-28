"""Guard against leaking internal vendor/infra/provider names into public files.

This repo is published to PyPI and visible on GitHub. The deny-list below is
base64-encoded on purpose: spelling the terms out in plaintext here would itself
telegraph, in a committed file, exactly what we avoid naming. Decode to inspect:

    python -c "import base64; print(base64.b64decode('<blob>').decode())"

The scan is word-bounded and case-insensitive, and covers committed source and
docs only (not this file, not the gitignored CLAUDE.md).
"""

import base64
import re
from pathlib import Path

import pytest

# Newline-joined deny-list (see module docstring for how to decode).
_ENCODED_DENYLIST = (
    "Y2xhdWRlCmFudGhyb3BpYwpvcGVuYWkKZ3B0CmFudGhyb3BpY19hcGlfa2V5CnBvbGFyCmNlbGVyeQ"
    "pyZWRpcwpwZ2JvdW5jZXIKY2xvdWQgc3FsCmFyZ29jZApna2UKcWEKcHJlcHJvZA=="
)

REPO_ROOT = Path(__file__).resolve().parents[1]

# Committed, user-visible files. Tests and the gitignored CLAUDE.md are excluded.
SCANNED_GLOBS = ["src/**/*.py", "README.md", "pyproject.toml", ".github/workflows/*.yml"]


def _denylist() -> list[str]:
    return [t for t in base64.b64decode(_ENCODED_DENYLIST).decode().splitlines() if t]


def _scanned_files() -> list[Path]:
    files: list[Path] = []
    for pattern in SCANNED_GLOBS:
        files.extend(REPO_ROOT.glob(pattern))
    return sorted(files)


@pytest.mark.parametrize("path", _scanned_files(), ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_no_forbidden_terms(path):
    text = path.read_text(encoding="utf-8")
    hits = [term for term in _denylist() if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE)]
    assert not hits, f"{path.relative_to(REPO_ROOT)} contains forbidden term(s): {hits}"


def test_denylist_decodes():
    # Sanity check that the encoded blob is well-formed and non-trivial.
    terms = _denylist()
    assert len(terms) >= 10
    assert all(terms)
