#!/usr/bin/env python3
"""
turbovec MCP server — patent semantic search
SSE transport (Starlette, port 8083). Connects to patent query service
(port 8082) and distill service (port 8084) via localhost — runs
co-located on the patent KB server (193.70.33.204).

Registered in ~/.claude/mcp.json as:
  {"mcpServers": {"patent-kb": {"url": "https://patents.adriandelrosario.live/mcp/sse"}}}

DO NOT convert this to stdio_server — SSE is intentional.
"""

import json
import asyncio
import httpx
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp import types
from starlette.applications import Starlette
from starlette.routing import Mount, Route
from starlette.requests import Request
import os

ARGUS_URL = "http://localhost:8082"
DISTILL_URL = os.environ.get("PATENT_DISTILL_URL", "http://localhost:8085")
TIMEOUT = 90.0  # first query cold-starts the model (~10s) + vector search + MMR re-encode

TOOL_INDEX_URI = "patent-kb:///tools"
TOOL_INDEX_MD = """\
# Patent KB — MCP Tool Index

727,000 US patents · 24M vectors · base: https://patents.adriandelrosario.live

---

## Tools

### patent_search
**Use when**: precise single-concept lookup.
Example: "find Google patents about anchor text as a ranking signal".
Returns top-k closest-matching chunks. Expect duplicates from the same patent at high k.
Params: `query`*, `k` (10), `assignee`, `chunk_type`, `cpc`, `year_start`, `year_end`

### patent_search_mmr
**Use when**: broad coverage across different patents — surveys, k > 10, multi-company spread.
Example: "what are the different approaches to document quality scoring".
Fetches k×oversample candidates, reranks for diversity. ~20s due to re-encoding.
Params: `query`*, `k` (10), `mmr_lambda` (0.7), `mmr_oversample` (3), + all patent_search filters

### patent_temporal
**Use when**: tracing how a concept evolved across time.
Example: "how did relevance signals change from 2010 to 2025".
Runs same query across N year windows, returns one block per window.
Params: `query`*, `windows` ([[2010,2015],[2016,2020],[2021,2025]]), `k` (5 per window), + filters

### patent_compare
**Use when**: competitive landscape across companies.
Example: "compare Google vs Microsoft vs Adobe on document layout understanding".
Runs same query per assignee in parallel, returns one block per company.
Params: `query`*, `assignees`* (list), `k` (5 per assignee), + filters

### patent_chain
**Use when**: tracing intellectual lineage of a patent.
Example: "what prior art does US-10452978-B2 build on".
Fetches seed patent, extracts citations from description, follows N hops deep.
Params: `patent_number`*, `depth` (2, max 3), `max_per_hop` (3, max 5)

### get_patent
**Use when**: you have a specific patent number and want to deep-read its full claims or technical implementation.
Returns all chunk types (abstract, individual claims, description sections) + metadata (assignee, dates, CPC/IPC, Google Patents link). Capped at 20 chunks.
If you don't have a number yet, use `patent_search` or `patent_search_mmr` first.
Params: `patent_number`* (any format: US-8370282-B1 or US8370282B1)

### patent_distill
**Use when**: patents on the same topic use wildly different words and you want the shared concept independent of terminology. Use instead of patent_search when terminology varies across assignees or filing strategies.
Example: "what single concept connects all these click-signal patents".
Two-pass: (1) fetch `candidate_n` candidates, average their vectors into a centroid; (2) search by centroid vector (no text). Returns `centroid_label` (chunk nearest the centroid — plain-English name for the shared concept) + k patents anchored to it.
`candidate_n` controls centroid stability (larger = more stable but pulls toward the common interpretation). `mmr_lambda` is optional — omit to skip diversity reranking. Results are deduplicated by patent_number (each patent appears at most once).
Params: `query`*, `k` (10), `candidate_n` (30), `mmr_lambda` (optional, 0.7 rec.), `mmr_oversample` (3), + all patent_search filters

### patent_stats
**Use when**: confirming the index is loaded before a research session.
No params.

---

## chunk_type values
| Value | What it searches | Best for |
|---|---|---|
| `title_abstract` | Title + abstract | Broad discovery, fast |
| `claim` | Individual claims | Extracting confirmed signals in legal language |
| `claims_all` | All claims as one block | Full legal scope in one chunk |
| `description` | Description sections | Technical implementation detail |

## Common CPC codes for SEO research
| Code | Domain |
|---|---|
| G06F16 | Information retrieval / search |
| G06N | AI / ML |
| G06F40 | NLP |
| H04L | Networking / web |
| G06Q30 | E-commerce |

---

*Required parameter
"""

app = Server("patent-kb")


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="patent_search",
            description=(
                "Semantic search over 24 million patent vectors (727k patents). "
                "Returns the top-k closest-matching chunks to the query — use for precise, "
                "single-concept lookups: 'find patents about anchor text as a ranking signal', "
                "'what did Google patent about PageRank', or drilling into a specific technical idea. "
                "Expect near-duplicate chunks from the same patent when k is high."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language search query"
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default 10, max 50)",
                        "default": 10
                    },
                    "cpc": {
                        "type": "string",
                        "description": "CPC class filter, e.g. 'G06F' or 'H04L63'"
                    },
                    "assignee": {
                        "type": "string",
                        "description": "Assignee name filter (partial match), e.g. 'Google'"
                    },
                    "chunk_type": {
                        "type": "string",
                        "enum": ["claim", "claims_all", "description", "title_abstract"],
                        "description": "Restrict search to a specific chunk type"
                    },
                    "year_start": {
                        "type": "integer",
                        "description": "Filter patents filed from this year"
                    },
                    "year_end": {
                        "type": "integer",
                        "description": "Filter patents filed up to this year"
                    }
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="get_patent",
            description=(
                "Read the full text of a specific patent you already know by number. "
                "Returns all chunk types — abstract, individual claims, description sections — "
                "plus metadata (assignee, filing/publication dates, CPC/IPC codes, Google Patents link). "
                "Capped at 20 chunks to avoid token flood. "
                "Use when you have a patent number from search results, citation chains, or external "
                "research and want to deep-read its claims or technical implementation. "
                "If you don't have a number yet, use patent_search or patent_search_mmr first. "
                "Accepts any format: 'US-8370282-B1' or 'US8370282B1'."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patent_number": {
                        "type": "string",
                        "description": "Patent publication number in any format"
                    }
                },
                "required": ["patent_number"]
            }
        ),
        types.Tool(
            name="patent_search_mmr",
            description=(
                "Patent search with diversity reranking — guarantees each result comes from a "
                "different patent or angle. Use when the goal is *coverage*: 'what are the different "
                "ways companies have solved X', 'who else besides Google patents Y', 'give me a spread "
                "of approaches to Z'. Also use for k > 10 to avoid getting the same patent repeated. "
                "Slower than patent_search (~20s) due to re-encoding candidates."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language search query"
                    },
                    "k": {
                        "type": "integer",
                        "description": "Number of results to return (default 10)",
                        "default": 10
                    },
                    "mmr_lambda": {
                        "type": "number",
                        "description": "Diversity knob: 0.7=recommended, 1.0=pure relevance, 0.0=pure diversity",
                        "default": 0.7
                    },
                    "mmr_oversample": {
                        "type": "integer",
                        "description": "Candidate pool size = k * oversample (default 3)",
                        "default": 3
                    },
                    "cpc": {
                        "type": "string",
                        "description": "CPC class filter, e.g. 'G06F' or 'H04L63'"
                    },
                    "assignee": {
                        "type": "string",
                        "description": "Assignee name filter (partial match), e.g. 'Google'"
                    },
                    "chunk_type": {
                        "type": "string",
                        "enum": ["claim", "claims_all", "description", "title_abstract"],
                        "description": "Restrict search to a specific chunk type"
                    },
                    "year_start": {"type": "integer"},
                    "year_end": {"type": "integer"}
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="patent_temporal",
            description=(
                "Run the same search across multiple time windows to see how a concept evolved. "
                "Returns one result block per window so you can trace when a technology moved from "
                "research → patent → defensive filing. "
                "Use for: 'how has X changed over time', 'when did Google start patenting Y', "
                "'what is the trajectory of Z across decades'."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "windows": {
                        "type": "array",
                        "description": "List of [year_start, year_end] pairs. Default: [[2010,2015],[2016,2020],[2021,2025]]",
                        "items": {"type": "array", "items": {"type": "integer"}}
                    },
                    "k": {"type": "integer", "default": 5, "description": "Results per window"},
                    "assignee": {"type": "string"},
                    "chunk_type": {"type": "string", "enum": ["claim", "claims_all", "description", "title_abstract"]},
                    "cpc": {"type": "string"}
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="patent_compare",
            description=(
                "Run the same search across multiple assignees in parallel to map competitive territory. "
                "Returns one result block per assignee for side-by-side comparison. "
                "Use for: 'who owns what in X space', 'compare Google vs Microsoft on Y', "
                "'which companies are moving fastest into Z'."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "assignees": {
                        "type": "array",
                        "description": "List of assignee names to compare, e.g. ['Google', 'Microsoft', 'Adobe']",
                        "items": {"type": "string"}
                    },
                    "k": {"type": "integer", "default": 5, "description": "Results per assignee"},
                    "chunk_type": {"type": "string", "enum": ["claim", "claims_all", "description", "title_abstract"]},
                    "year_start": {"type": "integer"},
                    "year_end": {"type": "integer"},
                    "cpc": {"type": "string"}
                },
                "required": ["query", "assignees"]
            }
        ),
        types.Tool(
            name="patent_chain",
            description=(
                "Trace a patent's citation chain — fetches a seed patent, extracts patents it cites "
                "from its description, then fetches those, up to N hops deep. Builds the intellectual "
                "lineage of a technology. Use after finding an interesting patent to understand its "
                "foundational assumptions and prior art. Citations not in the KB are listed but not expanded."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patent_number": {"type": "string", "description": "Seed patent number in any format"},
                    "depth": {"type": "integer", "default": 2, "description": "Hops to follow (max 3)"},
                    "max_per_hop": {"type": "integer", "default": 3, "description": "Max citations to follow per patent"}
                },
                "required": ["patent_number"]
            }
        ),
        types.Tool(
            name="patent_distill",
            description=(
                "Strip away terminology and find the raw shared concept underneath. "
                "Two-pass algorithm: (1) fetch candidate_n chunks matching the query text, average their "
                "embedding vectors into a centroid; (2) search the index using that centroid vector — "
                "no text in the second pass, pure geometry. "
                "Returns two things: centroid_label (the single chunk of text geometrically nearest to "
                "the averaged embedding — a plain-English name for what the candidates share) and the "
                "k patents whose vectors sit closest to that centroid. "
                "candidate_n controls stability: larger pools average out more noise but pull the centroid "
                "toward the most common interpretation (30 is a good default). "
                "mmr_lambda is optional — include it to add diversity reranking to the final results; "
                "omit it to skip MMR entirely. "
                "Results are deduplicated by patent_number so each patent appears at most once. "
                "Use instead of patent_search when: patents on the same topic use wildly different words, "
                "you suspect multiple filing strategies for one underlying idea, or you want to find the "
                "semantic core independent of how any specific assignee worded their claims."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Starting concept to search for"},
                    "k": {"type": "integer", "default": 10, "description": "Final results to return"},
                    "candidate_n": {
                        "type": "integer",
                        "default": 30,
                        "description": "Candidates to pool and average into the centroid (larger = more stable centroid)"
                    },
                    "mmr_lambda": {
                        "type": "number",
                        "description": "Add diversity to centroid results: 0.7=recommended, 1.0=pure relevance, 0.0=pure diversity. Omit to skip MMR.",
                        "default": 0.7
                    },
                    "mmr_oversample": {
                        "type": "integer",
                        "description": "Candidate pool for MMR = k * oversample (default 3)",
                        "default": 3
                    },
                    "assignee": {"type": "string"},
                    "chunk_type": {
                        "type": "string",
                        "enum": ["claim", "claims_all", "description", "title_abstract"]
                    },
                    "year_start": {"type": "integer"},
                    "year_end": {"type": "integer"},
                    "cpc": {"type": "string"}
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="patent_stats",
            description="Get patent index statistics: total vectors, patent count, chunk breakdown by type.",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
    ]


@app.list_resources()
async def list_resources() -> list[types.Resource]:
    return [
        types.Resource(
            uri=TOOL_INDEX_URI,
            name="Patent KB Tool Index",
            description="When-to-use guide and parameter reference for all patent-kb MCP tools.",
            mimeType="text/markdown",
        )
    ]


@app.read_resource()
async def read_resource(uri: str) -> str:
    if str(uri) == TOOL_INDEX_URI:
        return TOOL_INDEX_MD
    raise ValueError(f"Unknown resource: {uri}")


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        if name == "patent_search":
            payload = {
                "query": arguments["query"],
                "k": arguments.get("k", 10),
            }
            for opt in ("cpc", "assignee", "chunk_type", "year_start", "year_end"):
                if arguments.get(opt) is not None:
                    payload[opt] = arguments[opt]

            resp = await client.post(f"{ARGUS_URL}/search", json=payload)
            resp.raise_for_status()
            data = resp.json()

            # Format results for agent consumption
            results = data.get("results", [])
            lines = [
                f"Found {data['total_results']} results for: {data['query']}",
                f"Timing: {data['timing']['total_ms']:.0f}ms\n",
            ]
            for i, r in enumerate(results, 1):
                pn = r["patent_number"]
                url = "https://patents.google.com/patent/" + pn.replace("-", "")
                snippet = (r.get("chunk_text") or "")[:300].replace("\n", " ").strip()
                lines.append(
                    f"{i}. [{r['title']}]({url})\n"
                    f"   Patent: {pn} | Assignee: {r.get('assignee','—')} | "
                    f"Filed: {r.get('filing_date','—')} | Score: {r['similarity']}\n"
                    f"   Type: {r['chunk_type']} | {snippet}\n"
                )
            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "patent_search_mmr":
            payload = {
                "query": arguments["query"],
                "k": arguments.get("k", 10),
                "mmr_lambda": arguments.get("mmr_lambda", 0.7),
                "mmr_oversample": arguments.get("mmr_oversample", 3),
            }
            for opt in ("cpc", "assignee", "chunk_type", "year_start", "year_end"):
                if arguments.get(opt) is not None:
                    payload[opt] = arguments[opt]

            resp = await client.post(f"{ARGUS_URL}/search", json=payload)
            resp.raise_for_status()
            data = resp.json()

            results = data.get("results", [])
            timing = data["timing"]
            lines = [
                f"Found {data['total_results']} diverse results for: {data['query']}",
                f"MMR λ={payload['mmr_lambda']} | oversample={payload['mmr_oversample']}x | "
                f"Timing: embed={timing['embed_ms']:.0f}ms search={timing['search_ms']:.0f}ms "
                f"mmr={timing.get('mmr_ms', 0):.0f}ms total={timing['total_ms']:.0f}ms\n",
            ]
            for i, r in enumerate(results, 1):
                pn = r["patent_number"]
                url = "https://patents.google.com/patent/" + pn.replace("-", "")
                snippet = (r.get("chunk_text") or "")[:300].replace("\n", " ").strip()
                lines.append(
                    f"{i}. [{r['title']}]({url})\n"
                    f"   Patent: {pn} | Assignee: {r.get('assignee','—')} | "
                    f"Filed: {r.get('filing_date','—')} | Score: {r['similarity']}\n"
                    f"   Type: {r['chunk_type']} | {snippet}\n"
                )
            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "patent_temporal":
            query = arguments["query"]
            windows = arguments.get("windows", [[2010, 2015], [2016, 2020], [2021, 2025]])
            k = arguments.get("k", 5)

            async def _search_window(start, end):
                payload = {"query": query, "k": k, "year_start": start, "year_end": end}
                for opt in ("assignee", "chunk_type", "cpc"):
                    if arguments.get(opt):
                        payload[opt] = arguments[opt]
                resp = await client.post(f"{ARGUS_URL}/search", json=payload)
                resp.raise_for_status()
                return start, end, resp.json()

            window_results = await asyncio.gather(*[_search_window(s, e) for s, e in windows])

            lines = [f"Temporal evolution: **{query}**\n"]
            for start, end, data in window_results:
                results = data.get("results", [])
                lines.append(f"## {start}–{end}  ({len(results)} results)")
                if not results:
                    lines.append("  _(no patents in this window)_\n")
                    continue
                for i, r in enumerate(results, 1):
                    pn = r["patent_number"]
                    url = "https://patents.google.com/patent/" + pn.replace("-", "")
                    snippet = (r.get("chunk_text") or "")[:200].replace("\n", " ").strip()
                    lines.append(
                        f"{i}. [{r['title']}]({url})\n"
                        f"   {pn} | {r.get('assignee','—')} | Filed: {r.get('filing_date','—')} | Score: {r['similarity']}\n"
                        f"   {snippet}\n"
                    )
            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "patent_compare":
            query = arguments["query"]
            assignees = arguments["assignees"]
            k = arguments.get("k", 5)

            async def _search_assignee(assignee):
                payload = {"query": query, "k": k, "assignee": assignee}
                for opt in ("chunk_type", "year_start", "year_end", "cpc"):
                    if arguments.get(opt):
                        payload[opt] = arguments[opt]
                resp = await client.post(f"{ARGUS_URL}/search", json=payload)
                resp.raise_for_status()
                return assignee, resp.json()

            assignee_results = await asyncio.gather(*[_search_assignee(a) for a in assignees])

            lines = [f"Competitive comparison: **{query}**\n"]
            for assignee, data in assignee_results:
                results = data.get("results", [])
                lines.append(f"## {assignee}  ({len(results)} results)")
                if not results:
                    lines.append("  _(no patents found)_\n")
                    continue
                for i, r in enumerate(results, 1):
                    pn = r["patent_number"]
                    url = "https://patents.google.com/patent/" + pn.replace("-", "")
                    snippet = (r.get("chunk_text") or "")[:200].replace("\n", " ").strip()
                    lines.append(
                        f"{i}. [{r['title']}]({url})\n"
                        f"   {pn} | Filed: {r.get('filing_date','—')} | Score: {r['similarity']}\n"
                        f"   {snippet}\n"
                    )
            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "patent_chain":
            import re
            PATENT_RE = re.compile(
                r'U\.?S\.?\s*(?:Pat(?:ent)?\.?\s*(?:No\.?)?\s*)?(\d[\d,]{5,9})\s*([A-Z]\d?)',
                re.IGNORECASE,
            )

            seed_pn = arguments["patent_number"]
            depth = min(arguments.get("depth", 2), 3)
            max_per_hop = min(arguments.get("max_per_hop", 3), 5)

            visited = {}  # pn -> node dict or None (in-progress)

            async def _trace(pn, hop):
                if hop > depth or pn in visited:
                    return
                visited[pn] = None  # mark in-progress to prevent cycles
                resp = await client.get(f"{ARGUS_URL}/patent/{pn}")
                if resp.status_code != 200:
                    visited[pn] = {"title": "(not in KB)", "assignee": "—", "filed": "—", "cited": []}
                    return
                data = resp.json()
                patent = data["patent"]
                desc_text = " ".join(
                    c["chunk_text"] for c in data["chunks"] if c["chunk_type"] == "description"
                )
                cited = []
                seen = set()
                for num, kind in PATENT_RE.findall(desc_text):
                    normalized = "US-" + num.replace(",", "") + "-" + kind
                    if normalized not in seen and normalized != pn:
                        seen.add(normalized)
                        cited.append(normalized)
                    if len(cited) >= max_per_hop:
                        break
                visited[pn] = {
                    "title": patent.get("title", "—"),
                    "assignee": patent.get("assignee", "—"),
                    "filed": patent.get("filing_date", "—"),
                    "cited": cited,
                }
                if hop < depth:
                    await asyncio.gather(*[_trace(cpn, hop + 1) for cpn in cited])

            await _trace(seed_pn, 0)

            def _fmt(pn, hop):
                pad = "  " * hop
                node = visited.get(pn)
                if node is None:
                    return [f"{pad}- {pn}"]
                url = "https://patents.google.com/patent/" + pn.replace("-", "")
                out = [f"{pad}- [{node['title']}]({url})"]
                out.append(f"{pad}  {pn} | {node['assignee']} | Filed: {node['filed']}")
                for child in node.get("cited", []):
                    out.extend(_fmt(child, hop + 1))
                return out

            lines = [f"Citation chain from **{seed_pn}** (depth={depth}, max {max_per_hop}/hop)\n"]
            lines.extend(_fmt(seed_pn, 0))
            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "get_patent":
            pn = arguments["patent_number"]
            resp = await client.get(f"{ARGUS_URL}/patent/{pn}")
            resp.raise_for_status()
            data = resp.json()
            patent = data["patent"]
            chunks = data["chunks"]

            lines = [
                f"# {patent['title']}",
                f"**Number:** {patent['patent_number']}",
                f"**Assignee:** {patent.get('assignee','—')}",
                f"**Filed:** {patent.get('filing_date','—')} | **Published:** {patent.get('publication_date','—')}",
                f"**CPC:** {patent.get('cpc_codes','[]')}",
                f"**IPC:** {patent.get('ipc_codes','[]')}",
                f"**Google Patents:** https://patents.google.com/patent/{patent['patent_number'].replace('-','')}",
                f"\n{len(chunks)} chunks:\n",
            ]
            for c in chunks[:20]:  # cap at 20 chunks to avoid token flood
                snippet = (c.get("chunk_text") or "")[:400].replace("\n", " ").strip()
                lines.append(f"[{c['chunk_type']}] {c.get('chunk_label','')} — {snippet}\n")

            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "patent_distill":
            payload = {
                "query": arguments["query"],
                "k": arguments.get("k", 10),
                "candidate_n": arguments.get("candidate_n", 30),
            }
            for opt in ("assignee", "chunk_type", "year_start", "year_end", "cpc", "mmr_lambda", "mmr_oversample"):
                if arguments.get(opt) is not None:
                    payload[opt] = arguments[opt]

            resp = await client.post(f"{DISTILL_URL}/distill", json=payload)
            resp.raise_for_status()
            data = resp.json()

            timing = data.get("timing", {})
            lines = [
                f"Distilled concept from: **{data['query']}**",
                f"Candidate pool: {data['candidate_n']} → centroid → {data['total_results']} results | "
                f"Timing: {timing.get('total_ms', '?'):.0f}ms\n",
                f"**Core signal** (text nearest to centroid):",
                f"> {data['centroid_label']}",
                f"_(from {data['centroid_source_patent']})_\n",
                "**Patents anchored to this centroid:**\n",
            ]
            for i, r in enumerate(data.get("results", []), 1):
                pn = r["patent_number"]
                url = "https://patents.google.com/patent/" + pn.replace("-", "")
                snippet = (r.get("chunk_text") or "")[:200].replace("\n", " ").strip()
                lines.append(
                    f"{i}. [{r['title']}]({url})\n"
                    f"   {pn} | {r.get('assignee','—')} | Filed: {r.get('filing_date','—')} | Score: {r['similarity']}\n"
                    f"   {snippet}\n"
                )
            return [types.TextContent(type="text", text="\n".join(lines))]

        elif name == "patent_stats":
            resp = await client.get(f"{ARGUS_URL}/stats")
            resp.raise_for_status()
            data = resp.json()
            text = (
                f"Patent KB Stats\n"
                f"  Vectors in index: {data['vectors_in_index']:,}\n"
                f"  Total patents: {data['n_patents']:,}\n"
                f"  Total chunks: {data['n_chunks']:,}\n"
                f"  By type: {json.dumps(data.get('chunks_by_type', {}), indent=2)}"
            )
            return [types.TextContent(type="text", text=text)]

        else:
            raise ValueError(f"Unknown tool: {name}")


from contextlib import asynccontextmanager
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

# Legacy SSE transport (kept for backward compat)
sse = SseServerTransport("/mcp/messages/")

# Streamable HTTP transport (MCP 2025-03-26 — required by Claude Code 2.1+)
session_manager = StreamableHTTPSessionManager(app, stateless=True)


async def handle_sse(request: Request):
    async with sse.connect_sse(
        request.scope, request.receive, request._send
    ) as streams:
        await app.run(streams[0], streams[1], app.create_initialization_options())


@asynccontextmanager
async def lifespan(app_):
    async with session_manager.run():
        yield


starlette_app = Starlette(
    lifespan=lifespan,
    routes=[
        Route("/mcp/sse", endpoint=handle_sse),
        Mount("/mcp/messages/", app=sse.handle_post_message),
        Mount("/mcp/", app=session_manager.handle_request),
    ]
)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(starlette_app, host="127.0.0.1", port=8083)
