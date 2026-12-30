"""Deterministic security, tenant-isolation, storage, and agent-boundary tests."""

import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql://lexbase:test_only_pwd@127.0.0.1:5433/lexbase_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from fastapi import HTTPException
from starlette.requests import Request

from core.config import Settings, settings
from core.limiter import get_client_ip
from core.providers import resolve_provider_name
from core.security import create_access_token, get_current_user, is_user_and_firm_active, redact_secrets
from models.orm import Firm, User, UserRole
from repositories.document_repo import _require_firm_id
from services import document_storage
from services.agent_boundaries import (
    AgentBudget,
    AgentBudgetExceeded,
    AgentBoundaryViolation,
    AgentExecutionContext,
    require_human_approval,
    tool_list_firm_documents,
    tool_lookup_passage_citation,
)


class StorageSecurityTests(unittest.TestCase):
    def test_storage_key_validation_blocks_traversal_and_cross_firm(self):
        firm_a = str(uuid.uuid4())
        firm_b = str(uuid.uuid4())
        valid_key = f"{firm_a}/{uuid.uuid4()}.pdf"

        self.assertEqual(document_storage.validate_storage_key(valid_key, expected_firm_id=firm_a), valid_key)
        with self.assertRaises(PermissionError):
            document_storage.validate_storage_key(valid_key, expected_firm_id=firm_b)

        for bad_key in [
            "../secret.pdf",
            "/etc/passwd.pdf",
            f"{firm_a}\\doc.pdf",
            "not-a-pdf.txt",
            f"{firm_a}/../../other.pdf",
            "plain.pdf",
            "",
        ]:
            with self.assertRaises(ValueError):
                document_storage.validate_storage_key(bad_key)

    def test_local_storage_firm_scoped_and_legacy_uuid_compatibility(self):
        firm_id = uuid.uuid4()
        legacy_key = f"{uuid.uuid4()}.pdf"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / legacy_key).write_bytes(b"%PDF-1.4 legacy")
            with (
                patch.object(document_storage, "UPLOAD_DIR", tmp_path),
                patch.object(settings, "document_storage_backend", "local"),
            ):
                new_key = document_storage.save_document(b"%PDF-1.4 new", firm_id=firm_id)
                self.assertTrue(new_key.startswith(f"{firm_id}/"))
                self.assertEqual(document_storage.read_document(new_key, expected_firm_id=firm_id), b"%PDF-1.4 new")
                self.assertEqual(document_storage.read_document(legacy_key, expected_firm_id=firm_id), b"%PDF-1.4 legacy")
                document_storage.delete_document_file(new_key, expected_firm_id=firm_id)
                document_storage.delete_document_file(legacy_key, expected_firm_id=firm_id)
                self.assertFalse((tmp_path / legacy_key).exists())

    def test_s3_storage_uses_private_sse_and_short_presigned_ttl(self):
        firm_id = uuid.uuid4()
        fake_s3 = MagicMock()
        fake_s3.get_object.return_value = {"Body": MagicMock(read=lambda: b"%PDF-s3")}
        fake_s3.generate_presigned_url.return_value = "https://example-bucket.s3.ap-southeast-2.amazonaws.com/signed"
        fake_boto3 = SimpleNamespace(client=lambda svc, region_name=None: fake_s3)

        with (
            patch.dict(sys.modules, {"boto3": fake_boto3}),
            patch.object(settings, "document_storage_backend", "s3"),
            patch.object(settings, "document_s3_bucket", "lexbase-private-test"),
            patch.object(settings, "document_s3_prefix", "lexbase"),
            patch.object(settings, "aws_region", "ap-southeast-2"),
        ):
            key = document_storage.save_document(b"%PDF-1.4 data", firm_id=firm_id)
            self.assertTrue(key.startswith(f"{firm_id}/"))
            put_call = fake_s3.put_object.call_args.kwargs
            self.assertEqual(put_call["ServerSideEncryption"], "AES256")
            self.assertEqual(put_call["ContentType"], "application/pdf")

            data = document_storage.read_document(key, expected_firm_id=firm_id)
            self.assertEqual(data, b"%PDF-s3")

            url = document_storage.generate_presigned_download_url(
                key, 'evil"\r\nname.pdf', download=True, expected_firm_id=firm_id, expires_seconds=999
            )
            self.assertTrue(url.startswith("https://"))
            presign_kwargs = fake_s3.generate_presigned_url.call_args.kwargs
            self.assertEqual(presign_kwargs["ExpiresIn"], 300)  # clamped
            self.assertNotIn("\r", presign_kwargs["Params"]["ResponseContentDisposition"])
            self.assertNotIn("\n", presign_kwargs["Params"]["ResponseContentDisposition"])


class ConfigurationAndAuthSecurityTests(unittest.TestCase):
    def _prod_settings(self, **overrides) -> Settings:
        base = {
            "database_url": "postgresql://lexbase:StrongRdsPass!99@db.internal:5432/lexbase_db",
            "secret_key": "a" * 48,
            "environment": "production",
            "allowed_origins": "https://app.lexbase.example",
            "document_storage_backend": "s3",
            "document_s3_bucket": "lexbase-private-pdfs",
            "llm_provider": "groq",
            "groq_api_key": "gsk_valid_looking_test_value_12345",
            "super_admin_password": "StrongAdminPassword!2026",
        }
        base.update(overrides)
        return Settings(**base)

    def test_production_config_fails_closed(self):
        self._prod_settings().validate_runtime_configuration()
        for bad_kwargs in [
            {"secret_key": "replace_with_real_secret_key_here_12345"},
            {"secret_key": "short"},
            {"allowed_origins": "*"},
            {"allowed_origins": ""},
            {"document_storage_backend": "local"},
            {"document_storage_backend": "s3", "document_s3_bucket": ""},
            {"groq_api_key": ""},
            {"llm_provider": "ollama"},
            {"super_admin_password": "ChangeMe@123!"},
        ]:
            with self.assertRaises(ValueError):
                self._prod_settings(**bad_kwargs).validate_runtime_configuration()

    def test_production_provider_policy_blocks_ollama_and_silent_openrouter(self):
        with (
            patch.object(settings, "environment", "production"),
            patch.object(settings, "llm_provider", "groq"),
            patch.object(settings, "allow_ollama_in_production", False),
            patch.object(settings, "allow_openrouter_fallback", False),
        ):
            self.assertEqual(resolve_provider_name("groq"), "groq")
            with self.assertRaises(PermissionError):
                resolve_provider_name("ollama")
            with self.assertRaises(PermissionError):
                resolve_provider_name("openrouter")

    def test_firm_suspension_blocks_firm_users(self):
        firm_id = uuid.uuid4()
        user_id = uuid.uuid4()
        suspended_firm = Firm(id=firm_id, name="Suspended LLP", is_active=False)
        associate = User(
            id=user_id,
            email="assoc@suspended.test",
            password_hash="x",
            role=UserRole.ASSOCIATE,
            firm_id=firm_id,
            is_active=True,
        )

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.side_effect = [associate, suspended_firm]
        token = create_access_token({"user_id": str(user_id), "firm_id": str(firm_id), "role": "associate"})

        with self.assertRaises(HTTPException) as ctx:
            get_current_user(token=token, db=mock_db)
        self.assertEqual(ctx.exception.status_code, 403)

        mock_db2 = MagicMock()
        mock_db2.query.return_value.filter.return_value.first.return_value = suspended_firm
        self.assertFalse(is_user_and_firm_active(mock_db2, associate))

    def test_require_firm_id_blocks_super_admin_data_access(self):
        with self.assertRaises(PermissionError):
            _require_firm_id(None)

    def test_proxy_aware_rate_limit_ip_resolution(self):
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/search",
            "headers": [(b"x-forwarded-for", b"203.0.113.50, 10.0.1.5")],
            "client": ("10.0.1.5", 12345),
        }
        req = Request(scope)
        with patch.object(settings, "trusted_proxy_cidrs", ""):
            self.assertEqual(get_client_ip(req), "10.0.1.5")
        with patch.object(settings, "trusted_proxy_cidrs", "10.0.0.0/8"):
            self.assertEqual(get_client_ip(req), "203.0.113.50")

    def test_secret_redaction_scrubs_credentials(self):
        raw = "Failed connecting to postgresql://user:pass@rds.host:5432/db with Bearer abc.def.ghi and gsk_secret123"
        masked = redact_secrets(raw)
        self.assertNotIn("pass@rds.host", masked)
        self.assertNotIn("abc.def.ghi", masked)
        self.assertNotIn("gsk_secret123", masked)


class AgentBoundaryTests(unittest.TestCase):
    def test_agent_boundary_enforces_firm_budget_and_approval(self):
        firm_id = uuid.uuid4()
        user_id = uuid.uuid4()
        firm = Firm(id=firm_id, name="Test LLP", is_active=True)
        lawyer = User(
            id=user_id,
            email="lawyer@test.local",
            password_hash="x",
            role=UserRole.LAWYER,
            firm_id=firm_id,
            is_active=True,
        )
        db = MagicMock()
        db.query.return_value.filter.return_value.first.side_effect = [lawyer, firm, lawyer, firm]

        super_admin_ctx = AgentExecutionContext(
            user_id=uuid.uuid4(),
            firm_id=None,
            role=UserRole.SUPER_ADMIN,
            trace_id="trace-1",
        )
        with self.assertRaises(AgentBoundaryViolation):
            tool_list_firm_documents(db, super_admin_ctx)

        ctx = AgentExecutionContext(
            user_id=user_id,
            firm_id=firm_id,
            role=UserRole.LAWYER,
            trace_id="trace-2",
            budget=AgentBudget(max_tool_calls=1),
        )
        with patch("services.agent_boundaries.DocumentRepository") as mock_repo:
            mock_repo.return_value.list_documents.return_value = []
            out = tool_list_firm_documents(db, ctx)
        self.assertTrue(out["untrusted_content"])

        with self.assertRaises(AgentBudgetExceeded):
            tool_lookup_passage_citation(db, ctx, uuid.uuid4(), 1)

        with self.assertRaises(AgentBoundaryViolation):
            require_human_approval("delete_document", approved_by_human=False)


if __name__ == "__main__":
    unittest.main()
