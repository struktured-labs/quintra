#!/usr/bin/env python3
"""No Harkstone hit is unavoidable (#1468; spec §10), on the live ROM.

quintra_harkstone_oracle searches with the emulator: every 4 frames it
replays candidate plans (stand, walks, dodge-dashes, firing throughout) and
keeps one under which the hero loses no HP. Each act (I..IV) is held for
LANDINGS landings:

  - chasing the live stone (the fans, ring, Echo, Ripple, Lance, Choir), and
  - waiting in the next well's footprint (the crush),

the oracle takes no hit, and it met real threats on the way (at least one
crush and one Ripple were dodged). The control plays the same goals with no
search and is hit, so the hazards do reach a hero who does not react.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_harkstone_oracle.py
"""
import quintra_harkstone_oracle as hko
from test_boss_identity import enter_boss

LANDINGS = 8


def audit(bait, blind):
    hko.BAIT[0] = bait
    pb, boss = enter_boss(0, keep_open=True)
    o = hko.Oracle(pb, boss)
    log = []
    for act in range(4):
        hko.run_act(o, act, LANDINGS, log, blind)
    pb.stop(save=False)
    return log


def main():
    report, met = [], {}
    for bait in (False, True):
        name = "bait" if bait else "chase"
        log = audit(bait, False)
        for a in log:
            assert a["landings"] == LANDINGS, f"{name} act {a['act']}: {a['landings']} landings"
            assert a["boss_act"] == a["act"], f"{name}: held act {a['act']} read {a['boss_act']}"
            assert not a["hits"], f"{name} act {a['act']}: the oracle was hit {a['hits']}"
            for k, v in a["threats_avoided"].items():
                met[k] = met.get(k, 0) + v
        control = sum(len(a["hits"]) for a in audit(bait, True))
        assert control > 0, f"{name}: the control was never hit, so the audit proves nothing"
        report.append(f"{name} 0 hits (control {control})")
    assert met.get("crush", 0) and met.get("ripple", 0), f"threats met: {met}"
    print("[harkstone-oracle] PASS no unavoidable hit in Acts I-IV: "
          + "; ".join(report) + f"; dodged {dict(sorted(met.items()))}")


if __name__ == "__main__":
    main()
