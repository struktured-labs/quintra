#!/usr/bin/env bash
# Build the CI-pinned mgba-headless with tools/mgba/headless-video-buffer.patch
# (#206: Lua emu:screenshot() wrote an empty PNG in stock headless mGBA).
#
#   scripts/build_mgba_headless.sh [PREFIX]
#
# Installs into PREFIX (default tmp/mgba-pinned) without touching a system
# mGBA. Point the harnesses at it with
#   export QUINTRA_MGBA_BIN=$PREFIX/bin/mgba-headless
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PREFIX="${1:-$ROOT/tmp/mgba-pinned}"
COMMIT="$(cat "$ROOT/tools/mgba/pinned-commit")"
SRC="$ROOT/tmp/mgba-source-$COMMIT"

if [ ! -d "$SRC/.git" ]; then
  mkdir -p "$SRC"
  git -C "$SRC" init -q
  git -C "$SRC" fetch -q --depth=1 https://github.com/mgba-emu/mgba.git "$COMMIT"
  git -C "$SRC" checkout -q --detach FETCH_HEAD
fi
test "$(git -C "$SRC" rev-parse HEAD)" = "$COMMIT"
git -C "$SRC" checkout -q -- .
git -C "$SRC" apply "$ROOT/tools/mgba/headless-video-buffer.patch"
cmake -S "$SRC" -B "$SRC/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PREFIX" -DBUILD_HEADLESS=ON -DBUILD_QT=OFF \
  -DBUILD_SDL=OFF -DBUILD_SHARED=OFF -DBUILD_STATIC=ON \
  -DENABLE_SCRIPTING=ON -DUSE_LUA=5.4 -DUSE_DISCORD_RPC=OFF -DSKIP_GIT=ON \
  >"$SRC/cmake.log"
cmake --build "$SRC/build" --parallel "$(nproc)" --target mgba-headless >"$SRC/build.log"
install -D -m 755 "$SRC/build/mgba-headless" "$PREFIX/bin/mgba-headless"
echo "[mgba] built $PREFIX/bin/mgba-headless ($COMMIT + headless-video-buffer.patch)"
echo "[mgba] export QUINTRA_MGBA_BIN=$PREFIX/bin/mgba-headless"
