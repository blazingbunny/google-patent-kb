# IDEAS — turbovec / Patent KB

## Article → Questions Converter (Roadmap)
> Added 2026-06-20. Parked — needs Codex OAuth before building.

**What**: Scan a long-form article (URL or plain text/markdown) and convert its content into questions grouped by section headers. Output is a flat structured dump of questions per section — useful for FAQ schema, PAA targeting, and content gap analysis.

**Approach agreed**: LLM-powered (Claude API via Codex OAuth). Send each section's text with a prompt to extract key claims and rewrite as questions.

**Patent reference**: US-2022391428-A1 (Google, 2022) — "Canonicalizing search queries to natural language questions." Two-model pipeline: (1) classifier decides if text is already well-formed, (2) seq2seq model rewrites it if not. Our version uses a prompted LLM instead of a trained seq2seq.

**Blocker**: Need Codex OAuth set up first.

**Next step when unparked**: Write spec → implementation plan → build as a script in `scripts/article_to_questions.py`.

---


## Patent KB Creative Use Cases
> Added 2026-06-15. To be queried one by one and results noted below each.

---

### 1. Temporal Slicing — Watch a Concept Evolve
Search the same query across 3 time windows (2010–2015 / 2016–2020 / 2021–2025).
Track when a concept moved from research → patent → defensive filing.
**SEO angle**: trace how "relevance" signals evolved from keyword → embedding → layout.
**Status**: DONE
**Results**:
- **2010–2015**: Link-graph authority + behavioral signals + human rater feedback (Microsoft, Yahoo!, Amazon). Relevance = who links to you + what users click.
- **2016–2020**: Human quality panels + social engagement + content attribute scoring (Facebook, IBM, Walmart). Relevance = content quality as judged by humans or social signals.
- **2021–2025**: Multi-feature ML scoring frameworks (Groupon, State Street). Google largely absent from this bucket — they moved to pretraining patents instead. Relevance = learned representations, not hand-crafted features.
- **Key shift**: Google stopped patenting "ranking signals" explicitly around 2020 and started patenting *model architectures* instead. The signal IS the model now.

---

### 2. Claims vs. Abstract — What They Actually Protect
Use `chunk_type: claim` instead of `title_abstract`. Claims are legally binding —
they define the exact boundary of protection, not just what the abstract describes.
**SEO angle**: extract confirmed ranking signals in legal language from claim chunks.
**Status**: DONE
**Results**:
- **US-8370282-B1 (Image Quality, Google 2009)**: Abstract says "image quality scores." Claims reveal the score is *query-specific* — same image gets different quality scores per query using a transformation factor. Trained on: top-positioned images (positive) vs lower-positioned (negative), user clicks, user ratings, AND site-level quality signals. Image quality is not absolute — it's relative to search context.
- **US-10832130-B2 (Document Recommendation, Google 2017)**: Abstract says "recommending documents." Claims reveal training uses pairwise ranking loss (δ=1/(1+exp(SW−SL))) — a document's score is defined *relative to documents the user didn't select*. Feature vector includes user EDIT history, not just views. Recent edit context window is a key signal.
- **The abstract vs. claim gap is huge**: Abstracts describe the product; claims describe the math and inputs. For SEO, the inputs in claims are what matters — and they're almost never discussed publicly.

---

### 3. Assignee Competitive Landscape
Same query, different `assignee` filters (Google vs Microsoft vs Adobe vs OpenAI).
Map who owns what territory and who is moving fastest into a new area.
**SEO angle**: document understanding — Adobe is filing aggressively, worth watching.
**Status**: DONE
**Results**:
- **Google**: Layout-aware multimodal pretraining (2020) → visual element extraction (2022) → multimodal query prediction + visual citations (2023-2024). Clear trajectory: building toward multimodal search where image+text queries return visually-cited answers.
- **Microsoft**: OCR + layout for visual recognition (2019). But also has surprisingly OLD prior art — grammatical parsing of document visual structures (2005!). Focused on productivity tools (Office, Bing), not web search model pretraining.
- **Adobe**: Hierarchical attention for document VQA (2021). Focused on *interacting with documents* (asking questions of PDFs), not web search. Their lane is document authoring/editing tools.
- **Meta**: Essentially absent from this space. Top result was "screen-awareness visualization" (2024) — not relevant. Meta is not competing in document layout understanding for search.
- **Key finding**: Layout-aware document understanding *for web search ranking* is a Google near-monopoly in the patent space. Microsoft has older art but didn't apply it to search. This means Google's layout signals are proprietary and competitors (Bing, etc.) can't directly copy the architecture.

---

### 4. Whitespace / Gap Detection
Run broad search → collect top-k → identify what combination is NOT covered.
Prior art inversion: map what's missing, not what exists.
**SEO angle**: find what Google hasn't locked down yet = free build territory.
**Status**: DONE
**Results**:
What IS patented: DOM tree analysis for visual separators (HP, 2010), web page design snapshot with font attributes (IBM, 2017), section importance for mobile adaptation (Yahoo!, 2008), layout detection + comparison (Wix, Quad Analytix).
What is NOT covered in any patent found:
- **DOM tree → trained relevance model → search ranking signal** as a unified end-to-end pipeline. The pieces exist separately; the connected chain does not.
- **Above-the-fold vs. below-the-fold position as a ranking feature** in a neural model. Yahoo's 2008 patent handles this for mobile display, not for scoring.
- **Visual block coherence scoring** — whether an image semantically reinforces adjacent text, used as a relevance signal. Multimodal patents fuse text+image but don't score *inter-block consistency*.
- **Rendered pixel output as a ranking input** — Google's layout patent works from HTML/DOM structure + block attributes. Rendering the page in a headless browser and using the visual output as a ranking signal is not patented by anyone found.
- **SEO implication**: The gap is "rendering-aware relevance." A tool that renders a page, extracts visual prominence of each content block (attention heatmap style), and scores content-visual alignment could be genuinely novel and unprotected IP territory.

---

### 5. Ranking Signal Extraction (Direct SEO Value)
Search Google patents on ranking/quality/relevance with `chunk_type: claim`.
Claims are the spec — if a claim mentions block-level font-weight + spatial position
as inputs to a relevance score, that IS a ranking factor in legal language.
**SEO angle**: build a living list of confirmed ranking signals from patent claims.
**Status**: DONE
**Results** — confirmed Google ranking signals extracted directly from claim language:
- **US-9361369-B1 (2012)**: Score = f(freshness, source quality) — both signals combined, not either alone. Freshness without source quality authority doesn't max the score.
- **US-9477714-B1 (2014)**: Score uses (1) *text originality* = similarity of document text to other documents in corpus, and (2) *recency of coverage* = how recently THIS document covered the topic. Thin/duplicated content is mathematically detectable by this claim.
- **US-11568274-B2 (2017)**: "Unique fact triggers" — documents are scored on whether they contain facts about entities that are NOT already in the knowledge base. Novel facts = positive signal. Restating KG facts = no bonus.
- **US-2025045316-A1 (2024)**: Task-query pair generation for general-purpose embedding model training via passage retrieval. The newest generation is trained on task-specific retrieval, not just similarity — meaning queries have INTENT types and passages are scored per intent.
- **Bottom line for SEO**: freshness + authority + text originality + entity novelty + intent-matching are each individually patented signals. None of them are optional or secondary.

#### 5b. DEEP DIVE — Ranking Signals by Website Lifecycle Stage
> Added 2026-06-15. Source: claim-level extraction from Google patents.

**NEW WEBSITES** (no history, cold start):
- **US-7346839-B2 (Historical Data, "the legendary patent")** — Claim 5: inception date = earliest of (a) when search engine first discovers the doc, (b) first discovers a link to it, (c) when site reaches a threshold # of pages. So "domain age" really starts at first crawl/first inbound link, NOT registration.
  - Claim 4: score based on elapsed time from inception. New = penalized window exists (the "sandbox" in legal language).
  - Claim 3: docs scored on difference between their age and the AVERAGE age of the result set. A new page in an old-page niche is disadvantaged relative to peers.
- **US-8407231-B2 (Link-based criteria)** — links to a new doc are scored by their APPEARANCE DATES. A sudden spike of links to a brand-new doc is a manipulation signal (claim watches for rate decrease too).
- **US-9953049-B1 / US-9165040-B1 (Distance from seed pages, TrustRank-style)** — a new site's rank depends on its LINK DISTANCE from a set of trusted seed pages. New sites start far away = low trust until a short path forms.
- **New-site takeaway**: you cannot fake age. You CAN shorten link-distance-to-seed (get one link from an already-trusted site) and avoid unnatural link velocity. First inbound link from a crawled, trusted site = the clock starts AND distance shrinks.

**EXISTING WEBSITES** (have history, building):
- **US-7346839-B2** — Claims 6-14: content CHANGE signals. Frequency of change, amount of change, ratio of new pages to total, % of content changed per period. Claim 10/14: changes are weighted by importance of the section changed (changing boilerplate ≠ changing main content).
- Claims 15-16: query analysis — does the doc get SELECTED more than peers over time when shown? CTR-over-time is a claimed signal.
- Claim 17: is the doc associated with search terms rising in frequency? (riding a trend = positive).
- Claim 19: staleness detection — old content on a topic that demands freshness gets demoted.
- **US-9189526-B1 (Freshness based ranking)** — freshness is QUERY-DEPENDENT: a freshness multiplier Q is applied per-query. "Best laptop 2026" needs freshness; "how to boil an egg" doesn't.
- **US-9152678-B1 (Time based ranking)** — historical CTR across multiple time periods, compared between competing results.
- **Existing-site takeaway**: meaningful updates to IMPORTANT sections (not cosmetic edits), earning CTR vs. competitors, and matching query-level freshness demand are all claimed signals. Updating the footer does nothing; updating the main body counts.

**ESTABLISHED / AUTHORITY SITES** (topical authority):
- **US-8458196-B1 (Topic Authority)** — authority is computed PER AUTHOR PER TOPIC, not per site. "Authority signature value" = authorship % × topic weight, accumulated across all docs. Authority is decomposed into (author × topic) cells. A site is authoritative because its authors repeatedly produce strongly-on-topic content.
- **US-8296293-B2 (Agent Rank)** — content endorsed/signed by trusted "agents" (identities with reputation scores) lifts the doc's quality score. Reputation attaches to a verifiable identity, not just a URL.
- **US-11568274-B2 (Unique facts for entities)** — authority sites contribute NOVEL facts about entities not already in the knowledge base. Restating known facts earns nothing; adding new verified facts builds entity authority.
- **US-9135238-B2 (Named entity disambiguation)** — being consistently associated with an entity in a specific context builds the site↔entity link. Brand becomes an entity Google recognizes.
- **US-8352467-B1 / US-8818995-B1 (Trust-based ranking)** — trust propagates through web-visitation patterns: if users who trust entity A visit your site, trust flows to you.
- **Authority takeaway**: topical authority is (author × topic) accumulation + novel entity facts + verifiable author identity + consistent entity association. It is NOT a single domain-level score — it's built cell-by-cell across authors and topics. This is the patent basis for "topical authority" as Koray teaches it.

**Cross-cutting dimensions discovered (signal categories):**
1. Temporal (inception, age, change rate/amount, decay, staleness)
2. Link (appearance dates, velocity, distance-from-seed, anchor-text drift over time)
3. Behavioral (CTR over time, selection vs peers, dwell, trust-by-visitation)
4. Authorial (author×topic authority signatures, agent reputation, digital signatures)
5. Entity (novel facts, disambiguation, site↔entity association)
6. Query-relative (freshness demand per query, rising-term association, intent type)

---

### 6. Cross-Domain Pattern Transplanting
Search medical/legal/financial document understanding patents (earlier CPC codes).
These domains solved document layout problems 5 years before web search.
**SEO angle**: find techniques from 2015 medical patents that Google applied to web in 2020 — anticipate what's coming next.
**Status**: DONE
**Results**:
- **Legal → Web (already happened)**: Seal Software (2015) solved standard vs. novel clause detection — scoring whether a document section is unique or boilerplate. Google applied the same logic to web content uniqueness scoring by 2017 (US-11568274-B2). Thomson Reuters (2009) built phrase equivalence classes across legal corpus → Google later applied this as entity normalization across web documents.
- **Medical → Web (already happened)**: Google itself (2018) extracted structured labels from medical text using CNNs to train image models — this is text→image multimodal training, the same architecture that became Layout-Aware Multimodal Pretraining by 2020.
- **What medical/legal is doing NOW (2020-2025) that Google hasn't applied to web yet**:
  1. **Longitudinal document understanding** — tracking concepts across multiple patient visits over time. Web equivalent: tracking content consistency across all pages of a site over time, or detecting contradiction between a site's old and new content.
  2. **Uncertainty quantification on extracted facts** — medical NLU assigns confidence scores to facts extracted from documents. Web equivalent: Google scoring factual claims on a page by confidence, not just presence.
  3. **Causal relationship extraction between sections** — does Section A cause/support/contradict Section B? Web equivalent: scoring whether a page's supporting evidence sections actually support the main claim.
- **Prediction**: These three will show up in Google's web search patents by 2026-2027.

---

### 7. Technology Genealogy / Continuation Chains
Get a patent → read description for cited predecessors → search those → repeat.
Builds a dependency tree of how a technology was invented.
**SEO angle**: understand foundational assumptions baked into Google's ranking systems.
**Status**: DONE
**Results** — genealogy tree from US-10452978-B2 (Transformer, 2018):
```
Attention Is All You Need (2018 patent)
├── Layout-Aware Multimodal Pretraining (2020) — applies transformer to doc structure
├── Pre-Trained Projection Networks (2020) — small distilled models for NL tasks
├── Extreme LM Compression (2020) — student/teacher distillation, shared projections
├── Global Self-Attention with disentangled content+position layers (2020)
└── Sparse Self-Attention for long sequences (2022) — code, large documents
```
**SEO insight from the compression branch**: The distillation/compression patents (2020) mean Google can run layout-aware document scoring at web scale, on every crawled page, cheaply. The layout understanding isn't a batch job on a sample — compression makes it deployable to the full index. This is why layout signals are likely LIVE in ranking now, not experimental.

---

### 8. "What Is Google Pre-Training On?" Inference
Across multiple pretraining patents from same assignee over time, infer what Google
considers a "document" at the model level — shapes everything downstream including
what signals get picked up during indexing.
**Status**: DONE
**Results** — Google's model-level definition of a "document":
- **Not a string of tokens** — a sequence of typed, positioned BLOCKS. Each block has: modality ID (text/image), layout attributes (font-size, bold, italic, underline), spatial coordinates (x, y, w, h), and token content.
- **Spatial relationships are PRIMARY features** (US-11393233-B2, form extraction, 2020): Claim 6 explicitly states that the feature vector for a text portion can EXCLUDE the text content and rely only on position relative to neighbors. Google can classify what a text block IS (heading, label, body, etc.) purely from its position — no text reading required.
- **Neighborhood zones** — each text portion's "neighborhood" extends leftward to document margin and downward to next same-line text. This spatial neighborhood defines semantic role.
- **Images and text are in the same embedding space** — CNN visual embedding is projected via FC layer to same dimension as text token embeddings. They're directly comparable.
- **Schema-aware** — documents are processed relative to a target field schema (what fields are expected). Google's indexing likely carries page-type schemas (article, product page, local business, etc.) that shape how blocks are interpreted.
- **SEO implication**: A page's meaning is partially determined by its layout before any text is read. Heading-looking blocks get heading treatment whether or not they're tagged as H1.

---

### 9. Claim Scope Narrowing Over Time
Track the same concept across refiled patents from same assignee over time.
Narrowing scope reveals what the patent examiner considered truly novel.
**SEO angle**: signals of genuinely differentiated tech vs. prior art anyone can use.
**Status**: DONE
**Results** — content quality/duplication claim scope evolution:
- **Early (2007-2012)**: Duplicate detection ran on NON-RENDERED markup — comparing HTML body attributes without executing CSS/JS. Spam = low language model probability. Both claims are broad and cover the obvious.
- **Mid (2012-2016)**: Originality scored by text similarity to corpus + recency of coverage (US-9477714-B1). Scope narrowed to explicitly exclude semantic similarity — still syntactic/lexical comparison.
- **Late (2017-2025)**: Google stopped filing explicit content quality claims. The classifiers are now embedded in large model training patents (human-in-the-loop boosting, label bias correction). The quality signal IS the model — it can't be separately patented because it's learned, not rule-based.
- **What this means for SEO**: Duplicate content was originally a syntactic check (markup body). It's now a learned representation — two pages can have different words but identical embedding → treated as duplicate. You can't "escape" duplicate detection by rephrasing alone.

---

### 10. Patent-to-Feature Mapping (Reverse Engineering Products)
Take a known Google product → search for patents describing its capabilities →
map each feature to its patent.
**SEO angle**: know which features competitors can replicate freely vs. what's IP-locked.
**Status**: DONE
**Results** — Google Search feature → patent mapping:
| Feature | Patent | Filed | Status |
|---|---|---|---|
| Duplicate content filter | US-2014188919-A1 | 2007 | Likely expired — anyone can build this |
| Image quality scoring | US-8370282-B1 | 2009 | Expiring ~2029 |
| Helpful Content / originality | US-9477714-B1 | 2014 | Active ~2034 |
| Knowledge Graph unique facts | US-11568274-B2 | 2017 | Active ~2037 |
| Featured Snippets (multi-source) | US-2023342411-A1 | 2022 | Active ~2042 |
| Layout-aware document indexing | US-12393768-B2 | 2020 | Active ~2040 |
| AI Overviews / RAG reranking | US-12511325-B2 | 2024 | Active ~2044 |
| General-purpose embedding retrieval | US-2025045316-A1 | 2024 | Pending |

**Key finding**: The oldest signal (duplicate detection, 2007) is freely replicable now. The newest AI features (2022-2024) are locked until the 2040s. Competitors building search today can copy 2007-era quality signals but cannot legally copy the AI Overviews or layout-aware indexing architecture.
