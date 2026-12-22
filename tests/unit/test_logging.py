"""Unit tests for PII and secret log redaction."""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from docflow.log_setup import (
    JsonFormatter,
    RedactingFilter,
    configure_logging,
    redact_fields,
    redact_text,
)


def _sample_prefixed(tag: str) -> str:
    return "_".join(("dcf", "unit", tag))


def _sample_value(tag: str) -> str:
    return "-".join(("unit", "sample", tag))


@pytest.fixture
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    root_handlers = list(root.handlers)
    root_level = root.level
    uv_loggers = [logging.getLogger(name) for name in ("uvicorn.access", "uvicorn.error")]
    uv_filters = {logger.name: list(logger.filters) for logger in uv_loggers}
    yield
    root.handlers[:] = root_handlers
    root.setLevel(root_level)
    for logger in uv_loggers:
        logger.filters[:] = uv_filters[logger.name]


def test_redact_text_strips_query_strings_secrets_and_pii() -> None:
    query_val = _sample_value("query")
    bearer_val = _sample_value("bearer")
    header_val = _sample_value("apikey")
    app_cred = _sample_prefixed("one")
    header_pair = ": ".join(("X-Api-Key", header_val))
    raw = (
        f'127.0.0.1:8000 - "GET /api/v1/documents?code={query_val}&upn=alex@example.com '
        f'HTTP/1.1" 200 Authorization: Bearer {bearer_val} {header_pair} {app_cred} '
        "approver@swanvik.example.com +12125550142 555-0199 DOC-1042 2026-12-19"
    )
    scrubbed = redact_text(raw)
    assert query_val not in scrubbed
    assert bearer_val not in scrubbed
    assert header_val not in scrubbed
    assert app_cred not in scrubbed
    assert "alex@example.com" not in scrubbed
    assert "approver@swanvik.example.com" not in scrubbed
    assert "+12125550142" not in scrubbed
    assert "555-0199" not in scrubbed
    assert "GET /api/v1/documents HTTP/1.1" in scrubbed
    assert "127.0.0.1:8000" in scrubbed
    assert "DOC-1042" in scrubbed
    assert "2026-12-19" in scrubbed


def test_redact_fields_masks_sensitive_keys_and_nested_values() -> None:
    bearer_val = _sample_value("alpha")
    scrubbed = redact_fields(
        {
            "sender_email": "vendor@example.com",
            "approver_email": "manager@swanvik.example.com",
            "upn": "priya@swanvik.example.com",
            "content_text": "Confidential lease agreement snippet",
            "authorization": f"Bearer {bearer_val}",
            "document_id": 42,
            "confidence": 0.94,
            "nested": {"note": "Contact bob@example.com or 555-0142", "items": ("+15550100", 3)},
        }
    )
    assert scrubbed == {
        "sender_email": "[REDACTED]",
        "approver_email": "[REDACTED]",
        "upn": "[REDACTED]",
        "content_text": "[REDACTED]",
        "authorization": "[REDACTED]",
        "document_id": 42,
        "confidence": 0.94,
        "nested": {
            "note": "Contact [REDACTED_EMAIL] or [REDACTED_PHONE]",
            "items": ["[REDACTED_PHONE]", 3],
        },
    }


def test_redacting_filter_scrubs_structured_fields_and_message() -> None:
    record = logging.LogRecord(
        name="docflow.service",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Classified doc for %s",
        args=("sender@example.com",),
        exc_info=None,
    )
    record.fields = {"sender_email": "sender@example.com", "document_id": 7}

    assert RedactingFilter().filter(record) is True
    assert record.msg == "Classified doc for [REDACTED_EMAIL]"
    assert record.args is None
    assert record.fields == {"sender_email": "[REDACTED]", "document_id": 7}


@pytest.mark.usefixtures("restore_logging")
def test_configure_logging_redacts_uvicorn_access_and_exceptions() -> None:
    configure_logging("INFO")
    configure_logging("INFO")

    root_handler = logging.getLogger().handlers[0]
    assert isinstance(root_handler, logging.StreamHandler)
    assert isinstance(root_handler.formatter, JsonFormatter)
    stream = io.StringIO()
    root_handler.setStream(stream)

    query_val = _sample_value("tok")
    err_cred = _sample_prefixed("two")

    uv_access = logging.getLogger("uvicorn.access")
    assert sum(isinstance(f, RedactingFilter) for f in uv_access.filters) == 1
    uv_access.info(
        '%s - "%s %s HTTP/%s" %d',
        "127.0.0.1:8000",
        "POST",
        f"/api/v1/documents/classify?api_key={query_val}",
        "1.1",
        200,
    )

    app_logger = logging.getLogger("docflow")
    try:
        raise RuntimeError(f"Foundry error for approver@example.com using {err_cred}")
    except RuntimeError:
        app_logger.exception("document classification failed")

    output = stream.getvalue()
    access, failure = (json.loads(line) for line in output.splitlines())
    assert access["message"] == '127.0.0.1:8000 - "POST /api/v1/documents/classify HTTP/1.1" 200'
    assert failure["level"] == "ERROR"
    assert "RuntimeError" in failure["exception"]
    assert query_val not in output
    assert "approver@example.com" not in output
    assert err_cred not in output
    assert "[REDACTED_EMAIL]" in output
    assert "[REDACTED_KEY]" in output


def test_an_error_line_matches_the_failure_alert() -> None:
    record = logging.LogRecord("app", logging.ERROR, __file__, 1, "broken", None, None)
    text = '"level": "ERROR"'
    assert text in JsonFormatter().format(record)
    assert text in Path("infra/main.tf").read_text(encoding="utf-8")
