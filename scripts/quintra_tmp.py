"""Scratch space for scripts and tests: $TMPDIR when set, else the repo's tmp/.

Never /tmp. Several agent lanes share one box and run the suite at once;
fixed /tmp names collide between them and leak between runs. tmp/ is
gitignored. CI leaves TMPDIR unset, so its scratch lands in the checkout's
tmp/ (#1073).
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tmp_root() -> Path:
    """$TMPDIR, else <repo>/tmp; created if missing."""
    path = Path(os.environ.get("TMPDIR") or ROOT / "tmp")
    path.mkdir(parents=True, exist_ok=True)
    return path


def tmp_path(name: str) -> Path:
    """A named scratch file or directory under tmp_root()."""
    return tmp_root() / name
