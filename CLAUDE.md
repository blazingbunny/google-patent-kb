# turbovec — Agent instructions

## Thunder Compute SSH — MUST use tnr-sh wrapper

When interacting with any Thunder Compute GPU instance, **do NOT use raw
`ssh tnr-prod <command>`**. Always use the `tnr-sh` wrapper:

```
tnr-sh tnr-prod run <session> <command>   # start a command in screen
tnr-sh tnr-prod tail [session]            # check output
tnr-sh tnr-prod attach [session]          # attach interactively
tnr-sh tnr-prod ls                        # list sessions
tnr-sh tnr-prod kill [session]            # kill a session
```

**Why**: Thunder Compute instances have an intermittent filesystem quirk
where SSH commands that succeed can appear to fail (exit code 255, timeout).
This causes background processes to accumulate as orphan PIDs. Screen
provides persistent sessions with proper lifecycle management.

See `scripts/tnr-sh` and `gotchas.md` for details.

## patent-kb MCP server — SSE, never stdio

The patent-kb MCP server runs as **SSE** on `193.70.33.204`, port 8083.
`~/.claude/mcp.json` connects via URL — do NOT convert it to stdio:

```json
{ "mcpServers": { "patent-kb": { "url": "https://patents.adriandelrosario.live/mcp/sse" } } }
```

Screen session: `patent_kb_mcp` (user `adrian`). Logs: `~/patent_kb/mcp_sse.log`.
Source: `scripts/mcp_patent_search.py` → deployed as `~/patent_kb/mcp_server.py`.

### Backend services (3 screen sessions)

The MCP (`:8083`) is a thin SSE proxy in front of two backends that both
mmap the same index files (shared page cache — not duplicated in RAM):

| Screen           | Port | Serves                                                    |
| ---------------- | ---- | --------------------------------------------------------- |
| `patent_kb_full` | 8082 | search / MMR / get_patent / chain / stats                 |
| `patent_distill` | 8085 | `patent_distill` only                                     |
| `patent_kb_mcp`  | 8083 | SSE MCP, proxies to both                                  |

**Distill port gotcha:** `mcp_server.py` defaults `PATENT_DISTILL_URL` to
`localhost:8084`, but **8084 is squatted by an unrelated root process**
(`kt/mcp_server.py`). So distill runs on **8085** and the MCP must be started
with `PATENT_DISTILL_URL=http://localhost:8085` — otherwise `patent_distill`
404s while every other tool works.

**Bring the stack up (idempotent):** `~/patent_kb/patent_kb_up.sh` — starts any
down service with the right env. Source: `scripts/patent_kb_up.sh`.

**After an MCP restart**, connected clients get orphaned SSE sessions and every
tool returns `-32602` until they reconnect (`/mcp`, or a fresh session).

**Timing:** unfiltered/`cpc=` distill ~2.5s; `assignee=` filter ~7s warm (the
`_allowlist()` `LIKE '%…%'` scan adds ~5s — same cost as query_service, fine).
The **first** call after a (re)start cold-loads the model and can take minutes —
that's startup, not the filter. Deployed `mcp_server.py` is kept in sync with
repo `scripts/mcp_patent_search.py` (StreamableHTTP transport + env-aware URLs).
