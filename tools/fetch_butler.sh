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
#
# #1425: broth.itch.zone answers 500 for minutes at a time. A transient
# failure (5xx, 429, or no answer at all: DNS, connect, timeout) is retried
# with exponential back-off, about 3.5 minutes in all; any other 4xx (a moved
# or removed archive) fails at once, and a SHA-256 mismatch is never retried.
# Caching the zip would hide a moved host, which is what the PR dry run is
# for. QUINTRA_BUTLER_ATTEMPTS / QUINTRA_BUTLER_DELAYS override the schedule
# (tools/test_fetch_butler.sh).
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

moved="If the host moved again, check itch.io/docs/butler/installing.html and update BROTH in tools/fetch_butler.sh (#1142)."
attempts="${QUINTRA_BUTLER_ATTEMPTS:-6}"
read -ra delays <<< "${QUINTRA_BUTLER_DELAYS:-10 20 40 60 60}"
for ((try = 1; ; try++)); do
  rc=0
  code=$(curl -sSL -o "$zip" -w '%{http_code}' --connect-timeout 15 --max-time 120 "$url" 2>"$dir/curl.err") || rc=$?
  [[ "$code" == 200 && "$rc" == 0 ]] && break
  # A 200 whose body was cut off (connection drop, --max-time) is curl's
  # exit code, not the status: retry it, or the SHA check would blame the
  # archive for a dropped connection.
  [[ "$code" == 200 ]] && code="200-cut-off(curl $rc)"
  case "$code" in
    000|200-*|408|429|5??) ;;            # transient: no answer, cut off, timeout, rate limit, server error
    *) fail "could not download butler $BUTLER_VERSION from $url (HTTP $code). $moved" ;;
  esac
  if (( try >= attempts )); then
    err=$(head -n 1 "$dir/curl.err" | head -c 200)
    fail "could not download butler $BUTLER_VERSION from $url: HTTP $code on all $attempts attempts${err:+ ($err)}. $moved"
  fi
  wait_s="${delays[try - 1]:-${delays[-1]}}"
  echo "::warning title=butler download retry::attempt $try/$attempts got HTTP $code from $url; retrying in ${wait_s}s (#1425)"
  sleep "$wait_s"
done
rm -f "$dir/curl.err"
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
