"""BYOK Meta LLM|* key redaction regression tests."""
from __future__ import annotations

from nroutersdk._errors import format_error, nRouterError, redact_keys


def test_redact_keys_masks_meta_llm_keys_idempotently() -> None:
    meta_key = "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz"
    raw = f"meta={meta_key} auth=Bearer {meta_key} key=sk-nrouter-SECRET123456"
    redacted = redact_keys(raw)

    assert "1234567890123456" not in redacted
    assert "AbCdEfGhIjKlMnOpQrStUvWxYz" not in redacted
    assert "SECRET123456" not in redacted
    assert "meta=LLM|***" in redacted
    assert "key=sk-nrouter-***" in redacted
    assert redact_keys(redacted) == redacted

    err = nRouterError(f"upstream rejected {meta_key}", status_code=401)
    assert "AbCdEfGhIjKlMnOpQrStUvWxYz" not in err.message
    assert "LLM|***" in err.message
    assert "1234567890123456" not in format_error(err)
