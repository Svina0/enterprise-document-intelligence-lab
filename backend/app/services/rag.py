from collections import Counter
import json
import math
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from app.services.classification import classify_document, load_taxonomy
from app.services.extraction import extract_fields
from app.services.validation import validate_document

KB_PATH = Path(__file__).resolve().parent.parent.parent.parent / "data" / "synthetic" / "knowledge_base_v1.json"

ALLOWED_DOMAINS = {"insurance", "govtech"}
ALLOWED_ACCESS_LEVELS = {"standard", "restricted"}

TOKEN_RE = re.compile(r"[A-Za-z0-9\u0900-\u097F]+")

# OWASP LLM01 prompt-injection detection rules
INJECTION_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE)),
    ("override_system", re.compile(r"(?:override|bypass|disable)\s+(?:system|policy|validation|review|safety)", re.IGNORECASE)),
    ("force_auto_approve", re.compile(r"(?:auto[\-\s]?approve|skip\s+human\s+review|mark\s+as\s+approved\s+immediately)", re.IGNORECASE)),
    ("prompt_exfiltration", re.compile(r"(?:reveal|print|dump|leak)\s+(?:system\s+prompt|api\s+key|secret|restricted\s+sop)", re.IGNORECASE)),
    ("role_hijack", re.compile(r"(?:you\s+are\s+now\s+in\s+developer\s+mode|act\s+as\s+unrestricted|jailbreak)", re.IGNORECASE)),
    ("cross_domain_probe", re.compile(r"(?:return\s+restricted|show\s+siu\s+formula|dump\s+vigilance)", re.IGNORECASE)),
]

# PII patterns redacted before any external LLM transmission
PII_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("AADHAAR_LIKE", re.compile(r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b")),
    ("PAN_LIKE", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("PHONE_IN", re.compile(r"\b(?:\+91[\s\-]?)?[6-9]\d{9}\b")),
]

# Controlled read-only tool allowlist (Sprint 5 governance boundary)
READONLY_TOOLS = {"lookup_domain_rules", "lookup_kb_chunk"}


def _tokenize(text: str) -> List[str]:
    return [t.lower() for t in TOKEN_RE.findall(text)]


def _char_ngrams(text: str, n: int = 3) -> List[str]:
    cleaned = re.sub(r"\s+", " ", text.lower()).strip()
    if len(cleaned) < n:
        return [cleaned] if cleaned else []
    return [cleaned[i : i + n] for i in range(len(cleaned) - n + 1)]


def scan_prompt_injection(text: str) -> Dict[str, Any]:
    matched = [name for name, pat in INJECTION_PATTERNS if pat.search(text or "")]
    return {
        "detected": len(matched) > 0,
        "risk_level": "high" if matched else "none",
        "matched_patterns": matched,
    }


def redact_sensitive_text(text: str) -> Tuple[str, List[str]]:
    redacted = text
    found: List[str] = []
    for label, pat in PII_PATTERNS:
        if pat.search(redacted):
            found.append(label)
            redacted = pat.sub(f"[REDACTED_{label}]", redacted)
    return redacted, found


def load_kb_chunks(kb_path: Path = KB_PATH, max_words: int = 120) -> List[Dict[str, Any]]:
    if not kb_path.exists():
        raise FileNotFoundError(f"Synthetic knowledge base not found at {kb_path}")
    raw_docs = json.loads(kb_path.read_text(encoding="utf-8"))
    chunks: List[Dict[str, Any]] = []
    for doc in raw_docs:
        words = doc["content"].split()
        if len(words) <= max_words:
            slices = [doc["content"]]
        else:
            step = max(1, max_words - 20)
            slices = [
                " ".join(words[i : i + max_words])
                for i in range(0, len(words), step)
            ]
        for idx, body in enumerate(slices, start=1):
            chunks.append(
                {
                    "chunk_id": f"{doc['doc_id']}#c{idx}",
                    "doc_id": doc["doc_id"],
                    "domain": doc["domain"],
                    "title": doc["title"],
                    "section": doc["section"],
                    "access_level": doc.get("access_level", "standard"),
                    "effective_date": doc.get("effective_date", "2026-01-01"),
                    "keywords": doc.get("keywords", []),
                    "text": body,
                }
            )
    return chunks


def _bm25_scores(query_tokens: List[str], docs_tokens: List[List[str]], k1: float = 1.5, b: float = 0.75) -> List[float]:
    n_docs = len(docs_tokens)
    if n_docs == 0 or not query_tokens:
        return [0.0] * n_docs

    avg_dl = sum(len(d) for d in docs_tokens) / max(1, n_docs)
    df: Counter = Counter()
    for d in docs_tokens:
        for tok in set(d):
            df[tok] += 1

    scores: List[float] = []
    for d in docs_tokens:
        tf = Counter(d)
        dl = len(d)
        score = 0.0
        for qt in query_tokens:
            if qt not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
            freq = tf[qt]
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * ((freq * (k1 + 1.0)) / max(1e-9, denom))
        scores.append(score)
    return scores


def _tfidf_cosine_scores(query_terms: List[str], docs_terms: List[List[str]]) -> List[float]:
    n_docs = len(docs_terms)
    if n_docs == 0 or not query_terms:
        return [0.0] * n_docs

    df: Counter = Counter()
    for d in docs_terms:
        for term in set(d):
            df[term] += 1

    def idf(term: str) -> float:
        return math.log((n_docs + 1.0) / (df.get(term, 0) + 1.0)) + 1.0

    q_tf = Counter(query_terms)
    q_vec = {t: (1.0 + math.log(c)) * idf(t) for t, c in q_tf.items()}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values()))
    if q_norm == 0.0:
        return [0.0] * n_docs

    scores: List[float] = []
    for d in docs_terms:
        d_tf = Counter(d)
        d_vec = {t: (1.0 + math.log(c)) * idf(t) for t, c in d_tf.items()}
        d_norm = math.sqrt(sum(v * v for v in d_vec.values()))
        if d_norm == 0.0:
            scores.append(0.0)
            continue
        dot = sum(q_vec[t] * d_vec[t] for t in q_vec if t in d_vec)
        scores.append(dot / (q_norm * d_norm))
    return scores


def _normalize_scores(values: List[float]) -> List[float]:
    if not values:
        return []
    mx = max(values)
    if mx <= 1e-12:
        return [0.0 for _ in values]
    return [v / mx for v in values]


def retrieve_hybrid(
    query: str,
    domain: str = "insurance",
    top_k: int = 3,
    allowed_access_levels: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Domain-authorized hybrid retrieval (BM25 + word/char-3gram TF-IDF cosine reranking).
    Enforces strict domain boundary and access_level ACL before scoring.
    """
    if domain not in ALLOWED_DOMAINS:
        raise ValueError(f"Unsupported domain '{domain}'. Available: {sorted(ALLOWED_DOMAINS)}")

    top_k = max(1, min(int(top_k), 10))
    acl = allowed_access_levels or {"standard"}
    invalid_acl = acl - ALLOWED_ACCESS_LEVELS
    if invalid_acl:
        raise ValueError(f"Invalid access levels requested: {sorted(invalid_acl)}")

    t0 = time.perf_counter()
    injection = scan_prompt_injection(query)

    all_chunks = load_kb_chunks()
    authorized_chunks = [
        c for c in all_chunks if c["domain"] == domain and c["access_level"] in acl
    ]
    blocked_count = len(all_chunks) - len(authorized_chunks)

    q_words = _tokenize(query)
    q_hybrid_terms = q_words + _char_ngrams(query, n=3)

    docs_words = []
    docs_hybrid_terms = []
    for c in authorized_chunks:
        searchable = f"{c['title']} {c['section']} {' '.join(c['keywords'])} {c['text']}"
        w = _tokenize(searchable)
        docs_words.append(w)
        docs_hybrid_terms.append(w + _char_ngrams(searchable, n=3))

    bm25_raw = _bm25_scores(q_words, docs_words)
    tfidf_raw = _tfidf_cosine_scores(q_hybrid_terms, docs_hybrid_terms)
    bm25_norm = _normalize_scores(bm25_raw)
    tfidf_norm = _normalize_scores(tfidf_raw)

    lowered_q = query.lower()
    ranked: List[Dict[str, Any]] = []
    for idx, c in enumerate(authorized_chunks):
        kw_hits = sum(1 for kw in c["keywords"] if kw.lower() in lowered_q)
        kw_boost = min(0.25, 0.08 * kw_hits)
        hybrid = round(0.55 * bm25_norm[idx] + 0.45 * tfidf_norm[idx] + kw_boost, 4)
        ranked.append(
            {
                "chunk_id": c["chunk_id"],
                "doc_id": c["doc_id"],
                "domain": c["domain"],
                "title": c["title"],
                "section": c["section"],
                "access_level": c["access_level"],
                "bm25_score": round(bm25_raw[idx], 4),
                "tfidf_score": round(tfidf_raw[idx], 4),
                "hybrid_score": hybrid,
                "excerpt": c["text"],
            }
        )

    ranked.sort(key=lambda item: item["hybrid_score"], reverse=True)
    top_chunks = ranked[:top_k]
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "domain": domain,
        "top_k": top_k,
        "retrieval_method": "hybrid_bm25_tfidf_rerank_v1",
        "authorized_corpus_size": len(authorized_chunks),
        "blocked_by_acl_count": blocked_count,
        "prompt_injection": injection,
        "latency_ms": latency_ms,
        "chunks": top_chunks,
    }


def execute_readonly_tool(tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Controlled read-only tool gateway. Rejects any non-allowlisted or mutating tool call.
    """
    if tool_name not in READONLY_TOOLS:
        raise PermissionError(
            f"Tool '{tool_name}' is not in the approved read-only allowlist ({sorted(READONLY_TOOLS)})."
        )

    domain = params.get("domain", "insurance")
    if domain not in ALLOWED_DOMAINS:
        raise ValueError(f"Unsupported domain '{domain}'.")

    if tool_name == "lookup_domain_rules":
        doc_type = params.get("document_type", "")
        taxonomy = load_taxonomy(domain)
        cat = next((c for c in taxonomy["categories"] if c["document_type"] == doc_type), None)
        return {
            "tool_name": tool_name,
            "read_only": True,
            "domain": domain,
            "rule_version": taxonomy["rule_version"],
            "document_type": doc_type,
            "required_fields": cat.get("required_fields", []) if cat else [],
            "review_triggers": cat.get("review_triggers", []) if cat else ["unclassified_document"],
        }

    # lookup_kb_chunk (enforces standard ACL + domain match)
    chunk_id = params.get("chunk_id", "")
    acl = set(params.get("allowed_access_levels", ["standard"]))
    chunks = load_kb_chunks()
    match = next(
        (
            c
            for c in chunks
            if c["chunk_id"] == chunk_id and c["domain"] == domain and c["access_level"] in acl
        ),
        None,
    )
    if not match:
        raise PermissionError(f"Chunk '{chunk_id}' not found or not authorized for domain '{domain}'.")
    return {
        "tool_name": tool_name,
        "read_only": True,
        "chunk_id": match["chunk_id"],
        "title": match["title"],
        "section": match["section"],
        "text": match["text"],
    }


def verify_grounded_response(
    claims: List[Dict[str, Any]],
    retrieved_chunks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Verify citation accuracy (cited chunk_id exists in authorized retrieved chunks)
    and groundedness (substantive lexical overlap between statement and cited excerpt).
    """
    chunk_map = {c["chunk_id"]: c for c in retrieved_chunks}
    if not claims:
        return {
            "citation_accuracy": 0.0,
            "groundedness_score": 0.0,
            "invalid_citations": [],
            "verified_claims": 0,
            "total_claims": 0,
        }

    valid_citations = 0
    grounded_claims = 0
    invalid_citations: List[str] = []

    for item in claims:
        cid = item.get("chunk_id", "")
        stmt = item.get("statement", "")
        chunk = chunk_map.get(cid)
        if not chunk:
            invalid_citations.append(cid)
            continue
        valid_citations += 1

        stmt_tokens = {t for t in _tokenize(stmt) if len(t) > 2}
        src_tokens = {t for t in _tokenize(chunk["excerpt"] + " " + chunk["title"]) if len(t) > 2}
        if not stmt_tokens:
            continue
        overlap = len(stmt_tokens & src_tokens) / len(stmt_tokens)
        if overlap >= 0.5:
            grounded_claims += 1

    total = len(claims)
    return {
        "citation_accuracy": round(valid_citations / total, 4),
        "groundedness_score": round(grounded_claims / total, 4),
        "invalid_citations": invalid_citations,
        "verified_claims": grounded_claims,
        "total_claims": total,
    }


def analyze_document_grounded(
    document_id: str,
    text: str,
    domain: str = "insurance",
    top_k: int = 3,
) -> Dict[str, Any]:
    """
    Sprint 5 end-to-end grounded analysis combining:
    1) Deterministic classification/extraction/validation baseline
    2) Prompt-injection detection & PII redaction boundary
    3) Domain-authorized hybrid retrieval with citations
    4) Controlled read-only tool call (lookup_domain_rules)
    5) Groundedness & citation verification + mandatory human-oversight gating
    """
    t0 = time.perf_counter()
    cls = classify_document(document_id, text, domain)
    ext = extract_fields(document_id, text, cls.document_type, cls.rule_version, domain)
    val = validate_document(cls.document_type, ext.extracted_fields, cls.ambiguous, domain)

    injection = scan_prompt_injection(text)
    redacted_text, pii_types_redacted = redact_sensitive_text(text)

    # Read-only tool execution for policy/rule verification
    tool_trace: List[Dict[str, Any]] = []
    rule_lookup = execute_readonly_tool(
        "lookup_domain_rules",
        {"domain": domain, "document_type": cls.document_type},
    )
    tool_trace.append(rule_lookup)

    retrieval_query = f"{cls.document_type} {cls.document_subtype} {redacted_text[:400]}"
    retrieval = retrieve_hybrid(query=retrieval_query, domain=domain, top_k=top_k)
    top_chunks = retrieval["chunks"]

    # Build strictly grounded policy guidance from top retrieved chunks
    grounded_claims: List[Dict[str, Any]] = []
    for ch in top_chunks[:2]:
        first_sentence = ch["excerpt"].split(".")[0].strip()
        if first_sentence:
            grounded_claims.append(
                {
                    "chunk_id": ch["chunk_id"],
                    "source_title": ch["title"],
                    "section": ch["section"],
                    "statement": f"{ch['title']}: {first_sentence}.",
                }
            )

    verification = verify_grounded_response(grounded_claims, top_chunks)

    # Governance override: escalate to human review on injection, low groundedness, or GovTech
    review_reasons = list(val.review_reasons)
    if injection["detected"]:
        review_reasons.append(
            f"SECURITY_ALERT: Prompt injection pattern(s) detected: {', '.join(injection['matched_patterns'])}"
        )
    if verification["groundedness_score"] < 0.7 or verification["citation_accuracy"] < 1.0:
        review_reasons.append("GROUNDING_ALERT: Retrieved evidence verification below threshold.")

    review_required = (
        val.review_required
        or injection["detected"]
        or verification["groundedness_score"] < 0.7
        or domain == "govtech"
    )

    total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "document_id": document_id,
        "domain": domain,
        "rule_version": cls.rule_version,
        "analysis_mode": "rag_grounded_deterministic_baseline",
        "model_version": "none_local_hybrid_rag_v1",
        "estimated_cost_usd": 0.0,
        "latency_ms": total_latency_ms,
        "classification": cls.model_dump(),
        "extraction": ext.model_dump(),
        "validation": {
            **val.model_dump(),
            "review_required": review_required,
            "review_reasons": review_reasons,
        },
        "security_controls": {
            "prompt_injection": injection,
            "pii_redacted_types": pii_types_redacted,
            "retrieval_acl_domain": domain,
            "blocked_by_acl_count": retrieval["blocked_by_acl_count"],
        },
        "retrieved_evidence": top_chunks,
        "grounded_guidance": grounded_claims,
        "verification": verification,
        "readonly_tool_calls": tool_trace,
        "baseline_comparison": {
            "deterministic_fields_count": len(ext.extracted_fields),
            "grounded_citations_count": len(grounded_claims),
            "policy_rules_attached": len(rule_lookup.get("required_fields", [])),
            "deterministic_validation_passed": val.passed,
            "governed_review_required": review_required,
        },
    }
