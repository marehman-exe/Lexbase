"""Focused tests for multi-turn research chat isolation and retrieval rules."""

import os
import unittest
import uuid
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "postgresql://lexbase:test_only_pwd@127.0.0.1:5433/lexbase_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from fastapi import HTTPException

from api.research_chats import (
    _effective_provider,
    _message_dict,
    _owned_chat,
    _process_user_message,
    _require_prior_turns_complete,
    _validate_scope,
    BranchChatRequest,
    branch_chat,
    list_chats,
    search_chats,
)
from models.orm import ResearchChat, ResearchMessage, UserRole
from repositories.chat_history_repo import _hide_unavailable_passages
from repositories.search_repo import SearchRepository
from services.research_chat_service import standalone_search_query


class ResearchChatTests(unittest.IsolatedAsyncioTestCase):
    def test_follow_up_query_uses_prior_questions_not_prior_answers(self):
        prior = [
            ResearchMessage(
                role="user",
                content="What notice terms does the agreement contain?",
            ),
            ResearchMessage(
                role="assistant",
                content="This answer must not be included as evidence.",
            ),
        ]

        query = standalone_search_query("What about termination?", prior)

        self.assertIn("What notice terms does the agreement contain?", query)
        self.assertIn("What about termination?", query)
        self.assertNotIn("This answer must not be included as evidence.", query)

    def test_chat_lookup_is_private_to_owner_and_firm(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None

        with self.assertRaises(HTTPException) as raised:
            _owned_chat(
                db,
                uuid.uuid4(),
                MagicMock(id=uuid.uuid4(), firm_id=uuid.uuid4()),
            )

        self.assertEqual(raised.exception.status_code, 404)
        filters = db.query.return_value.filter.call_args.args
        self.assertEqual(
            {predicate.left.key for predicate in filters},
            {"id", "firm_id", "owner_user_id"},
        )

    def test_document_scope_validation_uses_the_callers_firm(self):
        firm_id, document_id = uuid.uuid4(), uuid.uuid4()
        with patch("api.research_chats.DocumentRepository") as repository_type:
            repository_type.return_value.get_document.return_value = None
            with self.assertRaises(HTTPException) as raised:
                _validate_scope(MagicMock(), firm_id, document_id)

        self.assertEqual(raised.exception.status_code, 404)
        repository_type.return_value.get_document.assert_called_once_with(firm_id, document_id)

    def test_branch_records_parent_and_copies_only_through_source_response(self):
        parent_id, source_message_id = uuid.uuid4(), uuid.uuid4()
        parent = MagicMock(
            id=parent_id,
            firm_id=uuid.uuid4(),
            owner_user_id=uuid.uuid4(),
            title="Parent research",
            scope_document_id=None,
            scope_document_name=None,
        )
        source_message = MagicMock(
            id=source_message_id,
            sequence=4,
            status="complete",
        )
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = source_message
        db.add = MagicMock()
        expected_detail = {"chat": {"id": "branch-id"}, "messages": []}

        with (
            patch("api.research_chats._owned_chat", return_value=parent),
            patch("api.research_chats._copy_messages") as copy_messages,
            patch("api.research_chats._chat_detail", return_value=expected_detail),
        ):
            result = branch_chat(
                parent_id,
                BranchChatRequest(source_message_id=source_message_id),
                db,
                MagicMock(id=parent.owner_user_id),
            )

        branch = db.add.call_args.args[0]
        self.assertEqual(result, expected_detail)
        self.assertEqual(branch.parent_chat_id, parent_id)
        self.assertEqual(branch.parent_message_id, source_message_id)
        self.assertEqual(branch.parent_title_snapshot, parent.title)
        copy_messages.assert_called_once_with(db, parent, branch, source_message.sequence)

    def test_chat_sort_order_keeps_pinned_first_and_uses_requested_sort(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

        list_chats("name", db, MagicMock(firm_id=uuid.uuid4(), id=uuid.uuid4()))

        ordering = db.query.return_value.filter.return_value.order_by.call_args.args
        self.assertEqual(len(ordering), 3)
        self.assertIn("pinned DESC", str(ordering[0]))
        self.assertIn("lower(research_chats.title) ASC", str(ordering[1]))

    def test_chat_search_is_scoped_to_owner_and_firm_and_returns_stable_targets(self):
        chat_id, message_id, passage_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        matched_at = MagicMock(isoformat=lambda: "2026-12-30T10:00:00+00:00")
        updated_at = MagicMock(isoformat=lambda: "2026-12-30T10:01:00+00:00")
        row = {
            "chat_id": chat_id,
            "title": "Termination notice",
            "message_id": message_id,
            "passage_id": passage_id,
            "message_role": "assistant",
            "context_role": "user",
            "standalone_query": "Find notice period in the lease agreement",
            "content": "The agreement requires thirty days of written notice.",
            "context": "What notice period applies?",
            "match_type": "passage",
            "matched_at": matched_at,
            "updated_at": updated_at,
        }
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = [row]
        current_user = MagicMock(id=uuid.uuid4(), firm_id=uuid.uuid4())

        result = search_chats("written notice", db, current_user)

        statement, parameters = db.execute.call_args.args
        sql = str(statement)
        self.assertEqual(sql.count("c.firm_id = :firm_id"), 3)
        self.assertEqual(sql.count("c.owner_user_id = :owner_user_id"), 3)
        self.assertIn("d.status = 'ready'", sql)
        self.assertEqual(parameters["firm_id"], str(current_user.firm_id))
        self.assertEqual(parameters["owner_user_id"], str(current_user.id))
        self.assertEqual(parameters["query"], "written notice")
        self.assertEqual(parameters["result_limit"], 30)
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["chat_id"], str(chat_id))
        self.assertEqual(result["results"][0]["message_id"], str(message_id))
        self.assertEqual(result["results"][0]["passage_id"], str(passage_id))
        self.assertEqual(
            result["results"][0]["standalone_query"],
            "Find notice period in the lease agreement",
        )
        self.assertEqual(result["results"][0]["matched_at"], "2026-12-30T10:00:00+00:00")

    def test_chat_search_skips_blank_queries_without_querying_database(self):
        db = MagicMock()

        result = search_chats("   ", db, MagicMock(id=uuid.uuid4(), firm_id=uuid.uuid4()))

        self.assertEqual(result, {"results": []})
        db.execute.assert_not_called()

    def test_chat_search_snippets_include_the_match_and_are_bounded(self):
        from api.research_chats import _chat_search_snippet

        snippet = _chat_search_snippet(f"{'before ' * 80}important clause{' after' * 80}", "important clause")

        self.assertLessEqual(len(snippet), 326)
        self.assertIn("important clause", snippet)
        self.assertTrue(snippet.startswith("..."))

    def test_provider_aliases_match_the_existing_research_controls(self):
        with patch(
            "api.research_chats.resolve_provider_name",
            side_effect=lambda requested: requested or "groq",
        ) as resolve:
            self.assertEqual(_effective_provider("online"), "groq")
            self.assertEqual(_effective_provider("local"), "ollama")
            self.assertEqual(resolve.call_args_list[1].args[0], "ollama")

        with self.assertRaises(HTTPException) as raised:
            _effective_provider("unsupported-provider")
        self.assertEqual(raised.exception.status_code, 400)

    def test_follow_up_waits_for_previous_turn_to_finish(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = (uuid.uuid4(),)

        with self.assertRaises(HTTPException) as raised:
            _require_prior_turns_complete(
                db,
                MagicMock(id=uuid.uuid4()),
                MagicMock(sequence=3),
            )

        self.assertEqual(raised.exception.status_code, 409)

    def test_answer_citations_map_to_the_original_generation_passage_order(self):
        first_id, second_id = uuid.uuid4(), uuid.uuid4()
        first_document, second_document = uuid.uuid4(), uuid.uuid4()
        first_row = MagicMock(
            id=first_id,
            document_id=first_document,
            chunk_id=uuid.uuid4(),
            filename="first.pdf",
            page_number=1,
            text="First retrieved passage.",
            score=80.0,
        )
        second_row = MagicMock(
            id=second_id,
            document_id=second_document,
            chunk_id=uuid.uuid4(),
            filename="second.pdf",
            page_number=2,
            text="Second retrieved passage.",
            score=90.0,
        )
        db = MagicMock()
        db.query.return_value.join.return_value.filter.return_value.order_by.return_value.all.return_value = [
            second_row,
            first_row,
        ]
        message = MagicMock(
            id=uuid.uuid4(),
            sequence=2,
            role="assistant",
            content="Answer [1] and [2].",
            standalone_query="research query",
            status="complete",
            reply_to_message_id=uuid.uuid4(),
            created_at=MagicMock(isoformat=lambda: "2026-12-30T00:00:00+00:00"),
            generation_snapshot={
                "passages": [
                    {
                        "document_id": str(first_document),
                        "page_number": 1,
                        "text": "First retrieved passage.",
                    },
                    {
                        "document_id": str(second_document),
                        "page_number": 2,
                        "text": "Second retrieved passage.",
                    },
                ]
            },
        )

        response = _message_dict(db, message, uuid.uuid4())

        self.assertEqual(
            [passage["id"] for passage in response["answer_passages"]],
            [str(first_id), str(second_id)],
        )

    async def test_paralegal_turn_keeps_passages_without_generating_answer(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
        db.query.return_value.filter.return_value.delete.return_value = 0
        document_id = uuid.uuid4()
        response_message = MagicMock(
            id=uuid.uuid4(),
            sequence=2,
            role="assistant",
            status="processing",
        )
        chat = MagicMock(
            id=uuid.uuid4(),
            firm_id=uuid.uuid4(),
            scope_document_id=None,
        )
        user_message = MagicMock(
            id=uuid.uuid4(),
            sequence=1,
            content="What termination notice period does the agreement require?",
            status="processing",
        )
        current_user = MagicMock(
            id=uuid.uuid4(),
            role=UserRole.PARALEGAL,
        )
        search = MagicMock()
        search.hybrid_search.return_value = [
            {
                "text": "Either party must provide thirty days' notice.",
                "filename": "agreement.pdf",
                "page_number": 4,
                "document_id": document_id,
                "chunk_id": uuid.uuid4(),
                "similarity": 0.91,
            }
        ]

        with (
            patch("api.research_chats.SearchRepository", return_value=search),
            patch("api.research_chats.embed_query", return_value=[0.0]),
            patch("api.research_chats.generate_answer") as generate_answer,
        ):
            result = await _process_user_message(
                db,
                chat,
                user_message,
                current_user,
                "online",
                response_message,
            )

        generate_answer.assert_not_called()
        self.assertIsNone(result.content)
        self.assertIsNone(result.generation_snapshot)
        search.hybrid_search.assert_called_once()
        self.assertEqual(user_message.status, "complete")

    def test_legacy_history_hides_deleted_or_non_ready_document_passages(self):
        payload = {
            "results": [
                {"document_id": "ready-doc", "text": "visible"},
                {"document_id": "deleted-doc", "text": "hidden"},
            ],
            "total": 2,
            "no_results": False,
        }

        safe_payload = _hide_unavailable_passages(payload, {"ready-doc"})

        self.assertEqual(safe_payload["results"], [{"document_id": "ready-doc", "text": "visible"}])
        self.assertEqual(safe_payload["total"], 1)
        self.assertFalse(safe_payload["no_results"])

    def test_document_scope_is_applied_to_vector_and_keyword_retrieval(self):
        db = MagicMock()
        repository = SearchRepository(db)
        document_id = uuid.uuid4()
        repository.vector_search = MagicMock(return_value=[
            {
                "chunk_id": str(uuid.uuid4()),
                "text": "The contract requires thirty days' notice.",
                "page_number": 2,
                "document_id": str(document_id),
                "filename": "contract.pdf",
                "similarity": 0.9,
            }
        ])
        repository.keyword_search = MagicMock(return_value=[])

        repository.hybrid_search(
            firm_id=uuid.uuid4(),
            query_vector=[0.0],
            query_text="What notice period applies to the contract?",
            document_id=document_id,
        )

        repository.vector_search.assert_called_once()
        repository.keyword_search.assert_called_once()
        self.assertEqual(
            repository.vector_search.call_args.kwargs["document_id"],
            document_id,
        )
        self.assertEqual(
            repository.keyword_search.call_args.kwargs["document_id"],
            document_id,
        )

    def test_research_chat_routes_are_mounted_in_fastapi(self):
        from main import app

        routes = {(route.path, method) for route in app.routes for method in getattr(route, "methods", set())}
        self.assertIn(("/research/chats", "GET"), routes)
        self.assertIn(("/research/chats/library", "GET"), routes)
        self.assertIn(("/research/chats/search", "GET"), routes)
        self.assertIn(("/research/chats/{chat_id}/messages/{message_id}/run", "POST"), routes)


if __name__ == "__main__":
    unittest.main()