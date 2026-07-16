# Programmatic Identification of Trusted Seed Sites for Manipulation-Resistant Web Ranking

**Working paper, pre-research draft**

**Version:** 0.1

**Date:** 16 July 2026

## Abstract

Link-based ranking systems infer the importance of a web page from the structure of hyperlinks connecting it to other pages. Their central weakness is that links can be manufactured through link farms, coordinated ownership networks, paid placements, and other forms of manipulation. One response is to begin ranking from a limited set of trusted seed pages and measure how strongly or closely the remaining web graph connects to several independent seeds. This approach shifts a critical problem upstream: how should the seeds themselves be identified?

This paper proposes a reproducible method for discovering, evaluating, and maintaining trusted seed sites. The method represents the web as a temporally observed, directed page graph; classifies links according to their probability of representing editorial endorsement; generates candidate seeds using quality-adjusted hub and reverse-graph measures; estimates candidate reliability, independence, coverage, diversity, and manipulation risk; and selects a constrained seed set through submodular optimization. Seed weights are subsequently tuned using the quality and marginal contribution of the pages reached from each seed. The design extends the seed-distance ranking framework described in Google patents US9165040B1 and US9953049B1, while treating automatic seed identification as a separate research contribution rather than a feature disclosed by those patents.

The proposed evaluation compares the selected seeds with PageRank, HITS, raw degree, random, and manually curated baselines. It measures high-quality-page coverage, spam leakage, topical and linguistic diversity, temporal stability, redundancy, and resistance to simulated link-network attacks. This is a methodological paper: empirical results and final literature claims will be added after experiments are run against public web graphs, patent records, open-source implementations, and independently labelled quality and spam datasets.

**Keywords:** seed sites, trusted seed pages, TrustRank, PageRank, web graph, link spam, graph distance, reverse PageRank, hub selection, ranking robustness

## 1. Introduction

Search engines must rank documents in an environment where both content and links can be created strategically. PageRank and related link-analysis methods use collective linking behavior as evidence of importance, but an unrestricted link graph does not distinguish an independent editorial recommendation from a link created to influence ranking. A sufficiently coordinated network can therefore imitate some of the structural properties of authority.

Trusted-seed ranking constrains this problem. Instead of allowing rank to originate uniformly from any page, the system begins with selected high-quality pages and propagates support through their outgoing links. Pages that are close to several trusted seeds receive stronger evidence than pages whose apparent popularity exists only inside a self-supporting cluster.

Google patents US9165040B1 and US9953049B1 describe a computationally efficient version of this idea. The patents characterize seeds as reliable, diverse, well-connected, high-quality pages with useful outgoing links. They then rank other pages according to weighted shortest-path distances from the seeds. The specification acknowledges that seed pages may be manually selected and may later be reweighted or removed according to their contribution. It does not define a complete procedure for automatically deciding which pages deserve initial trust.

This paper addresses that missing procedure. Its goal is not to infer Google's current ranking system or to reproduce an undisclosed search-engine signal. Its goal is to formulate and test a general algorithm for selecting trusted reference points in an adversarial web graph.

The proposed method is guided by five principles:

1. Trust requires evidence external to raw link popularity.
2. A useful seed is an editorial hub, not merely a popular destination.
3. Several independent seeds should corroborate a page's graph proximity.
4. The seed set must cover different topics, languages, regions, and institution types.
5. Selection must be continuously re-evaluated because domains, ownership, and linking behavior change.

## 2. Problem Definition

Let the observed web be a directed graph

\[
G_t = (V_t, E_t),
\]

where each vertex is a canonical web page, each directed edge represents a hyperlink, and the subscript \(t\) denotes a crawl period. Each edge \((u,v)\) has attributes describing its context, including placement, anchor text, `rel` values, source-page type, repetition across the host, and temporal persistence.

The task is to select a limited seed set

\[
S \subset V, \qquad |S| \leq B,
\]

where \(B\) is a seed budget. The selected set should maximize reliable coverage of useful pages while minimizing spam exposure, redundancy, and vulnerability to coordinated manipulation.

### 2.1 Page, Site, and Organization

The computational unit should be the page, not the domain. A reputable domain can contain strong editorial sections, user-generated content, expired subdomains, and commercially compromised pages at the same time. The patent also allows one seed to contain multiple pages.

This paper therefore uses three levels:

- **Seed page:** the graph node from which distance is calculated.
- **Seed site:** a reviewed collection of eligible seed pages sharing a registrable domain or editorial property.
- **Seed organization:** the controlling entity used to prevent multiple apparently different sites from creating false independence.

Domain-level scores are useful for candidate generation and reporting, but trust is granted to specific pages or tightly controlled page sets.

### 2.2 Operational Definition

A trusted seed page is a page that:

- has a high estimated probability of sustained editorial reliability;
- links to useful external resources as part of its main purpose or editorial function;
- reaches high-quality pages across a relatively short weighted graph distance;
- contributes coverage not already supplied by the selected seeds;
- is structurally and organizationally independent from other selected seeds; and
- has a low probability of participating in paid, coordinated, compromised, or autogenerated linking.

Trust is not equivalent to traffic, backlink count, domain age, PageRank, or a commercial SEO authority metric. Those measurements can generate candidates, but none independently establishes reliability.

## 3. Patent-Derived Foundation

The central patent family describes a set of trusted seeds \(s_1, \ldots, s_n\), each optionally assigned a weight \(w_i\). A link from page \(q\) to page \(p\) receives a non-negative length that can depend on the link and its source page. One disclosed form is:

\[
L(q \rightarrow p) = \alpha + \log(|q|_{out}),
\]

where \(|q|_{out}\) is the source page's number of outgoing links and \(\alpha = -\log(d)\) for damping factor \(d\). A larger outdegree therefore weakens the support represented by each individual link.

For seed \(s_i\), the initial distance associated with its weight is:

\[
d_i^0 = -\log(w_i).
\]

The distance from seed \(s_i\) to page \(p\) is:

\[
D_i(p) = d_i^0 + D(s_i,p),
\]

where \(D(s_i,p)\) is the shortest weighted path. Rather than accepting proximity to only one seed, the method can use the \(k\)-th shortest seed distance:

\[
D_k(p) = k\text{-th-min}_{s_i \in S} D_i(p).
\]

The page score is proportional to:

\[
R(p) = e^{-D_k(p)}.
\]

Using a small \(k>1\) reduces the effect of a page located very close to one seed without support from other seeds. The patents suggest small values such as three through six. They also describe seed tuning: after ranking, the system can inspect which seeds are nearest to which pages and modify seed membership or weights according to seed quality and contribution.

The automatic selection procedure proposed below is not claimed as part of this patent family. It is a method designed to supply and maintain the seed set required by the patented ranking framework.

## 4. Research Questions and Hypotheses

**RQ1.** Can a programmatic procedure identify seed pages that approximate a carefully curated human seed set?

**RQ2.** Which combination of reliability, editorial-hub, independence, diversity, and temporal features best predicts useful seed contribution?

**RQ3.** Does a diverse, automatically selected seed set cover independently labelled high-quality pages more efficiently than seeds selected by PageRank, HITS, reverse PageRank, or raw outdegree?

**RQ4.** Does requiring proximity to multiple independent seeds reduce the ranking benefit obtainable through simulated link farms and coordinated ownership networks?

**RQ5.** How stable are automatically selected seeds across crawl periods, languages, topics, and regions?

The corresponding hypotheses are:

- **H1:** Quality-adjusted hub measures will produce better seed candidates than popularity measures alone.
- **H2:** Explicit ownership and graph-community independence will reduce spam leakage without materially reducing good-page coverage.
- **H3:** Diversity-constrained selection will improve long-tail topical and linguistic coverage over a globally ranked candidate list.
- **H4:** A \(k\)-seed distance with \(k>1\) will be more resistant to a compromised seed than nearest-seed distance.
- **H5:** Temporal stability features will improve out-of-period performance and identify compromised seeds earlier than static graph features.

## 5. Proposed Method

### 5.1 Graph Construction

The experiment will construct page-level and host-level graphs from repeated web crawls. URLs will be canonicalized, redirects resolved, and duplicate pages clustered before graph analysis. Host and registrable-domain identifiers will be retained as attributes rather than substituted for pages.

Each link will receive a probability that it represents an editorial endorsement:

\[
P_{edit}(u,v) = P(\text{editorial endorsement} \mid x_{u,v}),
\]

where \(x_{u,v}\) includes:

- main-content, navigation, footer, sidebar, or comment placement;
- `nofollow`, `sponsored`, and `ugc` attributes;
- repetition across pages on the source host;
- source and destination ownership overlap;
- anchor-text naturalness and commerciality;
- source-page purpose and content type;
- redirect and canonical behavior; and
- persistence across crawl periods.

Internal, sitewide, user-generated, sponsored, and ownership-overlapping links will be removed or discounted according to the experiment being run.

### 5.2 Independent Labels

Graph popularity cannot serve as the sole definition of trust because the experiment is intended to test manipulation resistance. The study will therefore create independent evaluation sets:

- a manually reviewed set of high-quality pages stratified by topic, language, region, and organization type;
- known spam, hacked, expired, autogenerated, and link-selling pages;
- ambiguous pages excluded from primary precision calculations; and
- temporal holdouts first observed after the training period.

Review guidelines, reviewer disagreements, and adjudication decisions will be recorded. Where permitted, labels from public spam corpora, institutional directories, standards bodies, and expert-curated collections will supplement manual review. No single directory or domain category will be treated as inherently trustworthy.

### 5.3 Candidate Generation

Candidate generation should favor pages capable of distributing useful support. The initial pool will be the union of pages selected by several broad methods:

- PageRank and weighted PageRank;
- HITS hub score;
- reverse-graph PageRank;
- quality-adjusted external outdegree;
- two-hop and three-hop reachability of labelled good pages;
- high destination-topic entropy; and
- high independent-domain and independent-organization reach.

Reverse PageRank is included as a candidate generator because reversing the graph rewards pages that link toward important portions of the original graph. It is not treated as a complete trust measure.

### 5.4 Candidate Features

Each candidate \(s\) will receive five feature families.

#### Reliability

- probability of linking to independently labelled good pages;
- rate of links to known spam or subsequently deindexed pages;
- editorial-link probability;
- content and ownership transparency;
- outbound-link persistence;
- historical compromise or expiration indicators; and
- agreement among independent quality classifiers.

#### Hub Utility

- quality-adjusted external outdegree;
- weighted HITS hub score;
- reverse PageRank;
- weighted two-hop and three-hop good-page coverage;
- destination-domain entropy; and
- proportion of links appearing in primary editorial content.

#### Independence

- ownership, operator, analytics, advertising, and infrastructure overlap;
- graph-community membership;
- reciprocal-link rate;
- co-link similarity with other candidates;
- concentration of inbound support from one organization or network; and
- effective number of independent referring organizations.

#### Diversity

- topic distribution and entropy;
- language and geographic distribution;
- institution type;
- audience and content-format coverage; and
- novelty relative to the current seed set.

#### Manipulation and Stability Risk

- abnormal link-growth bursts;
- rapid outbound-destination turnover;
- templated anchor patterns;
- dense reciprocal or circular subgraphs;
- paid-link and affiliate-link probability;
- changes in ownership, nameservers, redirects, or site purpose; and
- sensitivity of the candidate score to removal of a small number of supporting domains.

### 5.5 Eligibility Gate

Before optimization, a conservative eligibility classifier will remove candidates with insufficient evidence or excessive risk:

\[
Eligible(s) = \mathbb{1}[
P_{trust}(s) \geq \tau_t
\land P_{spam}(s) \leq \tau_s
\land U(s) \geq \tau_u
\land Stability(s) \geq \tau_{st}
].
\]

Thresholds will be selected on training data and frozen before temporal evaluation. A candidate lacking sufficient observations will remain unclassified rather than being treated as untrusted.

### 5.6 Diversity-Constrained Seed Selection

Let \(Q\) be a weighted validation universe of independently labelled useful pages. Define the coverage of page \(p\) by seed set \(S\) as:

\[
C(p,S) = \max_{s \in S} e^{-D_s(p)}.
\]

Total quality coverage is:

\[
Coverage(S) = \sum_{p \in Q} y_p C(p,S),
\]

where \(y_p\) balances topics, languages, regions, and organization types so that the largest web communities do not dominate selection.

The proposed selection objective is:

\[
F(S) =
\lambda_c Coverage(S)
+ \lambda_d Diversity(S)
+ \lambda_i Independence(S)
+ \lambda_t Trust(S)
- \lambda_r Risk(S)
- \lambda_o Redundancy(S).
\]

Selection is subject to:

- a total seed budget;
- per-topic and per-language minimum or maximum coverage constraints;
- a cap per registrable domain and controlling organization;
- a cap per dense graph community; and
- minimum temporal evidence requirements.

A greedy approximation repeatedly adds the eligible candidate with the largest marginal objective gain:

```text
S = empty set
while size(S) < seed_budget:
    candidate = argmax_s [F(S union {s}) - F(S)]
    if marginal_gain(candidate) < minimum_gain:
        break
    S = S union {candidate}
return S
```

This formulation makes each selection auditable. The system can report whether a seed was chosen for topical coverage, linguistic coverage, unique graph reach, independence, or another measurable contribution.

### 5.7 Seed Weights

An accepted seed receives a weight derived from calibrated trust, utility, stability, and risk estimates:

\[
w_s = \operatorname{clip}\left(
P_{trust}(s)
\cdot U(s)
\cdot Stability(s)
\cdot (1-P_{spam}(s)),
\epsilon,
1
\right).
\]

The initial graph distance is then \(-\log(w_s)\). Weight calibration will be evaluated separately from seed membership so that the effect of selecting a seed is not confused with the effect of assigning it high influence.

### 5.8 Link Length and Page Scoring

The patent-compatible experimental length function is:

\[
L(u,v) = \alpha + \log(1+d_{out}(u)) - \log(\epsilon + w_{edge}(u,v)),
\]

where \(w_{edge}\) incorporates editorial-link probability, placement, persistence, and independence. Alternative experiments will use unit length, outdegree-only length, and learned non-negative length functions.

For each page, multi-source shortest paths produce the nearest independent seeds. The principal score uses the distance from the \(k\)-th nearest seed. Two seeds controlled by the same organization or belonging to the same tightly coupled graph community will count as one source for corroboration.

### 5.9 Seed Tuning and Monitoring

After each crawl period, the system will calculate for every seed:

- the number and quality of pages for which it is among the nearest \(k\) seeds;
- marginal coverage lost if the seed is removed;
- spam leakage at several distance thresholds;
- contribution by topic, language, and region;
- overlap with other seeds;
- changes in ownership and link behavior; and
- changes in its shortest-path subgraph.

Seeds may be retained, reweighted, quarantined, or removed. Quarantine prevents one anomalous crawl or temporary compromise from immediately changing the reference set. New candidates must pass evaluation on multiple crawl periods before promotion.

## 6. Experimental Design

### 6.1 Baselines

The proposed method will be compared with:

1. random eligible pages;
2. highest external outdegree;
3. highest PageRank;
4. highest HITS hub score;
5. highest reverse PageRank;
6. manually curated seeds;
7. trust-classifier score without diversity optimization; and
8. the complete proposed selection objective.

Each baseline will use the same seed budget and, where meaningful, the same page graph and edge filtering.

### 6.2 Experiments

**E1: Human agreement.** Compare programmatic candidates with expert seed decisions using precision at \(N\), recall at \(N\), ranking correlation, and reviewer agreement.

**E2: Quality coverage.** Measure how many independently labelled good pages are reachable within fixed weighted-distance thresholds and how quickly coverage saturates as seeds are added.

**E3: Diversity.** Compare topic, language, region, organization type, and graph-community coverage under equal seed budgets.

**E4: Spam resistance.** Inject or identify link farms, reciprocal rings, paid-link clusters, compromised trusted domains, and coordinated multi-domain networks. Measure the ranking gain obtained by attack targets.

**E5: Temporal generalization.** Select seeds using crawl periods \(t_1\) through \(t_n\), then evaluate quality coverage, spam leakage, and seed stability on \(t_{n+1}\).

**E6: Seed compromise.** Compromise one selected seed in simulation and compare nearest-seed scoring with the third-, fourth-, fifth-, and sixth-nearest independent-seed distances.

**E7: Cross-lingual transfer.** Determine whether globally selected seeds systematically underserve smaller language communities and whether constrained selection corrects the imbalance.

### 6.3 Metrics

Primary metrics are:

- quality-weighted coverage;
- spam leakage among pages within a distance threshold;
- precision of short-distance pages;
- marginal coverage per seed;
- topic and language entropy;
- number of independent organizations represented;
- seed-set turnover between crawl periods;
- attack amplification, defined as target-score gain per injected edge; and
- computational cost of candidate generation, selection, and shortest paths.

Results will include confidence intervals obtained through graph-aware or cluster-aware resampling. Statistical tests and effect sizes will be chosen after the dependence structure of the evaluation data is established.

### 6.4 Ablation Studies

The following feature groups will be removed one at a time:

- external reliability labels;
- editorial-link classification;
- ownership independence;
- graph-community independence;
- diversity constraints;
- temporal stability;
- negative or spam evidence; and
- multi-seed corroboration.

The ablations will reveal whether the full system improves robustness because of genuine independent evidence or merely because it contains more features.

## 7. Implementation and Reproducibility Plan

The prototype will expose four reproducible stages:

1. graph and metadata construction;
2. edge and candidate feature computation;
3. constrained seed selection; and
4. multi-source shortest-path ranking and evaluation.

Every selected seed will be accompanied by an evidence record containing its qualifying pages, feature values, organization assignment, graph community, marginal coverage, risk flags, and selection rationale. Dataset versions, crawl dates, code revisions, random seeds, model cards, and exclusion rules will be recorded.

Small-scale experiments can use NetworkX, NetworKit, or graph-tool. Larger experiments will require compressed graph storage and distributed or external-memory shortest-path computation. The final implementation choice will follow dataset-scale benchmarking rather than being fixed in advance.

To support independent replication without publishing a manipulable production seed list, the project should release code, synthetic attack graphs, evaluation procedures, aggregate statistics, and a delayed or sampled research seed set where licensing and abuse constraints permit.

## 8. SEO Interpretation

This model suggests that link value is relational rather than a scalar property attached permanently to a domain. A page may benefit because several short, editorial paths connect it to independent trusted hubs. Another page with a large backlink count may remain weak if those links originate inside redundant, commercially coordinated, or spam-adjacent communities.

For SEO analysis, the relevant questions become:

- Which independent trusted neighborhoods can reach the site?
- Through which editorial pages does that support flow?
- How many organizationally independent paths exist?
- Are the paths short because of genuine editorial curation or manufactured intermediaries?
- Does the site's internal linking distribute external support to important pages?
- Is the link neighborhood stable over time?

The model does not imply that acquiring a link from a presumed seed guarantees ranking. Search relevance, content quality, intent satisfaction, freshness, and many other signals remain outside this experiment. It also does not establish that a current search engine implements the cited patents.

## 9. Threats to Validity

The principal threat is circularity. If quality labels are derived from rankings or link metrics, the experiment may simply reconstruct the system it claims to evaluate. Independent labels and temporal holdouts reduce but do not eliminate this risk.

Web crawls are incomplete and biased toward discoverable, technically accessible pages. Link context extraction can misclassify navigation, sponsorship, and editorial intent. Ownership resolution is also imperfect, especially for private networks, syndication arrangements, and infrastructure shared through service providers.

Trust is socially and culturally contingent. Institutional status can be abused, while new or marginalized sources may lack the historical and graph evidence required by a conservative model. Diversity constraints mitigate this effect but cannot make the choice of trusted references value-neutral.

Finally, patent language describes possible implementations and legal claims, not verified production ranking behavior. Patent analysis can motivate experiments, but it cannot establish how Google or another search engine currently ranks pages.

## 10. Ethical and Security Considerations

A public seed-selection system could become a target map for manipulation. Reporting should therefore emphasize methods and aggregate findings rather than presenting a static list as an authoritative catalogue of sites to influence.

Automated distrust classifications can damage legitimate publishers if treated as factual accusations. Candidate and risk outputs should be framed as model estimates, reviewed before consequential use, and accompanied by uncertainty and appeal mechanisms where applicable.

The study must also evaluate geographic, linguistic, institutional, and economic concentration. A seed set dominated by large English-language publishers may reproduce existing visibility inequalities even if it performs well on aggregate graph metrics.

## 11. Expected Contributions

The intended contributions are:

1. an operational definition separating seed pages, seed sites, and controlling organizations;
2. a programmatic candidate-generation method combining hub utility with independent trust evidence;
3. a diversity- and independence-constrained seed-set objective;
4. a temporal tuning procedure based on marginal coverage and spam leakage;
5. an adversarial evaluation protocol for seed compromise and link-network attacks; and
6. an SEO interpretation grounded in graph paths rather than commercial authority scores.

## 12. Research Agenda

The next phase will replace provisional statements with verified evidence from four source groups:

### Academic Literature

- foundational PageRank and HITS papers;
- TrustRank and inverse PageRank seed-selection research;
- Anti-TrustRank, BadRank, spam mass, and related negative-propagation methods;
- graph label propagation and positive-unlabelled learning;
- influence maximization, facility location, and submodular set cover; and
- temporal and adversarial graph-learning research.

### Patents

- full patent family and citation-chain review for US9165040B1 and US9953049B1;
- Yahoo link-based spam detection and multiple-anchor-set patents;
- Google node-independence patents;
- Microsoft spam-seed and random-walk patents; and
- later patents citing or extending these methods.

### Open-Source Implementations

- TrustRank and Anti-TrustRank implementations;
- webgraph processing and compressed graph libraries;
- Common Crawl host- and page-graph tooling;
- graph-community and ownership-resolution utilities; and
- reproducible link-spam benchmark code.

### Web and Dataset Sources

- Common Crawl graph releases and extraction documentation;
- public web-spam datasets and their licensing conditions;
- domain ownership, infrastructure, and historical-change data;
- multilingual quality-evaluation resources; and
- documented examples of compromised, expired, or repurposed domains.

Each source will be recorded in an evidence table containing the claim supported, source type, publication date, method, dataset, limitations, replication status, and relevance to the proposed algorithm.

## 13. Conclusion

Trusted-seed ranking can reduce the influence of artificial link popularity only if the seeds themselves are selected through a process that is reliable, diverse, independent, and resistant to capture. Raw authority metrics cannot solve this problem because they are derived from the same graph that adversaries seek to manipulate.

This paper proposes a hybrid solution: generate and score candidates programmatically, optimize the collective seed set for quality coverage and diversity, verify high-impact decisions, and continuously tune weights using temporal contribution and risk evidence. The core research question is therefore not which sites look authoritative, but which limited set of independently reliable editorial hubs provides the broadest useful coverage with the smallest manipulation surface.

## Provisional Patent References

These references have been identified for full-text review. Bibliographic formatting and claims will be verified during the research phase.

1. Google LLC. *Producing a Ranking for Pages Using Distances in a Web-Link Graph*. US9953049B1, 2018.
2. Google Inc. *Producing a Ranking for Pages Using Distances in a Web-Link Graph*. US9165040B1, 2015.
3. Yahoo! Inc. *Link-Based Spam Detection*. US2006095416A1, 2006.
4. Yahoo! Inc. *System and Method for Characterizing a Web Page Using Multiple Anchor Sets of Web Pages*. US7912831B2, 2011.
5. Google Inc. *Ranking Nodes in a Linked Database Based on Node Independence*. US8719276B1, 2014.
6. Microsoft Corporation. *Extracting Link Spam Using Random Walks and Spam Seeds*. US2008270549A1, 2008.
7. Yahoo! Inc. *Method for Node Classification and Scoring by Combining Parallel Iterative Scoring Calculation*. US2007179943A1, 2007.
8. *Using Community Annotations as Anchor Text*. US2006294085A1, 2006.
