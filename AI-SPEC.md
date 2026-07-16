# google-patent-kb — AI Answer Engine & Ecosystem Mapping Specification

## 1. Overview

The existing patent search service (§8 of `SPEC.md`) returns ranked chunk results
for keyword/semantic queries. This spec extends it with **three AI-powered
endpoints** that answer questions, write research reports, and map patent
ecosystems — all grounded in the local turbovec vector index.

The core architectural premise is that **each new analysis capability is a
specialised agent role + a set of prompts**, not new infrastructure. A single
`TurbovecVectorStore` adapter (§6) bridges the existing index with the
GPT Researcher agent framework, and an **agent registry** (§4) dispatches each
endpoint to the appropriate agent role and prompt family.

### 1.1 What this enables

| User question | Endpoint | What happens |
|---|---|---|
| "What patents cover quantum error correction?" | `/ask` | Single-pass: search → LLM answer with citations |
| "How has PageRank prior art evolved from 1998 to 2024?" | `/research` | Agent plans sub-queries, searches multiple time buckets, writes a structured report |
| "Show me the patent ecosystem around transformer attention — who built on whom, what it enabled outside NLP" | `/ecosystem` | Agent discovers anchor patents, maps functional dependencies, groups by application domain, flags cross-CPC influence |
| "What did Google invent between 2015-2020 in search ranking?" | `/research` | Agent searches by assignee + date range, synthesises a report |
| "How are these 5 patents related to each other?" | `/ecosystem` | Agent reads claims of all 5, finds functional commonalities and dependencies |

### 1.2 Relationship to the existing system

```
query_service.py (existing, port 8081)
├── /search, /patent/{id}, /stats, /health    ← existing (§8.2 of SPEC.md)
│
├── /ask                                       ← NEW: this spec, §7.1
│   └── Straight pipe: search → format → LLM → stream
│
└── agent_router.py (NEW, §4)
    │  Agents share: TurbovecVectorStore (§6), LLM config (§5)
    ├── /research                              ← NEW: this spec, §7.2
    └── /ecosystem                             ← NEW: this spec, §7.3
```

### 1.3 Non-goals

- Not a replacement for professional patent analytics tools (IFI CLAIMS, LexisNexis PatentAdvisor).
- Not a real-time patent alerting system.
- Not a full-text citation graph (citations are not ingested — see §9.1).
- Not multi-user: access remains limited to the existing SSH tunnel pattern.
- **No authentication layer** in this phase: API keys, user management, rate
  limiting by identity, and per-user history are out of scope. Auth modules
  will be designed as a separate layer later.
- Not conversational: both `/ask` and `/research` are single-request-response.
  Multi-turn dialogue is a future extension (§10.1).

---

## 2. The Core Problem: Semantic Drift

### 2.1 The challenge

Patent language evolves. A 1998 patent discussing "adaptive connection weight
matrices" and a 2020 patent discussing "transformer attention heads" may describe
functionally equivalent mechanisms. A naive vector search returns low similarity
because the surface vocabulary differs.

```
Terminology evolution over time:
  1998: "adaptive connection weight matrix"  ──┐
  2002: "statistical language model"         ──┤── All functionally related to
  2012: "deep neural network"               ──┤── neural ranking / attention
  2017: "transformer attention layer"       ──┤
  2023: "large language model fine-tuning"  ──┘

Naive vector similarity: 0.3 (drift)
Agent-assisted similarity: identifies functional equivalence across eras
```

### 2.2 How the architecture addresses drift

Three strategies, each suited to a different endpoint:

1. **Chunk-type filtering** (`/ask`): users constrain search to `claim` or
   `description`, which contain the functional language rather than marketing
   terminology.

2. **Agentic synonym discovery** (`/research`): the agent receives a system
   prompt instructing it to:
   - Search the index for the query
   - Read the returned claims to discover historical terminology
   - Re-query using discovered synonyms
   - Cross-reference results across time periods
   - Flag cases where different terms describe equivalent functions

3. **Temporal cohorting** (`/ecosystem`): the agent groups results by
   publication decade, analyses each cohort separately, and then synthesises
   cross-decade relationships. This exposes terminology shifts explicitly
   rather than hiding them in a flat relevance ranking.

---

## 3. Technology Stack

### 3.1 Base dependencies (all already in use or lightweight)

| Dependency | Version | Purpose |
|---|---|---|
| `gpt-researcher` | ≥0.14.7 | Agent framework: planner-executor, LangGraph multi-agent, MCP support |
| `langchain-core` | ≥1.0.0 | `VectorStore` base class for Turbovec adapter |
| `httpx` | — | LLM API calls for `/ask` (already a dependency) |

Dependency rationale: `langchain-core` is a minimal package (~few hundred KB)
containing only base abstractions — not the full `langchain` suite with
hundreds of integrations. It is safe to add alongside turbovec and
sentence-transformers.

### 3.2 LLM backend

The system supports any OpenAI-compatible API. The default is configured for
**DeepSeek** (fast inference, competitive pricing, strong reasoning quality)
via `deepseek-chat` model.

**Default (DeepSeek):**

| Parameter | Value | Notes |
|---|---|---|
| Base URL | `https://api.deepseek.com/v1` | OpenAI-compatible |
| Fast / deep model | `deepseek-chat` | Single model for both quick Q&A and agentic reasoning |

**Alternative providers (config-only change):**

| Provider | Base URL | Notes |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o`, `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | `llama3-70b-8192` |
| Together | `https://api.together.xyz/v1` | `meta-llama/Meta-Llama-3.1-70B` |
| Anthropic | Via `gpt-researcher`'s native support | Not OpenAI-compatible; uses separate config path |

**Configurable via:** `ASK_LLM_BASE_URL`, `ASK_LLM_MODEL`, `ASK_LLM_API_KEY`
environment variables or CLI flags.

**Decision:** DeepSeek is the default. Move to a different provider by changing
three env vars — no code changes. Auth for the API key is handled at the
environment level (`.env`), not by the application layer (deferred — see §1.3).

### 3.3 GPT Researcher integration mode

The project does **not** fork or fork-and-modify the `gpt-researcher` package.
Instead it uses the **public API** (`GPTResearcher` class, `VectorStore`
parameter, `report_source`, agent roles, prompt families). This keeps the
project upgrade-compatible with future GPT Researcher releases.

---

## 4. Agent Registry

### 4.1 Architecture

A single dispatch module (`agent_router.py`) maps endpoint types to agent
configurations:

```python
# agent_router.py — agent registry (conceptual, ~50 lines)
AGENT_REGISTRY = {
    "research": {
        "report_type": "research_report",
        "agent_role":   "Patent Research Analyst",          # tells the LLM who it is
        "prompt_family": "patent_research",                 # custom prompt family
        "mcp_strategy":  "fast",                            # MCP not needed
        "description":   "Deep-dive research report on a patent topic",
    },
    "ecosystem": {
        "report_type": "custom_report",
        "agent_role":   "Patent Ecosystem Analyst",
        "prompt_family": "patent_ecosystem",
        "mcp_strategy":  "fast",
        "description":   "Functional dependency map around an anchor patent or topic",
    },
    "evolution": {
        "report_type": "custom_report",
        "agent_role":   "Patent Evolution Historian",
        "prompt_family": "patent_evolution",
        "mcp_strategy":  "fast",
        "description":   "Terminology evolution and functional equivalence across time",
    },
}
```

Each endpoint handler:

1. Loads the corresponding agent config from the registry.
2. Creates a `GPTResearcher` instance with the config plus the
   `TurbovecVectorStore` adapter.
3. Calls `conduct_research()` to run the agent pipeline.
4. Returns the result (either streamed or as a structured response).

### 4.2 Why a registry, not hardcoded endpoints

- Adding a new analysis type (e.g. "competitive landscape", "prior art strength")
  means adding one entry to the registry and one prompt family — no new routing
  code, no new endpoint wiring.
- Consistent resource control, logging, and error handling across all agent types.
- Easy to expose the registry as a discovery endpoint (`GET /agents`) so the
  SPA can render available analysis modes dynamically.

### 4.3 Prompt families

Each agent role requires a **system prompt** that defines:

| Component | What it teaches the agent |
|---|---|
| **Role definition** | What the agent is and how it should approach the task |
| **Search strategy** | How to use the vector store (re-query with discovered terminology, filter by chunk type, stratify by date) |
| **Citation rules** | Always cite patent numbers. Inline `[#]` format with source list at end |
| **Output structure** | What sections the report should contain |
| **Boundaries** | What the agent should NOT do (e.g. make legal conclusions, fabricate citations) |

These are standard GPT Researcher prompt families. The project ships new prompt
families for each registry entry rather than using GPT Researcher's generic
web-search defaults.

Example (patent_ecosystem prompt — conceptual):

```
You are a Patent Ecosystem Analyst. Your task is to map the functional
relationships around a given patent or topic.

1. Search the patent index for the anchor query.
2. Identify the most relevant anchor patents from the results.
3. For each anchor patent:
   a. Read its claims to understand its core functional mechanism.
   b. Search for semantically similar patents published LATER — these are
      potential descendants or applications.
   c. Search for semantically similar patents published EARLIER — these are
      potential enabling prior art.
   d. Note when a descendant uses DIFFERENT terminology for the same
      functional mechanism — this indicates semantic drift.
4. Group findings into:
   - CORE: the anchor patent(s)
   - ENABLING PRIOR ART: what made the anchor possible
   - DIRECT DESCENDANTS: patents that build on the same mechanism
   - CROSS-DOMAIN APPLICATIONS: same mechanism applied in different CPC classes
   - COMPETITIVE LANDSCAPE: same CPC class, different assignees
5. Highlight cases where terminology changed but function remained equivalent.
6. Cite every patent with its number in inline format [1], [2], etc.
```

---

## 5. Configuration

### 5.1 New environment variables

| Variable | Default | Used by | Purpose |
|---|---|---|---|
| `ASK_LLM_BASE_URL` | `https://api.deepseek.com/v1` | All endpoints | OpenAI-compatible LLM endpoint |
| `ASK_LLM_MODEL` | `deepseek-chat` | All endpoints | Model for all AI endpoints |
| `ASK_LLM_API_KEY` | (required) | All endpoints | API key for the LLM provider |
| `GPTRESEARCH_DIR` | `./gpt_researcher/` | All agent endpoints | Path to GPT Researcher package root (for custom prompt families) |

### 5.2 Argument-parsing additions (query_service.py)

New CLI flags mirroring the env vars:

```
--ask-model          LLM model (default: from env or "deepseek-chat")
--llm-base-url       OpenAI-compatible base URL (default: https://api.deepseek.com/v1)
--llm-api-key        API key (required; can also be set via ASK_LLM_API_KEY env var)
```

The service refuses to start if `ASK_LLM_API_KEY` is not set and no `--llm-api-key`
flag is provided.

---

## 6. TurbovecVectorStore Adapter

### 6.1 Purpose

A LangChain `VectorStore` subclass that wraps the existing `PatentSearchEngine`.
This is the **single integration point** between the turbovec index and GPT
Researcher. Every agent endpoint uses this adapter.

### 6.2 API

```python
class TurbovecVectorStore(VectorStore):
    """LangChain-compatible wrapper around PatentSearchEngine.
    
    Implements async similarity search over the turbovec index,
    returning LangChain Document objects with patent metadata.
    """

    def __init__(
        self,
        engine: PatentSearchEngine,
        chunk_type: Optional[str] = None,
    ):
        """Initialise with a reference to the existing search engine.
        
        Args:
            engine: Initialised PatentSearchEngine instance (owns the
                    turbovec index, embedding model, and SQLite connection).
            chunk_type: Optional filter — restrict to a specific chunk type
                       ("claim", "description", "title_abstract").
        """

    async def asimilarity_search(
        self,
        query: str,
        k: int = 4,
        filter: Optional[dict] = None,
        **kwargs,
    ) -> list[Document]:
        """Search the index and return Document objects.
        
        Args:
            query: Natural language query string.
            k: Number of results (default 4 — GPT Researcher default).
            filter: Optional dict with keys: chunk_type, assignee, cpc,
                   year_start, year_end, patent_number.
        
        Returns:
            List of LangChain Document objects with:
              - page_content: full chunk text
              - metadata.patent_number
              - metadata.title
              - metadata.assignee
              - metadata.publication_date
              - metadata.chunk_type
              - metadata.chunk_label
              - metadata.cpc_codes
              - metadata.similarity
              - metadata.source: "patent/{patent_number}"
        """
```

### 6.3 Implementation details

**No embeddings stored in the wrapper.** The `PatentSearchEngine` already owns
the embedding model (bge-large-en-v1.5) and the turbovec index. The wrapper
simply delegates:

```python
async def asimilarity_search(self, query, k=4, filter=None, **kwargs):
    loop = asyncio.get_event_loop()
    # PatentSearchEngine.search() is synchronous (sentence-transformers + turbovec)
    result = await loop.run_in_executor(
        None, self._engine.search, query, k, filter
    )
    return [Document(page_content=r["chunk_text"], metadata={...}) for r in result["results"]]
```

**Thread safety.** The underlying `sentence-transformers` model and SQLite
connection are already used by the FastAPI search endpoint. Both libraries use
the GIL for their Python-level operations, so thread safety is not a concern
for the synchronous executor path.

### 6.4 Filter passthrough

The `filter` parameter maps directly to the existing `PatentSearchEngine.search()`
filter arguments:

| LangChain filter key | `PatentSearchEngine` parameter |
|---|---|
| `chunk_type` | `chunk_type` |
| `assignee` | `assignee` |
| `cpc` | `cpc` |
| `year_start` / `year_end` | `year_start` / `year_end` |
| `patent_number` | `patent_number` |

This means GPT Researcher's agent sub-queries can include temporal boundaries,
assignee constraints, or CPC filters — and the vector store wrapper will honour
them transparently.

### 6.5 Embedding model reuse

The wrapper does **not** instantiate its own embedding model. It calls
`engine.search()`, which already embeds the query with bge-large-en-v1.5
before searching turbovec. This ensures:

- Single model in memory (no duplication).
- Consistent embedding space between ad-hoc `/search` and agent-driven queries.
- No additional GPU/CPU memory pressure.

---

## 7. API Endpoints

### 7.1 `POST /ask` — Quick Answer Engine

**Purpose:** Perplexity-style question answering over the patent corpus. One
search pass, one LLM call, streamed response with inline citations.

**Request:**

```json
{
  "query": "What patents cover quantum error correction?",
  "k": 10,
  "chunk_type": "claim",
  "cpc": null,
  "assignee": null,
  "year_start": null,
  "year_end": null
}
```

**Response:** `text/event-stream` (SSE)

```
data: {"type": "sources", "sources": [
data:   {"i": 1, "patent_number": "US-20240211660-A1", "title": "...", "chunk_type": "claim"},
data:   {"i": 2, "patent_number": "US-10204351-B2", ...}
data: ]}
data: {"type": "token", "text": "The"}
data: {"type": "token", "text": " key"}
data: {"type": "token", "text": " prior"}
data: {"type": "token", "text": " art"}
data: {"type": "token", "text": " is"}
...
data: {"type": "done"}
```

The SSE protocol gives the SPA real-time display while the LLM generates:

- **`sources` event first** — sent immediately after the vector search completes,
  before the LLM call starts. The UI can render the source list immediately.
- **`token` events** — streamed from the LLM as they arrive.
- **`done` event** — signals completion.

**Flow (conceptual):**

```
/ask request
  │
  ├── 1. PatentSearchEngine.search(query, k, filters) → top-k results
  │
  ├── 2. Build source index + inline citation context
  │     Format: "Source [1]: (US-20240211660-A1, Claim 1) ...\n"
  │             "Source [2]: (US-10204351-B2, Description §3) ..."
  │     Source index also goes into the SSE "sources" event.
  │
  ├── 3. SSE: send "sources" event to client
  │
  ├── 4. Build system prompt:
  │     "You are a patent research assistant.
  │      Answer based ONLY on the provided context.
  │      Use inline citations like [1], [2]."
  │
  ├── 5. Send to LLM (DeepSeek or configured provider), stream response
  │
  └── 6. SSE: stream tokens → send "done"
```

**System prompt (conceptual):**

```
You are a patent research assistant. Your role is to answer questions about
US patents based strictly on the provided context.

RULES:
1. Answer ONLY from the context below. If the context doesn't contain the
   answer, say "I couldn't find patents covering this in the current corpus."
2. Cite sources inline using [1], [2], etc. Every factual claim must have
   a citation.
3. If terminology differs between older and newer patents, note the shift.
   Example: "What was called 'adaptive weight matrix' in 1998 (see [1]) is
   now referred to as 'attention mechanism' (see [3])."
4. Group related patents. Don't just list them.

CONTEXT:
{context_text}
```

**Implementation notes:**

- The `PatentSearchEngine` already has a `search(query, k, filters)` method.
  The `/ask` endpoint reuses it.
- The `sources` event is sent before the LLM call so the UI can pre-render
  the citation list.
- If the LLM is unavailable (API endpoint unreachable), the
  endpoint returns a 503 with `{"error": "LLM backend unavailable"}`.

**Streaming architecture:**

The `/ask` endpoint uses Python `async generators` + `StreamingResponse`:

```python
@app.post("/ask")
async def handle_ask(req: AskRequest):
    # 1. Search (synchronous, run in thread pool)
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, engine.search, req.query, req.k, filters)
    
    # 2. Build async SSE generator
    async def event_stream():
        # Send sources first
        sources = build_sources(result["results"])
        yield sse_event("sources", sources)
        
        # Stream from LLM
        async for chunk in stream_from_llm(prompt, context, sources):
            yield sse_event("token", {"text": chunk})
        
        yield sse_event("done", {})
    
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

**Performance:**

| Phase | Expected latency | Notes |
|---|---|---|
| Vector search | <150 ms | Same as `/search` |
| Source formatting | <10 ms | String formatting only |
| LLM first token | ~300-1500 ms | Depends on provider — DeepSeek is fastest, others slower |
| Total (short answer) | ~3-10 s | Shorter queries, smaller context |
| Total (long answer) | ~10-30 s | Longer context, more verbose model |

---

### 7.2 `POST /research` — Deep Research Report

**Purpose:** Agentic multi-step research over the patent corpus. The GPT
Researcher agent plans sub-queries, searches the vector store for each,
synthesises a structured report, and returns it.

**Request:**

```json
{
  "query": "Evolution of search ranking patents from 1998 to 2024",
  "report_type": "research_report",
  "k": 20,
  "max_subtopics": 5,
  "chunk_type": null,
  "assignee": null,
  "cpc": "G06F16",
  "year_start": 1998,
  "year_end": 2024
}
```

**Response:** SSE stream or full JSON report (configurable; SSE preferred
for the SPA, JSON for API consumers).

**Flow:**

```
/research request
  │
  ├── 1. Instantiate GPTResearcher with TurbovecVectorStore
  │     researcher = GPTResearcher(
  │         query=req.query,
  │         report_type=req.report_type,
  │         report_source="langchain_vectorstore",
  │         vector_store=TurbovecVectorStore(engine, chunk_type=req.chunk_type),
  │         vector_store_filter={"cpc": req.cpc, ...},
  │         agent="Patent Research Analyst",
  │         role="Patent Research Analyst",
  │         prompt_family="patent_research",
  │     )
  │
  ├── 2. researcher.conduct_research()
  │     ├── Agent selection (if not pre-defined)
  │     ├── Sub-topic generation (planner)
  │     │     └── E.g., "PageRank foundation", "Learning to rank", 
  │     │         "Neural ranking", "User signal integration"
  │     ├── For each sub-topic:
  │     │     ├── Search TurbovecVectorStore.asimilarity_search(sub_query)
  │     │     └── Accumulate returned patent chunks as context
  │     └── Context assembled
  │
  ├── 3. researcher.write_report()
  │     ├── LLM generates structured report with:
  │     ├──   - Introduction
  │     ├──   - Section per sub-topic
  │     ├──   - Inline citations [1], [2], etc.
  │     └──   - Conclusion / synthesis
  │
  ├── 4. Return report + sources list
  │
  └── Response: { "report": "...", "sources": [...] }
```

**Sub-topic generation for patent research:**

The planner agent generates sub-topics that are specific to patent retrieval:

- **Temporal:** "Pre-2005 ranking algorithms", "2005-2015 ML-based ranking"
- **By assignee:** "Google ranking patents", "Microsoft ranking patents"
- **By mechanism:** "Click-through rate models", "Query-document matching", "Personalised ranking"

Each sub-topic triggers a new vector search with appropriate filters (date
range, assignee, or no filter — letting the embedding find the right
chunks). The sub-queries are **not** limited to the original query's filters —
the agent is free to search broadly.

**Report structure:**

```markdown
# Evolution of Search Ranking Patents (1998-2024)

## Introduction
Brief overview of the research scope and key findings.

## 1. Foundation: PageRank and Link Analysis (1998-2004)
Patents from this era, functional mechanisms, terminology used.

## 2. Learning to Rank (2005-2012)
Shift from link analysis to ML-based ranking.

## 3. Neural Ranking (2013-2020)
Deep learning approaches, attention mechanisms.

## 4. Modern Ranking Signals (2020-2024)
User behaviour, personalisation, LLM-assisted ranking.

## Key Terminology Shifts
Where terms changed meaning or were replaced across eras.

## Sources
[1] US-6285999-B1 — "PageRank citation ranking" — Stanford, 1998
[2] US-7603345-B2 — "Information retrieval based on click-through rate" — Google, 2004
...
```

**Performance considerations:**

- GPT Researcher's `conduct_research()` makes multiple LLM calls (1 per
  sub-topic). For `llama3.1:8b` at ~50 tokens/s on CPU, a 5-subtopic report
  takes **~2-5 minutes**.
- For `llama3.1:70b`, expect **~10-30 minutes**.
- The endpoint should return a job ID immediately and let the client poll for
  completion, or use a background task pattern.
- Consider caching reports for repeated queries.

**Caching strategy:**

| Cache key | TTL | Rationale |
|---|---|---|
| `(query, k, filters)` | 24h | Same research question → same answer |
| Reuse the existing `search()` cache | N/A | Not applicable — entirely different response |

Cache the generated report text with the query hash. GPT Researcher's agent
cost is LLM calls, not vector search — caching avoids recomputing expensive
LLM passes.

---

### 7.3 `POST /ecosystem` — Patent Ecosystem Map

**Purpose:** Map the functional ecosystem around a patent or topic. Identifies
anchor patents, their enabling prior art, direct descendants, cross-domain
applications, and competitive landscape.

**Request:**

```json
{
  "query": "PageRank",
  "anchor_patents": ["US-6285999-B1"],
  "max_related": 30,
  "cross_domain": true,
  "include_assignee_landscape": false,
  "year_start": null,
  "year_end": null
}
```

If `anchor_patents` is provided, the agent starts with those specific patents
and maps their ecosystem. If only `query` is provided, the agent first searches
for the most relevant anchor patent(s) and then maps from there.

**Response:** Structured JSON with a relationship map, plus a narrative report.

```json
{
  "anchor": {
    "patent_number": "US-6285999-B1",
    "title": "PageRank citation ranking",
    "assignee": "Stanford University",
    "publication_date": "1999-09-14",
    "cpc_codes": ["G06F16/953"],
    "summary": "The foundational PageRank patent..."
  },
  "ecosystem": {
    "enabling_prior_art": [
      {"patent_number": "US-...", "title": "...", "relationship": "cites_or_similar_before"}
    ],
    "direct_descendants": [
      {"patent_number": "US-7603345-B2", "title": "Click-through ranking", "relationship": "semantic_descendant", "gap_years": 5}
    ],
    "cross_domain_applications": [
      {"patent_number": "US-...", "cpc_section": "G06Q", "title": "Social network ranking", "note": "Applies PageRank-like eigenvector to social graphs"}
    ],
    "competitive_landscape": [
      {"assignee": "Microsoft", "patent_count": 12, "top_patent": "US-..."},
      {"assignee": "IBM", "patent_count": 8, "top_patent": "US-..."}
    ]
  },
  "terminology_shifts": [
    {"era": "1998-2004", "term": "authority score", "equivalent_modern": "attention weight"},
    {"era": "2005-2012", "term": "click-through model", "equivalent_modern": "user interaction signal"}
  ],
  "narrative_report": "# PageRank Ecosystem Map\n\n..."
}
```

**Terminology shift detection (key feature for §2):**

The ecosystem agent is prompted to actively look for **semantic drift**:

1. Search for the anchor patent + its closest descendants.
2. Compare the claim language of older vs newer patents.
3. When similar functional mechanisms are described with different terminology,
   record the shift.
4. Flag when a shift may cause a naive vector search to miss the connection.

This produces the `terminology_shifts` array in the response, which is
valuable for SEO researchers who need to understand how a concept has been
re-labelled across patent generations.

**Flow:**

```
/ecosystem request
  │
  ├── 1. Resolve anchor patent(s)
  │     If anchor_patents provided → fetch metadata from SQLite
  │     If only query → search vector index for best match → use its metadata
  │
  ├── 2. TurbovecVectorStore with time-stratified search
  │     ├── Search EARLIER patents (year_end = anchor.year - 1)
  │     ├── Search LATER patents (year_start = anchor.year + 1)
  │     ├── Search CROSS-CPC patents (same functional similarity, different CPC section)
  │     └── Search ASSIGNEE landscape (same CPC class, different assignees)
  │
  ├── 3. GPT Researcher agent:
  │     ├── Reads anchor claims
  │     ├── Analyses returned results
  │     ├── Re-queries with discovered terminology
  │     ├── Classifies each result into a relationship category
  │     └── Produces narrative report + structured map
  │
  └── Response: { "anchor": {...}, "ecosystem": {...}, "terminology_shifts": [...], "narrative_report": "..." }
```

---

## 8. SPA Integration

### 8.1 Existing SPA (already built)

The existing `static/index.html` already has search, filters, results display,
patent detail panel, and stats. The new endpoints integrate as additional UI
modes.

### 8.2 New UI components (conceptual)

| Component | Endpoint | Description |
|---|---|---|
| **Ask tab** | `/ask` | Textarea input → streaming answer + source panel → follow-up quick prompts |
| **Research tab** | `/research` | Query input + filter controls → "Generate Report" button → report display with section navigation |
| **Ecosystem tab** | `/ecosystem` | Patent number picker + depth slider → ecosystem graph (visual or hierarchical list) → terminology shift panel |

### 8.3 Streaming display

The SPA already has an SSE-capable pattern from the search endpoint. The `/ask`
endpoint uses the same `EventSource` or `fetch + ReadableStream` approach:

1. Client sends `POST /ask` with `Accept: text/event-stream`.
2. Client receives `sources` event → renders source list immediately.
3. Client accumulates `token` events into a text buffer → renders text progressively.
4. Client receives `done` event → stops streaming, enables follow-up UI.

---

## 9. Data Gaps and Mitigations

### 9.1 Missing citation graph

**Gap:** The current SQLite schema has no `citations` table. Without citation
links, the ecosystem agent must infer relationships from semantic similarity
and CPC classification rather than direct references.

**Impact:**

| Capability | With citations | Without citations |
|---|---|---|
| "This patent cites that one" | Direct link | Inferred from similarity + time ordering |
| "This patent is cited by these N patents" | Direct reverse lookup | Inferred from similarity + recency |
| Citation chain depth | Deterministic | Probabilistic (vector similarity threshold) |
| Confidence in relationships | High | Medium (LLM must reason about it) |

**Mitigation:**

- The ecosystem agent explicitly notes when a relationship is **inferred**
  versus **known** (e.g., "semantically similar and published later — possible
  descendant"). This is done in the prompt instructions.
- Citations can be added as a **future data enrichment** (§12.2): pull the
  `citation` table from Google Patents Public Datasets for the existing patent
  set and join at query time. The schema change is small:

  ```sql
  CREATE TABLE citations (
      citing_patent   TEXT NOT NULL REFERENCES patents(patent_number),
      cited_patent    TEXT NOT NULL REFERENCES patents(patent_number),
      citation_type   TEXT,  -- "patent" or "non_patent"
      PRIMARY KEY (citing_patent, cited_patent)
  );
  ```

### 9.2 CPC classification resolution

**Gap:** The current metadata stores CPC codes as JSON text. Broad CPC filters
use SQLite `LIKE` scans over JSON arrays, which is slow at scale.

**Impact:** The ecosystem agent's "cross-domain" analysis relies on CPC section
matching. If the query `SELECT ... WHERE cpc_codes LIKE '%G06Q%'` is slow for
the full corpus, the agent's multi-search pattern will amplify the latency.

**Mitigation:** If measured slow (>100ms per CPC scan), normalise CPC codes into
a separate table (`patent_cpc`). This is listed in SPEC.md §12.4 as a future
extension and should be prioritised alongside the agent endpoints.

### 9.3 Full-corpus scale

**Gap:** The existing test build is 5K patents. The full corpus is ~728K patents
(~20M chunks). At full scale, the SQLite DB is estimated at ~73 GB.

**Impact:** Agent queries with broad filters (no CPC, wide date range) may need
to scan millions of rows for allowlist resolution. The `--allowlist-limit` cap
discussed in SPEC.md §8.4 becomes relevant.

**Mitigation:** The `TurbovecVectorStore` adapter passes filters to
`PatentSearchEngine`, which already has the allowlist mechanism. The agent
prompts should prefer narrow initial queries (e.g. `year_start + year_end +
CPC`) and broaden only when insufficient results are found. This is a prompt
design detail, not a code change.

---

## 10. Future Extensions

### 10.1 Multi-turn dialogue

The current endpoints are single-request-response. A natural extension is a
chat-like interface where the user can ask follow-up questions ("what about
the same thing in image search?"), and the agent maintains context from the
previous response.

GPT Researcher's `context` parameter makes this straightforward: pass the
previous report text as context for the follow-up, along with the new query.

### 10.2 Citation enrichment

Add a `citation` table as described in §9.1. This requires:

1. A one-time BigQuery pass to fetch citation records for all patents in the
   current corpus.
2. A `pipeline enrich` subcommand (or a new script) that inserts citation rows
   into the existing SQLite DB.
3. A `get_citations(patent_number)` method on `PatentSearchEngine`.
4. An optional `relationships: citations` field in `/ecosystem` response.

### 10.3 Email report delivery

For SEO researchers who want regular patent landscape reports, the `/research`
endpoint could accept an `email` field and deliver the report asynchronously.

### 10.4 Hybrid BM25 + vector search

Add SQLite FTS5 fallback for keyword-specific queries (exact phrases, inventor
names). SPEC.md §12.3 already lists this. The `TurbovecVectorStore` adapter
could be extended to try FTS5 first for short exact-match queries.

### 10.5 MCP server for turbovec

If GPT Researcher's MCP integration matures, a dedicated MCP server wrapping
turbovec search would allow any MCP-compatible client (including GPT Researcher
itself) to use the patent index as a tool. This is listed as a secondary
option in the main plan and could be implemented as an alternative to the
`TurbovecVectorStore` adapter.

---

## 11. Implementation Order

| Step | What | Est. effort | Dependencies |
|---|---|---|---|
| 1 | `turbovec_vectorstore.py` — LangChain adapter | 1-2h | Existing `PatentSearchEngine` |
| 2 | `ask_engine.py` — `/ask` endpoint + SSE streaming | 2-3h | Step 1, LLM config |
| 3 | Modify `query_service.py` — wire `/ask`, add CLI flags | 1h | Steps 1-2 |
| 4 | Smoke test `/ask` on argus | 30m | Step 3, API key configured |
| 5 | Install `gpt-researcher` + configure prompt families | 1h | Step 1 |
| 6 | `agent_router.py` — agent registry + `/research` endpoint | 2-3h | Steps 1, 5 |
| 7 | Smoke test `/research` on argus | 30m | Step 6 |
| 8 | `/ecosystem` endpoint (custom agent role) | 2-3h | Steps 1, 5, 6 |
| 9 | SPA integration — Ask tab | 2-3h | Step 3 |
| 10 | SPA integration — Research tab | 2-3h | Step 6 |
| 11 | SPA integration — Ecosystem tab | 3-4h | Step 8 |
| 12 | Update README, DEPLOY.md, SPEC.md | 1h | All above |

**Total implementation effort:** ~18-24h (spread across build/serve cycles)

---

## 12. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| GPT Researcher's `report_source="langchain_vectorstore"` may still attempt web search | Agent produces web-backed reports instead of patent-only grounded reports | Set `complement_source_urls=False`. Test with no internet access on argus. If still leaking, use the `context` bypass (pass pre-searched results directly). |
| DeepSeek API latency for agentic workflows (>2 min per report) | Suboptimal UX for `/research` and `/ecosystem` | Stream partial results via SSE. Add a `model` field to requests so users can switch providers (e.g. Groq) for faster exploration. |
| GPU embedding model + CPU LLM causes memory pressure | OOM on argus with 125 GB RAM (unlikely for 8b, possible for 70b) | Unlikely at 125 GB. Monitor RSS. If 70b OOMs, use 8b for agents and defer 70b to a separate service. |
| GPT Researcher dependency evolves breaking changes | Pin to a specific minor version. Test upgrades against the smoke test suite before deploying. |
| Agent hallucinates patent relationships | Users see fabricated connections | System prompts strictly instruct: "Only assert relationships you can support with similarity evidence. If uncertain, state that the relationship is inferred." |
| SSE streaming + agentic LLM calls cause timeout | `/research` and `/ecosystem` may take minutes; client timeouts | Use background task pattern: return job ID immediately, poll for completion. `/ask` is fast enough for SSE. |

---

## 13. Verification Strategy

### 13.1 Unit tests

| Test | What it covers |
|---|---|
| `TurbovecVectorStore.asimilarity_search()` returns `Document` objects | Adapter contract |
| `TurbovecVectorStore` filter passthrough | Filter dict maps correctly to engine parameters |
| `/ask` returns SSE with `sources` first | Streaming protocol |
| Agent registry returns correct config for each agent type | Dispatch correctness |

### 13.2 Smoke tests (human-verified against argus)

| Test | Expected result |
|---|---|
| `/ask "What is PageRank?"` | Answer citing US-6285999-B1, with inline citation [1] |
| `/ask "Quantum error correction"` | "I couldn't find patents covering this..." (if not in G06F16/G06N/G06F40) |
| `/research "Search ranking from 2000-2024"` | Structured report with sections, inline citations, source list |
| `/ecosystem {"anchor_patents": ["US-6285999-B1"]}` | JSON with anchor, ecosystem groups, terminology shifts, narrative |
| `/ask` with LLM unavailable | 503 response with clear error message |

### 13.3 Quality gates

Before shipping the full feature set:

1. All three endpoints respond correctly with DeepSeek (the configured provider).
2. The `/ask` response is grounded: every inline citation corresponds to a real
   source in the response's `sources` list.
3. The `/research` report does not reference any patents not in the corpus.
4. The `/ecosystem` terminology shifts section is non-empty for at least one
   well-known anchor patent (e.g., PageRank).
