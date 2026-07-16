#!/usr/bin/env python3
"""
entity_attribute_scanner.py
Discover must-have attributes for any entity using Google Suggest + Wikidata.

Based on Google patents: US-10185751 (attribute ranking via query counts),
US-8005842 (natural-language query form = higher weight), US-12547607 (schema markup).

Usage:
  python tmp/entity_attribute_scanner.py "Elon Musk"
  python tmp/entity_attribute_scanner.py "plumber" --is-type
  python tmp/entity_attribute_scanner.py "Tesla Model 3" --category "electric car"
  python tmp/entity_attribute_scanner.py "ServerScale" --category "web hosting company"
"""

import argparse
import json
import sys
import httpx
from functools import lru_cache

UA = "EntityAttributeScanner/1.0 (seo.adrian.delrosario@gmail.com)"
HEADERS = {"User-Agent": UA}
TIMEOUT = 12

# ─── NLP classifier ────────────────────────────────────────────────────────────

# Structural patterns: checked before NLP (fast path, no model needed)
_STRUCTURAL_NOISE = frozenset({"seo company", "seo services", "oc seo"})

# Pop-culture/novelty terms NLP can't distinguish from real attributes
_HARD_NOISE = frozenset({
    "memes", "meme", "drawing", "outfit", "costume", "socks",
    "funny", "jokes", "wallpaper", "anime",
})

_LOC_ENT_LABELS = frozenset({"GPE", "LOC"})
_SPATIAL_TOKENS = frozenset({"in", "near", "at", "from", "of", "the", "a", "an"})

# spaCy sometimes mislabels language names and platforms as GPE — exclude from location routing
_NOT_A_PLACE = frozenset({
    "hindi", "urdu", "punjabi", "malay", "swahili", "tagalog",
    "linkedin", "facebook", "instagram", "twitter", "youtube", "reddit", "quora",
})

_NLP = None

def _get_nlp():
    global _NLP
    if _NLP is None:
        import spacy
        print("  [nlp] Loading en_core_web_lg…", end=" ", flush=True, file=sys.stderr)
        _NLP = spacy.load("en_core_web_lg")
        print("ready", file=sys.stderr)
    return _NLP

@lru_cache(maxsize=4096)
def nlp_classify(text: str) -> str:
    """
    Classify a stripped autocomplete suggestion.
    Returns: 'location' | 'noise' | 'attribute'
    - location  → assign to Location & Service Area cluster
    - noise     → discard entirely
    - attribute → run keyword cluster matching
    """
    low = text.strip().lower()
    if not low:
        return "noise"

    # Fast: structural competitor searches
    if any(frag in low for frag in _STRUCTURAL_NOISE):
        return "noise"

    # Fast: hard-coded pop-culture noise
    if low in _HARD_NOISE:
        return "noise"

    # Fast: spatial proximity
    if low in ("near me", "nearby"):
        return "location"

    nlp = _get_nlp()
    doc = nlp(low)
    tokens = [t for t in doc if not t.is_space and not t.is_punct]
    if not tokens:
        return "noise"

    ent_labels = {e.label_ for e in doc.ents}

    # GPE/LOC present and non-location content is minimal → location query
    # Filter out known spaCy GPE false positives (language names, platforms)
    if _LOC_ENT_LABELS & ent_labels:
        real_loc_ents = [e for e in doc.ents if e.label_ in _LOC_ENT_LABELS and e.text.lower() not in _NOT_A_PLACE]
        if real_loc_ents:
            loc_idx = {t.i for ent in real_loc_ents for t in ent}
            spatial_idx = {t.i for t in tokens if t.lower_ in _SPATIAL_TOKENS}
            non_loc = [t for t in tokens if t.i not in loc_idx and t.i not in spatial_idx]
            if len(non_loc) <= 1:
                return "location"

    # All content tokens are unrecognized proper nouns → likely foreign word or city
    # (catches Dutch/Polish terms that spaCy doesn't know)
    content = [t for t in tokens if not t.is_stop]
    if content and all(t.pos_ in ("PROPN", "X") for t in content) and not ent_labels:
        return "noise"

    return "attribute"

def _is_informational(attr: str) -> bool:
    return nlp_classify(attr) != "noise"

# ─── Wikidata property filter ──────────────────────────────────────────────────

_SKIP_LABEL_FRAGMENTS = {
    " id", "identifier", " id)", "freebase", "viaf", "imdb",
    "rotten tomatoes", "filmportal", "c-span", "fast id", "ted speaker",
    "commons category", "topic's main category", "notable names database",
    "instagram username", "x (twitter) username", "cluster id",
    "ipa transcription", "instance of", "occupation",
}

def _is_content_property(label: str) -> bool:
    low = label.lower()
    return not any(frag in low for frag in _SKIP_LABEL_FRAGMENTS)


# ─── Clustering ────────────────────────────────────────────────────────────────

# Checked in order — first keyword match wins.
_CLUSTER_DEFS: list[tuple[str, list[str]]] = [
    ("Pricing & Rates",       ["salary", "rate ", "rates", "hourly", "price", "cost", "fee ", "fees",
                                "quotation", "pay ", "earning", "income", "charge", "budget"]),
    ("Financial & Assets",    ["net worth", "wealth", " worth", "assets", "rich", "billionaire",
                                "trillionaire", "millionaire", "revenue", "profit", "valuation",
                                "funding", "investment", "money"]),
    ("Personal Info",         ["age", "wife", "spouse", "husband", "children", "child", "son",
                                "daughter", "family", "house", "home", "real name", "full name",
                                "born", "birthday", "height", "weight", "nationality", "religion",
                                "ethnicity", "parents", "mother", "father", "sibling", "married",
                                "girlfriend", "boyfriend", "partner", "iq ", "iq"]),
    ("Biography & Career",    ["known for", "doing now", "biography", "early life", "history",
                                "achievements", "career", "background", "famous", "legacy",
                                "life story", "founded", "started"]),
    ("Industries Served",     ["for lawyer", "for saas", "for account", "for law firm", "for plastic",
                                "for dentist", "for doctor", "for restaurant", "for real estate",
                                "for ecommerce", "for agency", "for startup", "for clinic", "for hotel",
                                "for ngo", "b2b", "for msp", "for cafe", "for medical", "for pharma",
                                "for finance", "for insurance", "for tech", "for retailer"]),
    ("Role & Definition",     ["what is", "what do they do", "what does", "role", "full form",
                                "definition", "duties", "responsibilities", "description", "who is",
                                "how does"]),
    ("Hiring & Career",       ["job description", "jobs", "job ", "hiring", "vacancy", "remote",
                                "freelancer", "entry level", "qualification", "education requirement",
                                "interview", "work from home", "work from", "employment", "career",
                                "recruit", "work ", "upwork", "fiverr"]),
    ("Platforms & Reputation",["linkedin", "reddit", "youtube", "recommendation", "review ",
                                "website", "clutch", "quora", "twitter", "instagram", "portfolio"]),
    ("Training & Learning",   ["training", "course", "certification", "learn ", "study", "bootcamp",
                                "education", "how to become"]),
    ("Services & Niches",     ["ppc", "saas ", "digital market", "wordpress", "wix", "content",
                                "technical", "local seo", "ecommerce", "marketing", "consulting",
                                "specialist", "expert", "web ", "seo services", "seo company"]),
    ("Location & Service Area",["near me", " london", " sydney", " toronto", " manchester",
                                 " birmingham", " dubai", " singapore", " melbourne", " chicago",
                                 " los angeles", " vancouver", " perth", " brisbane", " auckland",
                                 " new york", " nyc", " houston", " dallas", " denver", " nashville",
                                 " tampa", " ottawa", " leeds", " bristol", " brighton", " essex",
                                 " kent", " yorkshire", " oxford", " reading", " leicester",
                                 " liverpool", " newcastle", " nottingham", " folkestone",
                                 "in india", "in uk", "in us", "in uae", "in australia",
                                 "in pakistan", "in bangladesh", "in canada", " uk", " uae",
                                 " usa", " australia", " india", " pakistan", " malaysia",
                                 " singapore", " japan", " kenya", " nigeria", " ghana"]),
]


def cluster_attrs(attrs: list[str]) -> dict[str, list[str]]:
    from collections import defaultdict
    buckets: dict[str, list[str]] = defaultdict(list)
    for attr in attrs:
        # NLP location detection — catches any city/country without a hardcoded list
        if nlp_classify(attr) == "location":
            buckets["Location & Service Area"].append(attr)
            continue
        low = attr.lower()
        placed = False
        for label, keywords in _CLUSTER_DEFS:
            if label == "Location & Service Area":
                # Space-prefixed kws match mid-string (" manchester" in "in manchester")
                # Strip-compare catches bare city names ("manchester" == " manchester".strip())
                matches = any(
                    (kw.strip() == low if kw.startswith(" ") else kw in low)
                    for kw in keywords
                )
            else:
                matches = any(kw in low for kw in keywords)
            if matches:
                buckets[label].append(attr)
                placed = True
                break
        if not placed:
            buckets["Other"].append(attr)
    return dict(buckets)


# ─── Google Suggest ────────────────────────────────────────────────────────────

import time

_ALPHA = "abcdefghijklmnopqrstuvwxyz"

def google_suggest(query: str, geo: str = "us") -> list[str]:
    try:
        resp = httpx.get(
            "https://suggestqueries.google.com/complete/search",
            params={"client": "firefox", "q": query, "hl": "en", "gl": geo},
            headers=HEADERS,
            timeout=TIMEOUT,
            follow_redirects=True,
        )
        data = resp.json()
        return data[1] if len(data) > 1 else []
    except Exception as e:
        print(f"  [warn] suggest failed for '{query}': {e}", file=sys.stderr)
        return []

def google_suggest_expanded(seed: str, geo: str = "us", delay: float = 0.05) -> list[str]:
    """Alphabet expansion: seed + a–z to surface the full attribute set (~270 suggestions)."""
    seen: set[str] = set()
    results: list[str] = []

    queries = [seed + " "] + [seed + " " + c for c in _ALPHA]
    for i, q in enumerate(queries):
        hits = google_suggest(q, geo=geo)
        for h in hits:
            if h not in seen:
                seen.add(h)
                results.append(h)
        if i < len(queries) - 1:
            time.sleep(delay)

    return results

def strip_prefix(prefix: str, suggestions: list[str]) -> list[str]:
    prefix_low = prefix.lower().rstrip()
    attrs = []
    for s in suggestions:
        s = s.strip()
        if s.lower().startswith(prefix_low):
            attr = s[len(prefix):].strip(" -–")
            if attr:
                attrs.append(attr)
        else:
            attrs.append(s)
    return attrs


# ─── Wikidata ──────────────────────────────────────────────────────────────────

def _wd_get(params: dict) -> dict:
    resp = httpx.get(
        "https://www.wikidata.org/w/api.php",
        params={**params, "format": "json"},
        headers=HEADERS,
        timeout=TIMEOUT,
        follow_redirects=True,
    )
    resp.raise_for_status()
    return resp.json()

def wikidata_search(name: str) -> tuple[str | None, str, str]:
    """Return (QID, label, description) or (None, name, '') if not found."""
    try:
        data = _wd_get({"action": "wbsearchentities", "search": name, "language": "en", "limit": 1})
        hits = data.get("search", [])
        if not hits:
            return None, name, ""
        top = hits[0]
        return top["id"], top.get("label", name), top.get("description", "")
    except Exception as e:
        print(f"  [warn] Wikidata search failed: {e}", file=sys.stderr)
        return None, name, ""

def _resolve_qids_to_labels(qids: list[str]) -> dict[str, str]:
    if not qids:
        return {}
    data = _wd_get({
        "action": "wbgetentities",
        "ids": "|".join(qids[:50]),
        "props": "labels",
        "languages": "en",
    })
    return {
        qid: ent.get("labels", {}).get("en", {}).get("value", qid)
        for qid, ent in data.get("entities", {}).items()
    }

def _claim_qids(claim_list: list) -> list[str]:
    out = []
    for c in claim_list:
        if c.get("mainsnak", {}).get("snaktype") == "value":
            val = c["mainsnak"]["datavalue"]["value"]
            if isinstance(val, dict) and "id" in val:
                out.append(val["id"])
    return out

def wikidata_entity_info(qid: str) -> dict:
    """Return category seeds + content properties for an entity."""
    try:
        data = _wd_get({"action": "wbgetentities", "ids": qid, "props": "claims"})
        claims = data["entities"][qid].get("claims", {})

        p31_qids = _claim_qids(claims.get("P31", []))   # instance of
        p106_qids = _claim_qids(claims.get("P106", []))  # occupation (persons)

        # Resolve P31 + P106 to human-readable labels (these become category seeds)
        type_labels = _resolve_qids_to_labels(p31_qids)
        occ_labels = _resolve_qids_to_labels(p106_qids[:4])

        is_person = "Q5" in p31_qids

        # Pick category seeds: for persons use occupations; for things use P31 labels
        if is_person:
            category_seeds = list(occ_labels.values())
        else:
            category_seeds = [v for v in type_labels.values() if v.lower() != "human"]

        # Content properties (Tier 2): all PIDs minus internal/ID ones
        prop_pids = [p for p in claims.keys() if p not in ("P31", "P106")][:40]
        prop_labels_raw = _resolve_qids_to_labels(prop_pids)
        content_props = {
            label: pid
            for pid, label in prop_labels_raw.items()
            if _is_content_property(label)
        }

        # Also add the resolved occupation/instance-of as content props
        if is_person:
            content_props["occupation"] = "P106"
            content_props["instance of"] = "P31"

        return {
            "is_person": is_person,
            "category_seeds": category_seeds,
            "content_props": content_props,
        }
    except Exception as e:
        print(f"  [warn] Wikidata entity info failed: {e}", file=sys.stderr)
        return {"is_person": False, "category_seeds": [], "content_props": {}}


_CLUSTER_ORDER = [label for label, _ in _CLUSTER_DEFS] + ["Other"]

def _print_clusters(clusters: dict[str, list[str]]) -> None:
    for name in _CLUSTER_ORDER:
        items = clusters.get(name)
        if not items:
            continue
        print(f"\n  ▸ {name} ({len(items)})")
        for item in items:
            print(f"      • {item}")


# ─── Scanner ───────────────────────────────────────────────────────────────────

def scan(entity: str, category_override: str | None = None, is_type: bool = False, geo: str = "us", expand: bool = False):
    SEP = "━" * 56
    HDR = "═" * 56

    print(f"\n{HDR}")
    print(f"  ENTITY ATTRIBUTE SCANNER")
    print(f"  Entity: {entity}")
    print(f"{HDR}\n")

    # ── Step 1: Wikidata lookup (skip if entity IS a type)
    qid = label = description = None
    category_seeds = []
    content_props = {}

    if not is_type:
        print("► Looking up Wikidata…")
        qid, label, description = wikidata_search(entity)
        if qid:
            print(f"  Found: {label} — {description} ({qid})")
            info = wikidata_entity_info(qid)
            category_seeds = info["category_seeds"]
            content_props = info["content_props"]
            print(f"  Auto-detected category seeds: {', '.join(category_seeds) or 'none'}")
        else:
            print("  Not found on Wikidata — use --category to set manually.")

    if category_override:
        category_seeds = [category_override]
        print(f"  Category override: {category_override}")
    elif is_type:
        category_seeds = [entity]

    # ── Step 2: Tier 1 — category-level attributes (Claim 4 from US-10185751)
    mode_label = "alphabet-expanded" if expand else "top-10"
    print(f"\n► Fetching Tier 1 (category-level autocomplete, {mode_label})…")
    tier1_attrs: list[str] = []
    tier1_seen: set[str] = set()

    for seed in category_seeds[:3]:  # cap at 3 category seeds to avoid rate limit
        if expand:
            raw = google_suggest_expanded(seed, geo=geo)
        else:
            raw = google_suggest(seed + " ", geo=geo)
        suggestions = raw
        attrs = [a for a in strip_prefix(seed, suggestions) if _is_informational(a)]
        for a in attrs:
            key = a.lower()
            if key not in tier1_seen and len(a) > 1:
                tier1_seen.add(key)
                tier1_attrs.append((a, seed))
        print(f"  '{seed}': {len(attrs)} informational suggestions")

    # ── Step 3: Tier 3 — entity-specific (skip if entity IS a type)
    tier3_attrs: list[str] = []
    if not is_type:
        print(f"\n► Fetching Tier 3 (entity-specific autocomplete)…")
        if expand:
            e_suggestions = google_suggest_expanded(entity, geo=geo)
        else:
            e_suggestions = google_suggest(entity + " ", geo=geo)
        e_attrs = [a for a in strip_prefix(entity, e_suggestions) if _is_informational(a)]

        # Also: question-form queries (Claim 19 US-8005842 — natural language = higher weight)
        q_seed = f"what is {entity}"
        if expand:
            q_suggestions = google_suggest_expanded(q_seed, geo=geo)
        else:
            q_suggestions = google_suggest(q_seed + " ", geo=geo)
        q_attrs = [a for a in strip_prefix(q_seed + " ", q_suggestions) if _is_informational(a)]

        tier3_seen: set[str] = set()
        for a in e_attrs + q_attrs:
            key = a.lower()
            if key not in tier3_seen and len(a) > 1:
                tier3_seen.add(key)
                tier3_attrs.append(a)
        print(f"  '{entity}': {len(e_attrs)} suggestions")
        print(f"  'what is {entity}': {len(q_attrs)} suggestions")

    # ── Output ──────────────────────────────────────────────────────────────────
    print(f"\n\n{HDR}")
    print(f"  RESULTS: {entity.upper()}")
    if description:
        print(f"  {description}")
    if qid:
        print(f"  https://www.wikidata.org/wiki/{qid}")
    print(HDR)

    print(f"\n{SEP}")
    if category_seeds:
        print(f"TIER 1 — CATEGORY-LEVEL  (seed: {', '.join(category_seeds[:3])})")
    else:
        print("TIER 1 — CATEGORY-LEVEL")
    print("Write these first — Google applies them to ANY entity of this type")
    print(SEP)
    if tier1_attrs:
        t1_flat = [a for a, _ in tier1_attrs]
        t1_clusters = cluster_attrs(t1_flat)
        _print_clusters(t1_clusters)
    else:
        print("  (none — try --category to specify the entity type)")

    if content_props:
        print(f"\n{SEP}")
        print("TIER 2 — KNOWLEDGE GRAPH SCHEMA (Wikidata properties)")
        print("Add schema.org markup for these — direct KG attribute submission")
        print(SEP)
        for prop_label, pid in list(content_props.items())[:20]:
            print(f"  • {prop_label}  [{pid}]")

    if tier3_attrs:
        print(f"\n{SEP}")
        print("TIER 3 — ENTITY-SPECIFIC SIGNALS")
        print("What people search specifically about THIS entity")
        print("(includes question-form queries — weighted higher by Google's patent US-8005842)")
        print(SEP)
        t3_clusters = cluster_attrs(tier3_attrs)
        _print_clusters(t3_clusters)

    print(f"\n{SEP}")
    print("CONTENT CHECKLIST")
    print(SEP)
    print("  1. Cover ALL Tier 1 attributes → these are the default 'expected' attributes")
    print("  2. Use question-form headings (e.g. 'What is X's Y?' not just 'Y')")
    print("  3. Add schema.org markup for Tier 2 properties → direct KG signal")
    print("  4. Cover Tier 3 details → cements this entity's unique KG node")
    print("  5. Semantic neighbourhood: cover related terms, not just exact attribute words")
    if qid:
        print(f"\n  Wikidata: https://www.wikidata.org/wiki/{qid}")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="Discover must-have attributes for any entity (free, no API key required)"
    )
    parser.add_argument("entity", help="Entity name, e.g. 'Elon Musk', 'Tesla Model 3', 'plumber'")
    parser.add_argument(
        "--category", dest="category",
        help="Override the auto-detected entity type/category, e.g. 'electric vehicle', 'tech entrepreneur'"
    )
    parser.add_argument(
        "--is-type", action="store_true",
        help="The entity IS a category (e.g. 'plumber', 'SEO consultant') — skip Wikidata, run category autocomplete directly"
    )
    parser.add_argument(
        "--geo", default="us",
        help="Google market to target for autocomplete (default: us). Use 'gb' for UK, 'au' for Australia, etc."
    )
    parser.add_argument(
        "--expand", action="store_true",
        help="Alphabet expansion: append a–z to every seed query (~27× more suggestions). Slower (~30s) but comprehensive."
    )
    args = parser.parse_args()
    scan(args.entity, category_override=args.category, is_type=args.is_type, geo=args.geo, expand=args.expand)


if __name__ == "__main__":
    main()
