#!/usr/bin/env python3
"""Shared boss blasts must have a complete warning or fizzle under crowding."""
import hashlib
import json
from pathlib import Path
from test_boss_identity import ROM, PL, EN, addr, authored_fight, enter_boss, put16


def main():
    sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
    script = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = Path('builds')/f'boss-area-warning-{sha[:8]}-{script[:8]}'
    out.mkdir(parents=True,exist_ok=True)
    report = dict(rom_sha256=sha,script_sha256=script,records=[],
        fixture='Fresh entry; half HP, clock 63 (The Unnamer 47: his ring stands 48 ticks, #1872), fixed positions. Unrelated volleys/signatures suppressed. Escape uses held Right. Crowded case fills other slots with long-lived FX.')
    try:
        # Ember (2) left the shared area attack with the Kiln King (#1480):
        # its lava channels and slag bombs are its own warned ground. Stage
        # 4's Frost Wyrm (#1505) has none either (boss_phase.c returns before
        # area_tick; its own icicles and breath replace it). Nor do stage 7's
        # Sun Golem (#1583: meteors and Solar Grid) or stage 8's Blood Hydra
        # (#1659: its blood pools and vents are its floor).
        for stage in (0,8):
            for mode in ('hold','escape','crowded','late-crowded'):
                pb,boss=enter_boss(stage,keep_open=True)
                authored_fight(pb,boss,stage)  # authored HP and area damage (#661)
                record=dict(stage=stage,mode=mode,trace=[])
                report['records'].append(record)
                try:
                    pb.memory[boss+5]=240
                    pb.tick(4)
                    # boss_tick latches max HP into ai_data[6] on its first
                    # update; half of an unlatched 0 is a dead, phase-maxed boss.
                    for _ in range(120):
                        if pb.memory[boss+23]: break
                        pb.memory[boss+5]=240
                        pb.tick()
                    assert pb.memory[boss+23], (stage,'max HP never latched')
                    for i in range(32):
                        e=EN+i*28
                        if e==boss: continue
                        for j in range(28): pb.memory[e+j]=0
                        if mode=='crowded':
                            pb.memory[e]=4
                            pb.memory[e+1]=7
                            pb.memory[e+12]=29
                            pb.memory[e+16]=200
                    put16(pb,PL+9,64); put16(pb,PL+11,72)
                    put16(pb,boss+3,160); put16(pb,boss+7,24)
                    pb.memory[boss+14]=pb.memory[boss+23]//2
                    # Half HP is act 3 of the four-act Hydra/Void (#318).
                    pb.memory[boss+2]=3 if stage in (0,7,8) else 2   # four-act fights (#318, #1445)
                    pb.memory[boss+5]=0
                    start=63 if stage!=8 else 47
                    pb.memory[boss+6]=start
                    pb.memory[PL+2]=pb.memory[PL+1]
                    pb.memory[PL+15]=pb.memory[PL+20]=0
                    hp=pb.memory[PL+2]
                    moved=False
                    warned=False
                    crowded=False
                    pre_damage=hp
                    for frame in range(140):
                        pb.memory[boss+18]=250
                        pb.memory[boss+20]=1
                        # Harkstone's own Act IV (#1445: landings, Name Call)
                        # is unrelated here: with its statue flag down
                        # (gh_statue, reach_queue + 646 + 12) the stage-1
                        # core is a plain, pinnable Colossus.
                        if stage==0: pb.memory[addr('_reach_queue')+646+12]=0
                        # Nor is The Unnamer's Refusal (#1910), which holds him.
                        if stage==8: pb.memory[addr('_rf_state')]=0
                        pb.tick()
                        clock=pb.memory[addr('_boss_phase_clock')]
                        marks=[(pb.memory[EN+i*28+3],pb.memory[EN+i*28+7]) for i in range(32)
                            if pb.memory[EN+i*28]==4 and pb.memory[EN+i*28+1]&1
                            and pb.memory[EN+i*28+12]==127]
                        record['trace'].append([frame,clock,pb.memory[PL+2],pb.memory[PL+9],pb.memory[PL+11],marks])
                        if clock<96: pre_damage=pb.memory[PL+2]
                        if start+3<=clock<96 and len(set(marks))==4:
                            assert set(marks)=={(52,80),(84,80),(68,64),(68,96)}
                            if not warned: pb.screen.image.save(str(out/f'{stage}-{mode}-warning.png'))
                            warned=True
                        if clock>=start+3 and mode=='escape' and not moved:
                            pb.button_press('right'); moved=True
                        if clock>=74 and mode=='late-crowded' and not crowded:
                            for i in range(32):
                                e=EN+i*28
                                if pb.memory[e+1]&1: continue
                                for j in range(28): pb.memory[e+j]=0
                                pb.memory[e]=4
                                pb.memory[e+1]=7
                                pb.memory[e+12]=29
                                pb.memory[e+16]=200
                            crowded=True
                            record['crowding_frame']=frame
                        if clock>=100: break
                    else: raise AssertionError('area clock stalled')
                    pb.screen.image.save(str(out/f'{stage}-{mode}-resolved.png'))
                    assert pre_damage==hp, 'damage before warning completed'
                    if mode!='crowded': assert warned, 'missing four-marker warning'
                    assert pb.memory[PL+2]==(hp-2 if mode=='hold' else hp), (stage,mode,'unexpected area damage',hp,pb.memory[PL+2])
                    if mode=='escape': assert pb.memory[PL+9]>=96, 'held-input escape did not move clear'
                    record['passed']=True
                    print(f'[boss-area-warning] stage={stage} {mode} PASS',flush=True)
                finally: pb.stop(save=False)
        report['passed']=True
    finally: (out/'capture.json').write_text(json.dumps(report))


if __name__=='__main__': main()
