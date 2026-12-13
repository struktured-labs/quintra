#!/usr/bin/env python3
"""Fail when a script or tool hard-codes /tmp (#1073).

Several agent lanes share one box and run the suite at once, so scratch
goes to $TMPDIR when it is set, else to the repo's gitignored tmp/:
  shell   QTMP="${TMPDIR:-$ROOT/tmp}"; mktemp "$QTMP/name.XXXXXX"
  python  from quintra_tmp import tmp_path; tmp_path("name")
  lua     (os.getenv("TMPDIR") or "tmp") .. "/name"
Comments may mention /tmp; code may not.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {Path(__file__).name, "quintra_tmp.py"}
# /tmp as a path start: not a suffix of another path (tmp/, $ROOT/tmp, x/tmp)
TMP = re.compile(r"(?<![\w$)}./])/tmp\b")
COMMENT = {".py": "#", ".sh": "#", ".lua": "--", "": "#"}


def files():
    for top in ("scripts", "tools"):
        for path in sorted((ROOT / top).rglob("*")):
            if "target" in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix in (".py", ".sh", ".lua") and path.name not in SKIP:
                yield path
    yield ROOT / "Makefile"


def scan(path, text):
    mark = COMMENT.get(path.suffix, "#")
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split(mark, 1)[0]
        if TMP.search(code):
            name = path.relative_to(ROOT) if path.is_absolute() else path
            yield f"{name}:{n}: {line.strip()}"


def self_test():
    sh = Path("x.sh")
    bad = ['OUT="$(mktemp /tmp/q.XXXXXX)"', 'D="${TMPDIR:-/tmp}/q"']
    good = ['OUT="$(mktemp "$QTMP/q.XXXXXX")"', 'S="$ROOT/tmp/x"',
            'P=tmp/mgba', '# never /tmp']
    assert all(list(scan(sh, b)) for b in bad), "missed a /tmp"
    assert not any(list(scan(sh, g)) for g in good), "flagged a repo tmp/"
    assert list(scan(Path("x.lua"), 'local O = "/tmp/q"'))
    assert not list(scan(Path("x.lua"), '-- not /tmp'))


def main():
    self_test()
    bad = [hit for path in files()
           for hit in scan(path, path.read_text(errors="replace"))]
    if bad:
        print("[no-tmp] FAIL: hard-coded /tmp (use $TMPDIR or the repo tmp/, "
              "see scripts/quintra_tmp.py):")
        print("\n".join("  " + b for b in bad))
        return 1
    print("[no-tmp] PASS no script or tool hard-codes /tmp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
