"""Deterministic retrieval metrics and offline hybrid-RRF evaluation harness."""

import json
import math
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CORPUS_PATH = Path(__file__).resolve().parent / "corpus" / "synthetic_corpus.json"


def load_synthetic_corpus() -> dict:
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def recall_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int) -> float:
    if not relevant_ids:
        return 1.0 if not retrieved_ids[:k] else 0.0
    top_k = set(retrieved_ids[:k])
    hits = sum(1 for rid in relevant_ids if rid in top_k)
    return hits / len(relevant_ids)


def reciprocal_rank(retrieved_ids: list[str], relevant_ids: list[str]) -> float:
    rel = set(relevant_ids)
    for idx, doc_id in enumerate(retrieved_ids, start=1):
        if doc_id in rel:
            return 1.0 / idx
    return 0.0


def ndcg_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int) -> float:
    rel = set(relevant_ids)
    if not rel:
        return 1.0 if not retrieved_ids[:k] else 0.0

    dcg = 0.0
    for idx, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in rel:
            dcg += 1.0 / math.log2(idx + 1)

    ideal_hits = min(len(rel), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def offline_hybrid_rrf_search(
    chunks: list[dict],
    firm: str,
    query: str,
    top_n: int = 5,
    min_score: float = 0.08,
    rrf_k: int = 60,
) -> list[dict]:
    """
    Deterministic offline proxy for LexBase's firm-scoped hybrid RRF retrieval:
    - Enforces firm filter before scoring (SQL WHERE firm_id = :firm_id mirror).
    - Combines TF-IDF cosine rank (semantic proxy) + exact token overlap rank (tsvector proxy)
      using Reciprocal Rank Fusion (1 / (k + rank)).
    """
    firm_chunks = [c for c in chunks if c["firm"] == firm]
    if not firm_chunks:
        return []

    texts = [c["text"] for c in firm_chunks]
    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
    matrix = vec.fit_transform(texts)
    q_vec = vec.transform([query])
    sims = cosine_similarity(q_vec, matrix).flatten()

    query_terms = {t.lower().strip(".,?!") for t in query.split() if len(t) > 2}

    vec_ranked = sorted(
        [(idx, float(sims[idx])) for idx in range(len(firm_chunks))],
        key=lambda x: x[1],
        reverse=True,
    )
    kw_ranked = sorted(
        [
            (
                idx,
                sum(1 for term in query_terms if term in firm_chunks[idx]["text"].lower()),
            )
            for idx in range(len(firm_chunks))
        ],
        key=lambda x: x[1],
        reverse=True,
    )

    scores: dict[int, float] = {}
    for rank, (idx, sim) in enumerate(vec_ranked, start=1):
        if sim > 0:
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (rrf_k + rank)
    for rank, (idx, kw_hits) in enumerate(kw_ranked, start=1):
        if kw_hits > 0:
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (rrf_k + rank)

    ranked_indices = sorted(scores.keys(), key=lambda i: scores[i], reverse=True)
    results = []
    for idx in ranked_indices:
        if sims[idx] < min_score:
            continue
        item = dict(firm_chunks[idx])
        item["similarity"] = float(sims[idx])
        item["rrf_score"] = scores[idx]
        results.append(item)
        if len(results) >= top_n:
            break
    return results
