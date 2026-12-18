"""Every test `make verify` runs also runs in CI (#1442).

`make verify` is the local gate, but CI does not run it: CI runs its own
steps in .github/workflows/ci.yml, the lists scripts/pyboy_suite.txt and
scripts/balance_contracts.txt, and a few make targets. A test added to
`verify` alone silently never runs in CI; #1442 found fourteen.

This collects the scripts/test_* files named in the recipes of `verify` and
its prerequisite targets, and fails on any that none of CI's paths name:

  * a ci.yml step that names the script;
  * an entry in pyboy_suite.txt or balance_contracts.txt (both run in CI);
  * the recipe of a make target that ci.yml runs (`make check-balance-bot`),
    with its prerequisites.

A CONTROL removes one covered script from CI's set and checks it is reported.

  python3 scripts/test_verify_in_ci.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST = re.compile(r"scripts/(test_[A-Za-z0-9_]+\.(?:py|sh))")
# Not CI contracts on purpose, with the reason. Keep this short.
EXEMPT: dict[str, str] = {}


def make_targets(text: str) -> dict[str, tuple[list[str], str]]:
    """target -> (prerequisites, recipe text) for the Makefile's rules."""
    rules: dict[str, tuple[list[str], str]] = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.-]+):(?!=)(.*)$", line)
        if m:
            cur = m.group(1)
            prereqs = m.group(2).split("#")[0].split()
            rules[cur] = (prereqs, "")
        elif cur and line.startswith("\t"):
            p, r = rules[cur]
            rules[cur] = (p, r + line + "\n")
        elif cur and line.strip() and not line.startswith("#"):
            cur = None
    return rules


def closure(rules, roots: list[str]) -> set[str]:
    """The tests in the recipes of roots and every prerequisite target."""
    seen: set[str] = set()
    todo = list(roots)
    tests: set[str] = set()
    while todo:
        t = todo.pop()
        if t in seen or t not in rules:
            continue
        seen.add(t)
        prereqs, recipe = rules[t]
        tests |= set(TEST.findall(recipe))
        todo.extend(prereqs)
    return tests


def listed(path: Path) -> set[str]:
    out = set()
    for line in path.read_text().splitlines():
        line = line.split("#")[0].strip()
        out |= set(TEST.findall(line))
    return out


def ci_tests(rules) -> set[str]:
    # Comment lines are prose: "the contracts `make verify` runs" is not a
    # step that runs `make verify`.
    ci = "\n".join(l for l in (ROOT / ".github/workflows/ci.yml").read_text()
                   .splitlines() if not l.lstrip().startswith("#"))
    steps = set(TEST.findall(ci))
    lists = listed(ROOT / "scripts/pyboy_suite.txt") | \
        listed(ROOT / "scripts/balance_contracts.txt")
    targets = set()
    for m in re.finditer(r"\bmake\b((?:\s+[A-Za-z][A-Za-z0-9_.-]*)+)", ci):
        targets |= set(m.group(1).split())
    targets &= set(rules)
    return steps | lists | closure(rules, sorted(targets))


def missing(verify: set[str], ci: set[str]) -> list[str]:
    return sorted(t for t in verify - ci if t not in EXEMPT)


def main() -> int:
    rules = make_targets((ROOT / "Makefile").read_text())
    if "verify" not in rules:
        print("[verify-in-ci] FAIL: no verify target in the Makefile")
        return 1
    verify = closure(rules, ["verify"])
    ci = ci_tests(rules)
    gap = missing(verify, ci)
    fails = []
    if len(verify) < 100:
        fails.append(f"parsed only {len(verify)} verify tests (parser broken?)")
    for t in gap:
        fails.append(f"{t} runs in `make verify` but no CI step, list or target runs it")
    # CONTROL: drop one covered script from CI's set; it must be reported.
    probe = sorted(verify & ci)[0]
    if probe not in missing(verify, ci - {probe}):
        fails.append(f"CONTROL: removing {probe} from CI was not reported")
    for f in fails:
        print("  FAIL", f)
    if fails:
        print(f"[verify-in-ci] FAIL {len(fails)}")
    else:
        print(f"[verify-in-ci] PASS: all {len(verify)} verify tests run in CI"
              f" (control: {probe} reported once removed)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
