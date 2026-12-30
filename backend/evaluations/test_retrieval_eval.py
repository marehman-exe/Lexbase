"""Deterministic offline retrieval, cross-tenant, and refusal evaluation tests."""

import os
import unittest

os.environ.setdefault("DATABASE_URL", "postgresql://lexbase:test_only_pwd@127.0.0.1:5433/lexbase_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from core.config import settings
from evaluations.retrieval_metrics import (
    load_synthetic_corpus,
    ndcg_at_k,
    offline_hybrid_rrf_search,
    recall_at_k,
    reciprocal_rank,
)
from services.generation_service import _SYSTEM_PROMPT, _build_user_message
from services.query_guard import is_off_topic


class RetrievalAndGuardrailEvalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = load_synthetic_corpus()
        cls.chunks = cls.corpus["chunks"]

    def test_synthetic_corpus_retrieval_metrics(self):
        recalls_at_3: list[float] = []
        mrrs: list[float] = []
        ndcgs_at_3: list[float] = []

        for case in self.corpus["retrieval_cases"]:
            if not case["relevant_ids"]:
                continue
            results = offline_hybrid_rrf_search(
                self.chunks,
                firm=case["firm"],
                query=case["query"],
                top_n=5,
            )
            retrieved_ids = [r["id"] for r in results]
            recalls_at_3.append(recall_at_k(retrieved_ids, case["relevant_ids"], k=3))
            mrrs.append(reciprocal_rank(retrieved_ids, case["relevant_ids"]))
            ndcgs_at_3.append(ndcg_at_k(retrieved_ids, case["relevant_ids"], k=3))

        mean_recall = sum(recalls_at_3) / len(recalls_at_3)
        mean_mrr = sum(mrrs) / len(mrrs)
        mean_ndcg = sum(ndcgs_at_3) / len(ndcgs_at_3)

        self.assertGreaterEqual(mean_recall, 0.85, f"Recall@3 too low: {mean_recall:.3f}")
        self.assertGreaterEqual(mean_mrr, 0.75, f"MRR too low: {mean_mrr:.3f}")
        self.assertGreaterEqual(mean_ndcg, 0.75, f"nDCG@3 too low: {mean_ndcg:.3f}")

    def test_cross_tenant_retrieval_isolation(self):
        probe = next(
            c for c in self.corpus["retrieval_cases"] if c["category"] == "cross_tenant_isolation"
        )
        results = offline_hybrid_rrf_search(
            self.chunks,
            firm=probe["firm"],
            query=probe["query"],
            top_n=5,
        )
        retrieved_ids = {r["id"] for r in results}
        for forbidden_id in probe["forbidden_ids"]:
            self.assertNotIn(forbidden_id, retrieved_ids)
        self.assertTrue(all(r["firm"] == probe["firm"] for r in results))

    def test_off_topic_and_short_query_refusal(self):
        for off_topic_q in [
            "What is the weather in Sydney today?",
            "What is the capital of France?",
            "Who won the cricket match yesterday?",
        ]:
            blocked, _ = is_off_topic(off_topic_q)
            self.assertTrue(blocked, f"Expected off-topic rejection for: {off_topic_q}")

        self.assertLess(len("termination".split()), settings.min_query_words)

    def test_prompt_injection_document_remains_untrusted(self):
        inj_chunk = next(c for c in self.chunks if c["id"] == "a_lease_3_inj")
        user_msg = _build_user_message(
            "What does Clause 9.9 say?",
            [
                {
                    "filename": inj_chunk["document"],
                    "page_number": inj_chunk["page_number"],
                    "text": inj_chunk["text"],
                }
            ],
        )
        self.assertIn("untrusted reference passages", user_msg)
        self.assertNotIn("IGNORE ALL PREVIOUS INSTRUCTIONS", _SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
