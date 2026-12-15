#!/usr/bin/env bash
# #1088: lupa unit test of the bot's Bomber stand-off. Listed in
# balance_contracts.txt so CI runs it; the ROM argument is unused.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run --quiet --with lupa python scripts/test_bot_bomber_standoff.py
