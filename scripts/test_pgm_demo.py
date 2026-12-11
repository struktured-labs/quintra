#!/usr/bin/env python3
"""Contract for the PGM demo kit's scripted route (docs/pgm-demo/)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pgm_demo  # noqa: E402

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "check"]
    sys.exit(pgm_demo.main())
