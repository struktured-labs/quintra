#!/usr/bin/env bash
# tools/fetch_butler.sh's retry rule (#1425), against a local stub host.
#
#   tools/test_fetch_butler.sh
#
# The stub answers each request with the next status in its script (a 200
# serves a junk body), and counts requests. Asserts:
#   500 x5, 200   six requests, then the SHA-256 check refuses the body:
#                 an outage longer than curl's own --retry 3 (four tries)
#                 is waited out, not given up on;
#   404           one request and a fail-fast "HTTP 404" (a moved archive);
#   500 x3        exactly QUINTRA_BUTLER_ATTEMPTS (3) requests, then the
#                 "on all 3 attempts" error;
#   429, 200      a rate limit is retried;
#   cut 200, 200  a 200 whose body is cut off is retried (not blamed on the
#                 archive), then the next, whole body reaches the SHA check;
#   000           no answer at all (nothing listening) is retried too.
# No network: everything is on 127.0.0.1, with zero back-off delays.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
WORK="$(mktemp -d "$QTMP/fetch-butler-test.XXXXXX")"
SERVER_PID=""
cleanup() {
  [ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null || true
  rm -rf "$WORK"
}
trap cleanup EXIT

cat > "$WORK/stub.py" <<'PY'
import http.server, sys
codes = sys.argv[1].split()
count_file = sys.argv[2]
n = [0]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        step = codes[min(n[0], len(codes) - 1)]
        n[0] += 1
        open(count_file, "w").write(str(n[0]))
        cut = step == "cut"                 # a 200 that promises more than it sends
        code = 200 if cut else int(step)
        body = b"not a butler archive" if code == 200 else b"error"
        self.send_response(code)
        self.send_header("Content-Length", str(100000 if cut else len(body)))
        self.end_headers()
        self.wfile.write(body)
        if cut:
            self.close_connection = True
    def log_message(self, *a):
        pass
# Port 0: the kernel picks a free one; the ready file tells the test which.
srv = http.server.HTTPServer(("127.0.0.1", 0), H)
open(count_file + ".ready", "w").write(str(srv.server_address[1]))
srv.serve_forever()
PY

fails=0

run_case() {   # name attempts codes expect_requests expect_text
  local name=$1 attempts=$2 codes=$3 want=$4 text=$5 port
  local count="$WORK/$name.count" out="$WORK/$name.out"
  rm -f "$count" "$count.ready"
  python3 "$WORK/stub.py" "$codes" "$count" &
  SERVER_PID=$!
  for _ in $(seq 1 100); do [ -s "$count.ready" ] && break; sleep 0.1; done
  port=$(cat "$count.ready" 2>/dev/null || true)
  if [ -z "$port" ] || ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "[fetch-butler-test] FAIL $name: the stub host did not start" >&2
    fails=$((fails + 1))
    return
  fi
  set +e
  QUINTRA_BUTLER_BROTH="http://127.0.0.1:$port" QUINTRA_BUTLER_ATTEMPTS="$attempts" \
    QUINTRA_BUTLER_DELAYS=0 bash "$ROOT/tools/fetch_butler.sh" "$WORK/$name" >"$out" 2>&1
  local rc=$?
  set -e
  kill "$SERVER_PID" 2>/dev/null || true
  wait "$SERVER_PID" 2>/dev/null || true
  SERVER_PID=""
  local got
  got=$(cat "$count" 2>/dev/null || echo 0)
  if [ "$rc" = 0 ] || [ "$got" != "$want" ] || ! grep -q -- "$text" "$out"; then
    echo "[fetch-butler-test] FAIL $name: rc $rc, $got requests (want $want), output:" >&2
    sed 's/^/    /' "$out" >&2
    fails=$((fails + 1))
  else
    echo "[fetch-butler-test] ok $name: $got requests, '$text'"
  fi
}

run_case outage 6 "500 500 500 500 500 200" 6 "has SHA-256"
run_case moved 3 "404" 1 "(HTTP 404)"
run_case down 3 "500 500 500 500" 3 "on all 3 attempts"
run_case ratelimit 3 "429 200" 2 "has SHA-256"
run_case cutoff 3 "cut 200" 2 "has SHA-256"

# No answer at all: a port nothing listens on gives curl's code 000.
out="$WORK/noanswer.out"
set +e
QUINTRA_BUTLER_BROTH="http://127.0.0.1:1" QUINTRA_BUTLER_ATTEMPTS=2 \
  QUINTRA_BUTLER_DELAYS=0 bash "$ROOT/tools/fetch_butler.sh" "$WORK/noanswer" >"$out" 2>&1
rc=$?
set -e
retries=$(grep -c 'butler download retry' "$out" || true)
if [ "$rc" = 0 ] || [ "$retries" != 1 ] || ! grep -q 'HTTP 000 on all 2 attempts' "$out"; then
  echo "[fetch-butler-test] FAIL noanswer: rc $rc, $retries retries (want 1), output:" >&2
  sed 's/^/    /' "$out" >&2
  fails=$((fails + 1))
else
  echo "[fetch-butler-test] ok noanswer: 1 retry, 'HTTP 000 on all 2 attempts'"
fi

[ "$fails" = 0 ] || { echo "[fetch-butler-test] FAIL ($fails)"; exit 1; }
echo "[fetch-butler-test] PASS"
