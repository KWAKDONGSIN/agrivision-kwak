#!/usr/bin/env bash
# 자동 올가미 시험을 새 모래상자에서 돌린다 (작성: 2026-09-30) — 쓰는 법: bash tests/browser/run_paint_magnet.sh [포트=5433] [firefox|chromium]
set -u
T="$(cd "$(dirname "$0")/../.." && pwd)"; PORT=${1:-5433}
case $PORT in 5100|5101|5102|5104|5105|5111) echo "남의 포트"; exit 2;; esac
if ss -ltn | grep -q ":$PORT "; then echo "포트 $PORT 사용 중 — 멈춤"; exit 2; fi
SB=$T/tests/_sandbox/paint_magnet_$PORT; OUT=$T/tests/_out/paint_magnet_$PORT
NODE=/home/kds0206/.local/share/jev-runtime/node_modules/node/bin/node; PY=/home/kds0206/miniconda3/envs/kwak/bin/python
mkdir -p "$OUT"; RC=0
for BR in ${2:-firefox chromium}; do
  rm -rf "$SB"; mkdir -p "$SB/app/logs"
  rsync -a --exclude logs --exclude cache --exclude __pycache__ "$T/app/" "$SB/app/"
  rsync -a "$T/data/" "$SB/data/"; rsync -a --exclude __pycache__ "$T/export/" "$SB/export/"
  (cd "$SB/app" && PORT=$PORT LABELTOOL_DATA_ROOT="$(cat "$T/app/logs/last_data_root")" LABELTOOL_PASSWORD= HOST=127.0.0.1 \
     LABELTOOL_CANON_MANIFEST="$SB/canon_manifest.csv" PYTHONDONTWRITEBYTECODE=1 exec "$PY" -u server.py > logs/server.log 2>&1) &
  SP=$!
  for _ in $(seq 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 0.5; done
  "$NODE" "$T/tests/browser/paint_magnet.mjs" "http://127.0.0.1:$PORT" "$BR" "$OUT" || RC=1
  kill "$SP"; wait "$SP" 2>/dev/null
done
echo "== 끝 (RC=$RC) =="; exit $RC
