#!/bin/sh
set -eu
export TWIGGY_DB="$(mktemp -d)/test.sqlite3"
python3 -m uvicorn twiggy.app:app --port 8000 --log-level warning >"$TWIGGY_DB.log" 2>&1 &
pid=$!
cleanup() {
    kill "$pid" 2>/dev/null || true
    cat "$TWIGGY_DB.log" >&2
}
trap cleanup EXIT
for i in $(seq 1 80); do
    if curl --noproxy '*' --silent --fail http://127.0.0.1:8000/health >/dev/null; then break; fi
    sleep .25
done
"$@"
