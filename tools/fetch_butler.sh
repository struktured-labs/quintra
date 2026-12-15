#!/usr/bin/env bash
# Fetch a pinned, checksum-verified butler (itch.io's uploader) into DIR.
#
#   tools/fetch_butler.sh DIR      # leaves DIR/butler (plus its 7z libraries)
#
# release.yml's itch step runs this, and ci.yml runs it on every PR (fetch,
# verify and `butler -V` only, no push) so a moved host or a changed archive
# fails a PR instead of a release.
#
# #1142: butler's download host moved. broth.itch.ovh stopped resolving and
# the beta108/beta109 itch pushes failed on `curl: (6)`. itch.io documents
# broth.itch.zone (itch.io/docs/butler/installing.html). The version is
# pinned, not LATEST, so the archive's SHA-256 can be pinned too. broth
# publishes no checksum file, and its signature/default is a wharf manifest
# that only butler itself can check. To bump butler: set BUTLER_VERSION,
# download .../<version>/archive/default twice, confirm sha256sum agrees,
# set BUTLER_SHA256, and run this script.
set -euo pipefail

BUTLER_VERSION="15.32.0"
BUTLER_SHA256="2335971394ef6596f95ded0833e85ee28755e13761716ef4c91d6b11f69162f5"
BROTH="${QUINTRA_BUTLER_BROTH:-https://broth.itch.zone}"

dir="${1:?usage: tools/fetch_butler.sh DIR}"
url="$BROTH/butler/linux-amd64/$BUTLER_VERSION/archive/default"
mkdir -p "$dir"
zip="$dir/butler-$BUTLER_VERSION.zip"

fail() {
  echo "::error title=butler download failed::$1" >&2
  echo "fetch_butler: $1" >&2
  exit 1
}

if ! curl -fsSL --retry 3 --retry-delay 5 -o "$zip" "$url"; then
  fail "could not download butler $BUTLER_VERSION from $url. If the host moved again, check itch.io/docs/butler/installing.html and update BROTH in tools/fetch_butler.sh (#1142)."
fi
got=$(sha256sum "$zip" | cut -d' ' -f1)
if [[ "$got" != "$BUTLER_SHA256" ]]; then
  fail "butler $BUTLER_VERSION archive from $url has SHA-256 $got, expected $BUTLER_SHA256. Refusing to run it."
fi
unzip -q -o "$zip" -d "$dir"
chmod +x "$dir/butler"
version=$("$dir/butler" -V 2>&1 | head -1)
if [[ "$version" != "v$BUTLER_VERSION,"* ]]; then
  fail "the verified archive's butler reports '$version', expected v$BUTLER_VERSION."
fi
echo "fetch_butler: $version (sha256 $BUTLER_SHA256) in $dir"
