"""run_pyboy_suite.sh prints a passing mGBA contract's PASS verdict (#1780).

CI uploads contract logs only when the job fails, so the suite summary is the
only place a green run shows its margin (say, how many of 24 court holds kept
min HP >= 9). This runs the real runner on a throwaway list of three stub
contracts and one stub PyBoy test:

  - a passing .sh contract: its last "] PASS" line is printed;
  - a failing .sh contract: its PASS line is not printed as a verdict;
  - a passing .sh with no PASS line: nothing extra is printed;
  - a passing .py test: its PASS line is not printed (only contracts carry a
    margin, and the PyBoy list has hundreds of tests).

It needs rom/working/quintra.gbc and .noi, as the runner does.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_tmp import tmp_root  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="suite-verdict-", dir=tmp_root()) as d:
        work = Path(d)
        stubs = {
            "stub_contract_ok.sh": 'echo "[stub-ok] run detail"\n'
                                    'echo "[stub-ok] PASS 24 holds: 19 kept >= 9 HP"\n',
            "stub_contract_bad.sh": 'echo "[stub-bad] PASS early line"\n'
                                     'echo "[stub-bad] only 3 of 24 holds" >&2\nexit 1\n',
            "stub_contract_quiet.sh": 'echo "nothing to report"\n',
        }
        for name, body in stubs.items():
            (work / name).write_text("#!/usr/bin/env bash\n" + body)
        py = work / "stub_pyboy_ok.py"
        py.write_text('print("[stub-py] PASS should stay in its log")\n')
        lst = work / "list.txt"
        lst.write_text("".join(f"{work / n}\n" for n in stubs) + f"{py}\n")
        out = work / "out"
        proc = subprocess.run(
            ["bash", str(ROOT / "scripts/run_pyboy_suite.sh"), str(lst), "2"],
            cwd=ROOT, capture_output=True, text=True, timeout=300,
            env={**os.environ, "PYBOY_SUITE_OUT": str(out)},
        )
    text = proc.stdout
    fails = []
    if proc.returncode != 1:
        fails.append(f"runner exit {proc.returncode}, want 1 (one stub fails)")
    if "  [stub-ok] PASS 24 holds: 19 kept >= 9 HP" not in text:
        fails.append("the passing contract's PASS verdict is not in the summary")
    if "[stub-ok] run detail" in text:
        fails.append("a non-verdict line of a passing contract leaked into the summary")
    if "  [stub-bad] PASS" in text:
        fails.append("a failing contract's PASS line was printed as a verdict")
    if "[stub-py] PASS" in text:
        fails.append("a PyBoy test's PASS line was printed (contracts only)")
    if "FAIL stub_contract_bad" not in text:
        fails.append("the failing stub is not listed as a failure")
    if fails:
        print(text)
        print(proc.stderr)
        for f in fails:
            print(f"FAIL {f}")
        return 1
    print("[suite-verdict] PASS a passing contract's verdict is printed; failing, "
          "quiet and PyBoy tests add none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
