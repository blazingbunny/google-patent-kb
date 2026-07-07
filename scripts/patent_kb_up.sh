#!/usr/bin/env bash
# patent_kb_up.sh — idempotent launcher for the patent-KB stack on 193.70.33.204.
# Brings up any service that is DOWN; leaves running ones untouched.
# Makes the distill wiring durable so an MCP restart can't silently revert to
# the dead default port (8084 is squatted by an unrelated process).
#
#   query_service  8082  — patent_search / MMR / get_patent / chain / stats
#   distill        8085  — patent_distill  (NOT 8084: that port is taken)
#   mcp_server     8083  — SSE MCP, points at both via env below
#
# ponytail: screen-based to match the existing convention; swap for systemd
#           units if reboot-persistence ever matters.
set -euo pipefail
cd "$HOME/patent_kb"

IDX=data/patent_index.tvim
META=data/patent_meta.db
export PATENT_QUERY_URL=http://localhost:8082
export PATENT_DISTILL_URL=http://localhost:8085   # keep in lockstep with distill's port

up() { ss -ltn 2>/dev/null | grep -q ":$1 "; }   # true if something listens on $port

if up 8082; then echo "query_service  :8082  already up"; else
  echo "starting query_service :8082"
  screen -dmS patent_kb_full bash -lc \
    "exec python3 query_service.py --index $IDX --meta $META --host 0.0.0.0 --port 8082 >> ~/patent_kb/query_8082.log 2>&1"
fi

if up 8085; then echo "distill        :8085  already up"; else
  echo "starting distill :8085"
  screen -dmS patent_distill bash -lc \
    "exec python3 patent_distill_service.py --index $IDX --meta $META --host 127.0.0.1 --port 8085 >> ~/patent_kb/distill_8085.log 2>&1"
fi

if up 8083; then echo "mcp_server     :8083  already up"; else
  echo "starting mcp_server :8083 (PATENT_DISTILL_URL=$PATENT_DISTILL_URL)"
  screen -dmS patent_kb_mcp bash -lc \
    "export PATENT_DISTILL_URL=$PATENT_DISTILL_URL PATENT_QUERY_URL=$PATENT_QUERY_URL; exec python3 mcp_server.py >> ~/patent_kb/mcp_sse.log 2>&1"
fi

echo "--- listening ---"
ss -ltn 2>/dev/null | grep -E ":808[235] " || true
