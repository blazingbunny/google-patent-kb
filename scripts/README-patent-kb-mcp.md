# Patent KB — MCP Server for Claude Code

Semantic search over **727,000 US patents / 24 million vectors**, accessible directly inside Claude Code or the Claude desktop app.

Built on top of a hosted search service. .

---

## What it does

Gives Claude three tools:

| Tool | What it does |
|---|---|
| `patent_search` | Semantic search — find patents by natural language query |
| `get_patent` | Fetch full claims + description for a specific patent number |
| `patent_stats` | Check index size and chunk breakdown |

**Use cases:**
- Prior art research
- Understanding what Google/Microsoft/Apple have patented in a technical area
- Grounding SEO strategy in how search engines actually work (per their patents)
- Technology landscape analysis

---


---

## Usage examples

Once registered, ask Claude naturally:

```
Search the patent KB for Google patents about link spam detection
```

```
Get the full claims for patent US-7509344-B1
```

```
Search for patents about bold text formatting as a ranking signal, filed by Google after 2010
```

### Filters available in `patent_search`

| Filter | Example value | Description |
|---|---|---|
| `query` | `"anchor text manipulation"` | Required. Natural language. |
| `k` | `10` | Number of results (max 50) |
| `chunk_type` | `"claim"` | One of: `claim`, `claims_all`, `description`, `title_abstract` |
| `assignee` | `"Google"` | Partial name match |
| `cpc` | `"G06F16"` | CPC classification code |
| `year_start` | `2010` | Filing year range start |
| `year_end` | `2020` | Filing year range end |

### CPC codes for common SEO topics

| Area | CPC |
|---|---|
| Search / information retrieval | `G06F16` |
| AI / ML | `G06N` |
| Networking / web | `H04L` |
| E-commerce | `G06Q30` |
| NLP | `G06F40` |

---

## How it works

The script runs as a local MCP stdio server. It proxies tool calls to a hosted vector search API at `https://patents.adriandelrosario.live`. The API embeds your query and runs approximate nearest-neighbor search across 24M pre-computed patent chunk vectors.

Cold start on first query: ~10s (model warm-up). Subsequent queries: ~1–2s.

---

## Troubleshooting

**"Unknown tool" error** — restart Claude Code after editing `mcp.json`.

**Timeout on first query** — normal, the embedding model cold-starts. Try again.

**`ModuleNotFoundError: mcp`** — run `pip install mcp httpx`.

**Server unreachable** — the hosted API may be down. Check `https://patents.adriandelrosario.live/stats` in a browser.
