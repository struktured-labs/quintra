# Quintra browser player

This directory contains the source for Quintra's self-hosted itch.io player.
It forms one browser program with WasmBoy and is licensed under
GPL-3.0-or-later. See `../../LICENSES/GPL-3.0-or-later.txt`.

The vendored browser bundle is built unmodified from Quintra's maintained
WasmBoy fork at commit `b41c7fcd07a793fd34ad16499d2baac88f3519ad`
(struktured-labs/wasmboy#24, on top of #23). The player uses its direct AudioWorklet path
with a 42 ms target, bounded 512-frame blocks, and acknowledgement-based
producer flow control; when the queue is below target the worker shortens the
next frame delay so a stall can refill without lowering pitch. Underruns glide
to silence and resume with a 3 ms declick instead of a hard cut (the cause of
popping on slow devices such as the Tesla browser), and each underrun raises
the queue target up to 100 ms. Its 44.1 kHz context, centered sample decode,
and starvation-only rate guard preserve pitch and avoid low-level crossover
distortion. The fork also includes the Game Boy wave-channel pitch correction,
deterministic startup memory, rendering regression harness, and Quintra's
controller/mobile work. Since #24 its APU downsampler is anti-aliased (each
output period averaged as two half-windows, combined [1,3,3,1]/8): a square
tone's fold-back fell from -13 dB to -32 dB, the "slightly crackly" sound in
the Tesla browser that MiSTer does not have (#70).

Measure pops against a built package in a real browser (headless, no
SharedArrayBuffer; `--rate 48000` forces a 48 kHz context, `--throttle N` uses
CDP CPU throttling in Chromium):

```sh
node tools/measure_web_audio_pops.mjs builds/itch-web --browser chromium --rate 48000 --throttle 6
```

The launch poster is captured from the current cartridge title and omits the
build-number row so a browser-only deploy cannot advertise a stale ROM.
The shell owns tab suspension so a running game resumes after the player
returns, while WasmBoy's unload handler still preserves cartridge RAM.
Battery RAM uses a stable Quintra-only key and an exact 32 KiB payload, so
browser progress survives cartridge revisions while save states remain
revision-specific.

Gate a built package through real Firefox before publishing:

```sh
python3 -m http.server 8765 -d builds/itch-web
DISPLAY=:0 uv run --with selenium python tools/test_itch_firefox.py http://127.0.0.1:8765/ --headed
uv run --with selenium python tools/test_itch_firefox.py http://127.0.0.1:8765/ --duration 3 --portrait --layout-only
uv run --with selenium python tools/test_itch_persistence.py http://127.0.0.1:8765/
uv run --with selenium python tools/test_itch_cross_rom_persistence.py /path/to/previous/package builds/itch-web
```

Use `--firefox-binary PATH` when the system launcher is a wrapper rather than
the browser executable.

Fork source:
https://github.com/struktured-labs/wasmboy/commit/b41c7fcd07a793fd34ad16499d2baac88f3519ad

Build the upload directory and ZIP from the repository root:

```sh
tools/build_itch_web.sh
```

The independently compiled `quintra.gbc` file is cartridge data and retains
the component licensing described in `../../LICENSES/README.md`.

## Opt-in play stats (local only)

Open the page with `?telemetry=1` to record per-run, per-stage play stats
(time, damage, Colossus fights, status effects, deaths) in this browser's
localStorage. The choice is remembered; an **Export stats** button appears and
downloads JSON + CSV. `?telemetry=0` stops recording; `?telemetry=clear` wipes
the stored stats. Nothing is sent anywhere. Symbol addresses are baked in by
`tools/build_itch_web.sh` from the linker map. Checks:
`node tools/test_itch_telemetry.mjs web/itch/player.js` and, against a served
build, `python3 tools/test_itch_telemetry_live.py http://127.0.0.1:8000/`.

## In-car audio probe (`?audiodebug=1`, #70)

Add `?audiodebug=1` to the player URL. After launch, a yellow box at the top
right updates every second:

- `audio path`: `worklet`, or `scheduled (worklet failed)` /
  `scheduled (no AudioWorklet)` when WasmBoy fell back to scheduled
  AudioBuffers. The fallback is the classic source of crackle.
- `ctxN`: each AudioContext's state, sample rate and base/output latency.
- `queue`, `target`, `drift`, `rate`: the worklet's queued audio and its
  pacing correction.
- `underruns` (worklet) and `resyncs` (scheduled path), with the change over
  the last 5 s. Watch these while the crackle happens: if they climb with it,
  frame pacing is starving the output. If they stay flat while it crackles,
  suspect the browser's own output resampler.
- `emu fps` against `display` Hz: the emulator should hold about 60.

Headless check: `node tools/test_itch_audio_debug.mjs builds/itch-web`.
`tools/measure_web_audio_pops.mjs --no-worklet` measures the scheduled
fallback.
