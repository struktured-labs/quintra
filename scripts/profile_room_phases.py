"""Diagnostic phase timing with an observer-neutrality check on the same ROM."""
import hashlib
import json
import time
from importlib.metadata import version
from pathlib import Path

from test_performance import ROM, NOI, boot_room, make_fixed_crawlers, loop_frames

NAMES = ('_room_tick', '_entity_update_all', '_combat_resolve',
         '_pickup_check_player_collision', '_dungeon_director_update',
         '_room_draw', '_entity_draw_all_world', '_entity_draw_all',
         '_audio_tick', '_input_poll')


def run(observe):
    pb = boot_room()
    events, timeline = [], []
    try:
        make_fixed_crawlers(pb)
        if observe:
            symbols = {line.split()[1]: int(line.split()[2], 16)
                       for line in NOI.splitlines() if line.startswith('DEF ')}
            for name in NAMES:
                address = symbols[name]
                pb.hook_register(address >> 16, address & 65535,
                                 lambda label: events.append([label, pb._cycles()]), name)
        before = loop_frames(pb)
        for frame in range(180):
            pb.tick()
            digest = hashlib.sha256(bytes(pb.memory[0xC000:0xE000]))
            digest.update(pb.screen.image.tobytes())
            timeline.append([frame, loop_frames(pb), digest.hexdigest()])
        return dict(updates=(loop_frames(pb)-before)&65535,
                    timeline=timeline, events=events)
    finally:
        pb.stop(save=False)


started = time.monotonic()
plain, observed = run(False), run(True)
totals = {}
for (name, start), (_, end) in zip(observed['events'], observed['events'][1:]):
    bucket = totals.setdefault(name, dict(cycles=0, intervals=0))
    bucket['cycles'] += end-start
    bucket['intervals'] += 1
sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
script_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
out = Path('builds') / f'room-phases-{sha[:8]}-{script_sha[:8]}'
out.mkdir(parents=True, exist_ok=True)
neutral = plain['timeline'] == observed['timeline']
(out/'capture.json').write_text(json.dumps(dict(
    rom_sha256=sha, script_sha256=script_sha,
    symbols_sha256=hashlib.sha256(NOI.encode()).hexdigest(),
    fixture_sha256=hashlib.sha256(Path(__file__).with_name('test_performance.py').read_bytes()).hexdigest(),
    pyboy_version=version('pyboy'),
    elapsed_s=time.monotonic()-started, observer_neutral=neutral,
    note='Entry-to-next-entry intervals, not exclusive function costs. Initial and terminal partial intervals omitted; raw events retained. Neutrality covers WRAM/video/update timeline, not audio.',
    plain=plain, observed=observed, totals=totals), indent=2))
print(json.dumps(dict(observer_neutral=neutral, updates=plain['updates'], totals=totals), indent=2))
assert neutral, 'hooks changed the native WRAM/video/update timeline'
