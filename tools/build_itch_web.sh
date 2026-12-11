#!/usr/bin/env bash
set -euo pipefail

project_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
output_dir="$project_root/builds/itch-web"
version="${QUINTRA_WEB_VERSION:-v0.20.20-beta31}"
if [[ ! "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.-]+)?$ ]]; then
  echo "Invalid web version: $version" >&2
  exit 1
fi
archive="$project_root/builds/quintra-itch-web-$version.zip"
rom="$project_root/rom/working/quintra.gbc"
wasmboy_sha="ef2291b078ca9b51de06052010e4b377a3a3fc1f305d532dde88e7b117e28238"

if [[ ! -f "$rom" ]]; then
  echo "Missing $rom. Build it first: make rom/working/quintra.gbc" >&2
  exit 1
fi
# Hash whatever cartridge this tree just linked. Do not pin a SHA: a stale
# pin refuses every later ROM, including the one CI built in this job.
actual_rom_sha=$(sha256sum "$rom" | cut -d' ' -f1)

actual_wasmboy_sha=$(sha256sum "$project_root/web/itch/vendor/wasmboy-0.8.15.umd.js" | cut -d' ' -f1)
if [[ "$actual_wasmboy_sha" != "$wasmboy_sha" ]]; then
  echo "WasmBoy hash mismatch: expected $wasmboy_sha, got $actual_wasmboy_sha" >&2
  exit 1
fi

case "$output_dir" in
  "$project_root"/builds/itch-web) ;;
  *) echo "Refusing unsafe output directory: $output_dir" >&2; exit 1 ;;
esac

rm -rf "$output_dir"
mkdir -p "$output_dir/emulator" "$output_dir/licenses" "$output_dir/media"

cp "$project_root/web/itch/index.html" "$output_dir/index.html"
cp "$project_root/web/itch/player.css" "$output_dir/emulator/quintra-player.css"
cp "$project_root/web/itch/player.js" "$output_dir/emulator/quintra-player.js"
cp "$project_root/web/itch/vendor/wasmboy-0.8.15.umd.js" "$output_dir/emulator/wasmboy.js"
cp "$project_root/web/itch/vendor/WASMBOY-LICENSE.txt" "$output_dir/licenses/WASMBOY-LICENSE.txt"
cp "$project_root/web/itch/THIRD-PARTY-NOTICES.md" "$output_dir/licenses/THIRD-PARTY-NOTICES.md"
cp "$project_root/LICENSES/GPL-3.0-or-later.txt" "$output_dir/licenses/GPL-3.0-or-later.txt"
cp "$project_root/LICENSES/README.md" "$output_dir/licenses/QUINTRA-LICENSE-MAP.md"
cp "$project_root/THIRD_PARTY_NOTICES.md" "$output_dir/licenses/CARTRIDGE-THIRD-PARTY-NOTICES.md"
cp "$project_root/LICENSES/GBDK-2020-4.5.0-GPLV2-LE.txt" "$output_dir/licenses/GBDK-2020-4.5.0-GPLV2-LE.txt"
cp "$project_root/LICENSES/SDCC-runtime-notice.txt" "$output_dir/licenses/SDCC-runtime-notice.txt"
cp "$project_root/docs/media/itch/quintra-cover-current-630x500.png" "$output_dir/media/cover.png"
cp "$rom" "$output_dir/quintra.gbc"

git_commit=$(git -C "$project_root" rev-parse HEAD)
short_commit="${git_commit:0:8}"

sed -i 's|href="player.css|href="emulator/quintra-player.css|' "$output_dir/index.html"
# Opt-in local play telemetry (?telemetry=1) reads a few WRAM fields. Bake
# their linker addresses into the page so a rebuilt ROM never reads stale ones.
noi="${rom%.gbc}.noi"
telemetry_symbols=""
if [[ -f "$noi" ]]; then
  telemetry_symbols=$(awk '
    $1 == "DEF" && ($2 == "_run_state" || $2 == "_player" || $2 == "_entities" \
      || $2 == "_player_status_kind" || $2 == "_player_status_ticks" \
      || $2 == "_loop_current_screen") { printf "%s%s:%s", sep, substr($2, 2), $3; sep = "," }
  ' "$noi")
fi
sed -i "s|__QUINTRA_WEB_VERSION__|$version|g; s|__QUINTRA_GIT_COMMIT__|$short_commit|g" "$output_dir/index.html"
sed -i "s|__QUINTRA_TELEMETRY_SYMBOLS__|$telemetry_symbols|g" "$output_dir/index.html"

printf '%s  quintra.gbc\n' "$actual_rom_sha" > "$output_dir/quintra.sha256"
source_dirty=false
if [[ -n "$(git -C "$project_root" status --porcelain)" ]]; then
  source_dirty=true
fi
cat > "$output_dir/build.json" <<JSON
{
  "version": "$version",
  "gitCommit": "$git_commit",
  "sourceDirty": $source_dirty,
  "romSha256": "$actual_rom_sha",
  "emulator": "wasmboy-0.8.15-stable-sram+declick+antialias",
  "emulatorCommit": "b41c7fcd07a793fd34ad16499d2baac88f3519ad",
  "emulatorSha256": "$actual_wasmboy_sha",
  "channel": "web"
}
JSON

python3 "$project_root/tools/test_itch_web.py" "$output_dir"
node "$project_root/tools/test_itch_gamepad.mjs" "$output_dir/emulator/quintra-player.js"
node "$project_root/tools/test_itch_gamepad_layouts.mjs" "$output_dir/emulator/quintra-player.js"
node "$project_root/tools/test_itch_pad_calibration.mjs" "$output_dir/emulator/quintra-player.js"

rm -f "$archive"
(cd "$output_dir" && zip -q -9 -r "$archive" .)

file_count=$(find "$output_dir" -type f | wc -l)
size_bytes=$(du -sb "$output_dir" | cut -f1)
largest_file=$(find "$output_dir" -type f -printf '%s %P\n' | sort -nr | head -1)

echo "Built $archive"
echo "Version: $version"
echo "ROM SHA-256: $actual_rom_sha"
echo "Files: $file_count"
echo "Extracted bytes: $size_bytes"
echo "Largest file: $largest_file"
