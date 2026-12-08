#!/usr/bin/env bash
# Run sprite-eval (github.com/struktured-labs/sprite-eval, pinned below) on Quintra art.
#
#   scripts/sprite_eval.sh run --subject all --view side --out tmp/sprite_eval/side \
#       --sheet /tmp/quintra-design/sprite-eval-side-<date>.png
#   scripts/sprite_eval.sh check
#
# Exports the current on-cart hero sprites to tmp/sprite_refs first, so the
# references always match the ROM. Needs OPENAI_API_KEY in the environment
# (SPRITE_EVAL_SETENV may name a file to source for it; it is never printed).
set -euo pipefail
cd "$(dirname "$0")/.."
SPRITE_EVAL_REV="${SPRITE_EVAL_REV:-8e0430bdf1c1d1fea9003e25c9e712e0be230779}"   # v0.2.0
CONFIG="${SPRITE_EVAL_CONFIG:-tools/sprite_eval/quintra-hero.yaml}"
export QUINTRA_SPRITE_REFS="$PWD/tmp/sprite_refs"
export SPRITE_EVAL_LANE="${SPRITE_EVAL_LANE:-quintra}"
if [ -n "${SPRITE_EVAL_SETENV:-}" ]; then
  # shellcheck disable=SC1090
  source "$SPRITE_EVAL_SETENV" >/dev/null 2>&1
fi
uv run -q --with pillow python scripts/export_sprite_refs.py "$QUINTRA_SPRITE_REFS" >/dev/null
cmd="${1:-check}"; shift || true
exec uv run -q --with "sprite-eval @ git+ssh://git@github.com/struktured-labs/sprite-eval@${SPRITE_EVAL_REV}" \
  sprite-eval "$cmd" --config "$CONFIG" "$@"
