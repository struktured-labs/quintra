#!/usr/bin/env bash
# tools/github_release.sh creates a missing Release and keeps an existing one,
# against a stub gh. No network and no token.
#
#   tools/test_github_release.sh
#
#   absent   nothing there: one create, --prerelease for a beta only;
#   exists   a lane made it first (beta127 to beta145): no create, exit 0;
#   race     made between the look and the create: the 422 is not a failure;
#   broken   create fails and there is still no Release: exit 1.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
WORK="$(mktemp -d "$QTMP/github-release-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

mkdir "$WORK/bin"
cat > "$WORK/bin/gh" <<'STUB'
#!/usr/bin/env bash
echo "$*" >> "$STUB_DIR/calls"
case "$1 $2" in
  "release view") [ -f "$STUB_DIR/release" ] ;;
  "release create")
    case "$STUB_CASE" in
      absent) touch "$STUB_DIR/release" ;;
      race)   touch "$STUB_DIR/release"
              echo "HTTP 422: Validation Failed; Release.tag_name already exists" >&2; exit 1 ;;
      *)      echo "HTTP 500" >&2; exit 1 ;;
    esac ;;
  *) echo "stub gh: unexpected $*" >&2; exit 2 ;;
esac
STUB
chmod +x "$WORK/bin/gh"

fails=0
check() {  # <case> <tag> <want exit> <want creates> <want prerelease 0|1>
  local dir="$WORK/$1-$2" rc=0 creates pre
  mkdir "$dir"; : > "$dir/calls"
  [ "$1" = exists ] && touch "$dir/release"
  STUB_DIR="$dir" STUB_CASE="$1" PATH="$WORK/bin:$PATH" \
    GITHUB_REPOSITORY=o/r GITHUB_SHA=abc123 \
    "$ROOT/tools/github_release.sh" "$2" >"$dir/out" 2>&1 || rc=$?
  creates=$(grep -c '^release create' "$dir/calls" || true)
  pre=$(grep -c -- '--prerelease' "$dir/calls" || true)
  if [ "$rc $creates $pre" = "$3 $4 $5" ]; then
    echo "ok   $1 $2"
  else
    echo "FAIL $1 $2: exit/creates/prerelease $rc $creates $pre, want $3 $4 $5"
    cat "$dir/out"
    fails=$((fails + 1))
  fi
}

check absent v9.9.9-beta999 0 1 1
check absent v9.9.9         0 1 0
check exists v9.9.9-beta999 0 0 0
check race   v9.9.9-beta999 0 1 1
check broken v9.9.9-beta999 1 1 1
[ "$fails" = 0 ] && echo "github_release: ok"
exit "$((fails > 0))"
