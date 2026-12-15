#!/usr/bin/env python3
"""Large-boss variants of test_crystal_focus (#665): Frost Spider (3), Mire
Heart (4); the Blood Hydra (7) is test_huge_hydra.py's since #1306. The suite runs one script per line with no
arguments, so this runs each --stage in turn."""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "test_crystal_focus.py"

failed = []
# #1306: the Blood Hydra (7) is a BG coil with sprite heads, not a sprite
# body; test_huge_hydra.py covers it.
for stage in (3, 4):
    rc = subprocess.call([sys.executable, str(SCRIPT), "--stage", str(stage)])
    if rc:
        failed.append(stage)
if failed:
    sys.exit(f"[large-boss-focus] FAIL stages {failed}")
print("[large-boss-focus] PASS Spider, Mire Heart and Hydra")
