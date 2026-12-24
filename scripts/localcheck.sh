#!/bin/sh
# Run a command against a temporary, fresh deployment. Requires an unused localhost port 8000.
set -eu
workdir=$(mktemp -d)
export TWIGGY_DB="$workdir/test.sqlite3"
if curl --noproxy '*' --silent --max-time 1 http://127.0.0.1:8000/ >/dev/null; then
    echo "Port 8000 is occupied. Stop the existing instance before this isolated test." >&2
    exit 1
fi
python3 -m uvicorn twiggy.app:app --port 8000 --log-level warning --no-access-log >"$workdir/server.log" 2>&1 &
pid=$!
cleanup() {
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    cat "$workdir/server.log" >&2
    rm -f "$workdir/server.log" "$TWIGGY_DB" "$TWIGGY_DB-wal" "$TWIGGY_DB-shm"
    rmdir "$workdir" || true
}
trap cleanup EXIT
for i in $(seq 1 120); do
    kill -0 "$pid" 2>/dev/null || exit 1
    if curl --noproxy '*' --silent --fail http://127.0.0.1:8000/health >/dev/null; then
        "$@"
        exit $?
    fi
    sleep .25
done
echo "Server failed to start." >&2
exit 1
