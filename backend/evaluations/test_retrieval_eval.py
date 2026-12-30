"""Deterministic offline retrieval, cross-tenant, and refusal evaluation tests."""

import os
import unittest
import uuid
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "postgresql://lexbase:test_only_pwd@127.0.0.1:5433/lexbase_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from core.config import settings
from api.suggestions import get_suggestions
from evaluations.retrieval_metrics import (
    load_synthetic_corpus,
    ndcg_at_k,
    offline_hybrid_rrf_search,
    recall_at_k,
    reciprocal_rank,
)
from repositories.search_repo import SearchRepository
from services.suggestion_service import _question_for_phrase, _questions_from_document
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

    def test_search_returns_fewer_than_ten_when_other_chunks_are_irrelevant(self):
        firm_id = uuid.uuid4()
        doc_id = uuid.uuid4()
        candidates = [
            {
                "chunk_id": uuid.uuid4(),
                "text": f"Relevant legal passage {score}.",
                "page_number": page,
                "document_id": doc_id,
                "filename": "case.pdf",
                "similarity": score,
            }
            for page, score in enumerate((0.72, 0.59), start=1)
        ]
        repo = SearchRepository(MagicMock())
        with (
            patch.object(repo, "vector_search", return_value=candidates),
            patch.object(repo, "keyword_search", return_value=[]),
        ):
            results = repo.hybrid_search(
                firm_id=firm_id,
                query_vector=[0.0],
                query_text="legal notice requirements",
                top_n=10,
                relevance_floor=0.60,
            )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["similarity"], 0.72)

    def test_case_outcome_search_keeps_only_dispositions_from_the_cited_case(self):
        firm_id = uuid.uuid4()
        case_doc_id = uuid.uuid4()
        other_doc_id = uuid.uuid4()
        candidates = [
            {
                "chunk_id": uuid.uuid4(),
                "text": "CRPs 521/24 and other petitions were listed before the court.",
                "page_number": 2,
                "document_id": case_doc_id,
                "filename": "c.r.p._521_2024.pdf",
                "similarity": 0.73,
            },
            {
                "chunk_id": uuid.uuid4(),
                "text": "The Court cannot revisit its earlier conclusions in the interest of justice.",
                "page_number": 3,
                "document_id": other_doc_id,
                "filename": "crl.r.p._73_2025.pdf",
                "similarity": 0.70,
            },
            {
                "chunk_id": uuid.uuid4(),
                "text": "The instant petitions are accordingly dismissed and leave is refused.",
                "page_number": 3,
                "document_id": case_doc_id,
                "filename": "c.r.p._521_2024.pdf",
                "similarity": 0.66,
            },
        ]
        repo = SearchRepository(MagicMock())
        with (
            patch.object(repo, "vector_search", return_value=candidates),
            patch.object(repo, "keyword_search", return_value=[]),
        ):
            results = repo.hybrid_search(
                firm_id=firm_id,
                query_vector=[0.0],
                query_text="What did the court decide in CRP 521/24?",
                top_n=10,
                relevance_floor=0.60,
            )

        self.assertEqual(len(results), 1)
        self.assertIn("dismissed and leave is refused", results[0]["text"])

    def test_case_outcome_search_refuses_when_no_disposition_is_retrieved(self):
        firm_id = uuid.uuid4()
        candidates = [
            {
                "chunk_id": uuid.uuid4(),
                "text": "CRPs 521/24. Petitioners seek review of the earlier judgment.",
                "page_number": 2,
                "document_id": uuid.uuid4(),
                "filename": "c.r.p._521_2024.pdf",
                "similarity": 0.73,
            }
        ]
        repo = SearchRepository(MagicMock())
        with (
            patch.object(repo, "vector_search", return_value=candidates),
            patch.object(repo, "keyword_search", return_value=[]),
        ):
            results = repo.hybrid_search(
                firm_id=firm_id,
                query_vector=[0.0],
                query_text="What did the court decide in CRP 521/24?",
                top_n=10,
                relevance_floor=0.60,
            )

        self.assertEqual(results, [])

    def test_document_suggestions_are_short_questions_and_skip_numeric_noise(self):
        self.assertEqual(
            _question_for_phrase("termination notice"),
            "What notice is required to terminate the agreement?",
        )
        self.assertEqual(
            _question_for_phrase("What notice is required to terminate the agreement?"),
            "What notice is required to terminate the agreement?",
        )
        self.assertEqual(_question_for_phrase("04 04 2024"), None)
        self.assertEqual(
            _question_for_phrase("Crps 521 24"),
            "What did the court decide in CRP 521/24?",
        )
        self.assertEqual(
            _question_for_phrase("Order Court Dated"),
            "What order did the court make?",
        )
        self.assertIsNone(_question_for_phrase("What did the court decide?"))

    def test_document_questions_require_matching_content_and_use_case_citations(self):
        questions = _questions_from_document(
            [
                "CRPs 521/24. The court set aside the order. The petition was allowed "
                "because the evidence did not support the lower court's finding."
            ],
            [],
        )
        self.assertIn("What did the court decide in CRP 521/24?", questions)
        self.assertIn("What grounds were raised, and how did the court rule?", questions)
        self.assertIn("What evidence did the court rely on?", questions)
        self.assertNotIn("What deadline or limitation period applies?", questions)

    def test_suggestions_api_falls_back_to_existing_indexed_document_text(self):
        firm_id = uuid.uuid4()
        user = MagicMock(firm_id=firm_id)
        db = MagicMock()
        stored_query = MagicMock()
        stored_query.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
        chunk_query = MagicMock()
        chunk_query.join.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            (
                uuid.uuid4(),
                "CRP 521/24. The court set aside the order. The petition was allowed "
                "because the evidence did not support the lower court's finding.",
            )
        ]
        db.query.side_effect = [stored_query, chunk_query]

        suggestions = get_suggestions(db, user)

        self.assertEqual(
            [suggestion.query_text for suggestion in suggestions],
            [
                "What did the court decide in CRP 521/24?",
                "What order did the court make?",
                "What grounds were raised, and how did the court rule?",
                "What evidence did the court rely on?",
            ],
        )

    def test_suggestions_api_deduplicates_case_citation_question_templates(self):
        user = MagicMock(firm_id=uuid.uuid4())
        db = MagicMock()
        stored_query = MagicMock()
        stored_query.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            ("What did the court decide in CRP 526/24?",),
            ("What did the court decide in CRP 527/24?",),
            ("What did the court decide in CRP 528/24?",),
            ("What did the court decide in CRP 522/24?",),
        ]
        chunk_query = MagicMock()
        chunk_query.join.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            (
                uuid.uuid4(),
                "CRP 530/24. The court made an order after considering the evidence. "
                "The petition challenged the decision.",
            )
        ]
        db.query.side_effect = [stored_query, chunk_query]

        suggestions = get_suggestions(db, user)
        questions = [suggestion.query_text for suggestion in suggestions]

        self.assertEqual(
            sum(question.startswith("What did the court decide in CRP ") for question in questions),
            1,
        )
        self.assertIn("What order did the court make?", questions)
        self.assertIn("What grounds were raised, and how did the court rule?", questions)
        self.assertIn("What evidence did the court rely on?", questions)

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
