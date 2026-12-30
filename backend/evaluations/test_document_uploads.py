"""Batch upload, duplicate detection, and document deletion regression tests."""

import asyncio
from io import BytesIO
import os
from types import SimpleNamespace
import unittest
import uuid
from unittest.mock import MagicMock, patch

import fitz
from fastapi import BackgroundTasks, UploadFile
from starlette.requests import Request

os.environ.setdefault("DATABASE_URL", "postgresql://lexbase:test_only_pwd@127.0.0.1:5433/lexbase_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from api import documents as documents_api
from core.config import settings
from services.ingestion_service import compute_content_fingerprint


def _upload(filename: str) -> UploadFile:
    return UploadFile(file=BytesIO(b"%PDF-1.4\ncontent"), filename=filename)


def _request() -> Request:
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/documents/bulk",
        "headers": [],
        "query_string": b"",
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
    })


class DocumentUploadTests(unittest.TestCase):
    def _upload_batch(self, files: list[UploadFile], count: int = 0, fingerprint: str | None = None):
        firm_id = uuid.uuid4()
        user = SimpleNamespace(id=uuid.uuid4(), firm_id=firm_id)
        db = MagicMock()
        repo = MagicMock()
        repo.count_documents_in_firm.return_value = count
        repo.list_documents.return_value = []
        repo.create_documents_batch.side_effect = lambda **kwargs: [
            SimpleNamespace(id=uuid.uuid4())
            for _ in kwargs["uploads"]
        ]
        tasks = BackgroundTasks()

        with (
            patch("api.documents.DocumentRepository", return_value=repo),
            patch("api.documents.compute_content_fingerprint", return_value=fingerprint),
            patch(
                "api.documents.save_file",
                side_effect=lambda content, firm_id: f"{firm_id}/{uuid.uuid4()}.pdf",
            ),
            patch.object(settings, "max_docs_per_firm", 1000),
        ):
            response = asyncio.run(
                documents_api.upload_documents.__wrapped__(
                    request=_request(),
                    background_tasks=tasks,
                    files=files,
                    db=db,
                    current_user=user,
                )
            )

        return response, repo, db, tasks

    def test_batch_upload_accepts_1000_documents_in_one_request(self):
        files = [_upload(f"case-{index}.pdf") for index in range(1000)]
        response, repo, db, tasks = self._upload_batch(files)

        self.assertEqual(response.uploaded, 1000)
        self.assertEqual(response.duplicates, 0)
        self.assertEqual(response.rejected, 0)
        self.assertEqual(len(repo.create_documents_batch.call_args.kwargs["uploads"]), 1000)
        db.commit.assert_called_once()
        self.assertEqual(len(tasks.tasks), 1000)

    def test_batch_upload_skips_renamed_duplicate_content(self):
        files = [_upload("first-name.pdf"), _upload("renamed-copy.pdf")]
        response, repo, _, tasks = self._upload_batch(files, fingerprint="same-normalized-text")

        self.assertEqual([item.status for item in response.results], ["accepted", "duplicate"])
        self.assertEqual(response.uploaded, 1)
        self.assertEqual(response.duplicates, 1)
        repo.create_documents_batch.assert_called_once()
        self.assertEqual(len(repo.create_documents_batch.call_args.kwargs["uploads"]), 1)
        self.assertEqual(len(tasks.tasks), 1)

    def test_batch_upload_respects_remaining_firm_capacity(self):
        files = [_upload("last-slot.pdf"), _upload("over-limit.pdf")]
        response, repo, _, _ = self._upload_batch(files, count=999)

        self.assertEqual([item.status for item in response.results], ["accepted", "rejected"])
        self.assertEqual(response.uploaded, 1)
        self.assertIn("limit (1000)", response.results[1].detail)
        self.assertEqual(len(repo.create_documents_batch.call_args.kwargs["uploads"]), 1)

    def test_fingerprint_ignores_filename_metadata_case_and_whitespace(self):
        def make_pdf(text: str) -> bytes:
            pdf = fitz.open()
            page = pdf.new_page()
            page.insert_text((72, 72), text)
            content = pdf.tobytes()
            pdf.close()
            return content

        first = compute_content_fingerprint(make_pdf("The court dismissed the petition."))
        renamed_copy = compute_content_fingerprint(make_pdf("THE COURT dismissed the petition."))

        self.assertIsNotNone(first)
        self.assertEqual(first, renamed_copy)

    def test_delete_route_commits_database_deletion_and_removes_stored_pdf(self):
        firm_id = uuid.uuid4()
        document_id = uuid.uuid4()
        doc = SimpleNamespace(stored_filename=f"{firm_id}/{uuid.uuid4()}.pdf")
        repo = MagicMock()
        repo.get_document.return_value = doc
        db = MagicMock()
        user = SimpleNamespace(firm_id=firm_id)

        with (
            patch("api.documents.DocumentRepository", return_value=repo),
            patch("api.documents.delete_file") as delete_file,
        ):
            documents_api.delete_document(document_id, db, user)

        repo.get_document.assert_called_once_with(firm_id, document_id)
        repo.delete_document.assert_called_once_with(doc)
        db.commit.assert_called_once()
        delete_file.assert_called_once_with(doc.stored_filename, expected_firm_id=firm_id)


if __name__ == "__main__":
    unittest.main()
