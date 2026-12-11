#!/usr/bin/env bash
# Fail fast when an mGBA save-state directory was made from a different ROM.
#
#   scripts/check_mgba_state_rom.sh <state-dir> <rom.gbc>
#
# A save-state replays the cartridge's WRAM, stack and banks exactly as the
# ROM that wrote it laid them out. Resuming one under a rebuilt ROM runs the
# new code from the old ROM's addresses, so a balance contract fails for
# no gameplay reason (#603: boss_relic_collection read red on 03bc6722 and
# passed 2/2 there once `make mgba-state-smoke` was re-run for that ROM).
# make_mgba_states.py records the ROM's SHA-256 in manifest.json; compare it.
set -euo pipefail

DIR="$1"
ROM="$2"
MANIFEST="$DIR/manifest.json"

if [ ! -s "$MANIFEST" ]; then
  echo "[mgba-states] no $MANIFEST; run: make mgba-state-smoke" >&2
  exit 2
fi
want=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["rom_sha256"])' "$MANIFEST")
have=$(sha256sum "$ROM" | cut -d' ' -f1)
if [ "$want" != "$have" ]; then
  echo "[mgba-states] $DIR was made from another ROM (${want:0:12}, this ROM ${have:0:12}); run: make mgba-state-smoke" >&2
  exit 2
fi
