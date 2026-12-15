#!/usr/bin/env bash
# The bot's exact route moves the way the cart does (#1316): a lupa unit test
# of exact_body_goal_step against a room.c-style 2-px mover. Needs no ROM;
# it is listed here because this job is the one that runs .sh contracts.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
exec uv run --quiet --with lupa python "$ROOT/scripts/test_bot_quantum_route.py"
