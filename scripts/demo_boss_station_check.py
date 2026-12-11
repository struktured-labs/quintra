"""Headless: the demo kit's boss stations resume next to a live Colossus.

Run after `make demo-kit`, from the repo root, with PYTHONPATH set to
scripts/quintra_sitecustomize. Exit 0 when QDEMO 3 has a live Crystal
Colossus and every listed station CONTINUEs with the hero alive.
"""
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
from demo_station_check import _boot, _continue, _symbols  # noqa: E402

KIT = Path("builds/quintra-demo-kit")
ROM = KIT / "MiSTer/games/GBC/Quintra Demo"
ok = True
for name in ("QDEMO 3 CRYSTAL BOSS", "QDEMO 8B BLOODMOON BOSS SAURAN EASY",
             "QDEMO 8 BLOODMOON SAURAN EASY"):
    rom = ROM / f"{name}.gbc"
    sram = (KIT / "pristine-saves" / f"{name}.sav").read_bytes()
    sym = _symbols(Path("rom/working/quintra.gbc"))
    pb = _boot(rom, sram)
    try:
        pb.tick(30)
        pb.button_press("b"); pb.tick(4); pb.button_release("b")
        if not _continue(pb, sym):
            print(f"FAIL {name}: no CONTINUE into a room"); ok = False; continue
        en, rs, pl = sym["_entities"], sym["_run_state"], sym["_player"]
        def bosses():
            return [(i, pb.memory[en + i*28 + 14]) for i in range(32)
                    if pb.memory[en + i*28] == 2 and pb.memory[en + i*28 + 1] & 1
                    and (pb.memory[en + i*28 + 17] == 1 or pb.memory[en + i*28 + 20] & 1)]
        b0 = bosses()
        pb.tick(300)
        b1 = bosses()
        info = (f"stage={pb.memory[rs+11]+1} room={pb.memory[rs+1]} "
                f"class={pb.memory[pl]} diff={'easy' if pb.memory[rs+26] else 'normal'} "
                f"hero_hp={pb.memory[pl+2]} colossus(hp)={b0}->{b1}")
        need_boss = name == "QDEMO 3 CRYSTAL BOSS"
        good = (bool(b1) if need_boss else True) and pb.memory[pl+2] > 0
        print(("PASS " if good else "FAIL ") + f"{name}: {info}")
        ok &= good
    finally:
        pb.stop(save=False)
sys.exit(0 if ok else 1)
