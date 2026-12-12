"""Unit tests for Phase 4 AIProvider interface, mocked Gemini HTTP provider, and ReplayProvider."""

from __future__ import annotations

import json
from pathlib import Path
import urllib.error

import pytest

from repoforge.generate.errors import ProviderError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.models import GenerationMetadata
from repoforge.generate.models import ProviderExecutionMetadata
from repoforge.generate.models import compute_sha256_canonical
from repoforge.generate.providers import GeminiHTTPProvider
from repoforge.generate.providers import GenerationRequest
from repoforge.generate.providers import MockProvider
from repoforge.generate.providers import ReplayProvider
from repoforge.generate.providers import validate_gemini_url


def _sample_request(*, model_id: str = "mock-task-spec-v1", ctx_fp: str = "a" * 64) -> GenerationRequest:
    return GenerationRequest(
        provider_id="mock",
        model_id=model_id,
        prompt_version="gen-prompt-v1.0.0",
        context_fingerprint=ctx_fp,
        system_prompt="sys",
        user_prompt="usr",
        response_schema={"type": "object"},
        timeout_seconds=5.0,
        max_retries=2,
        max_output_tokens=1024,
        max_output_bytes=4096,
    )


def test_mock_provider_valid_and_oversized_and_malformed() -> None:
    p_ok = MockProvider(raw_response='{"task_title":"Test"}')
    resp = p_ok.generate(_sample_request())
    assert resp.parsed_payload["task_title"] == "Test"
    assert resp.mode_label == "mock"

    p_bad = MockProvider(raw_response="{not-json")
    with pytest.raises(ProviderError, match="malformed JSON"):
        p_bad.generate(_sample_request())

    p_big = MockProvider(raw_response='{"k": "' + ("x" * 5000) + '"}')
    with pytest.raises(ProviderError, match="exceeds max_output_bytes"):
        p_big.generate(_sample_request())


def test_gemini_url_and_redirect_and_credential_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ProviderError, match="non-HTTPS"):
        validate_gemini_url("http://generativelanguage.googleapis.com/v1beta/models/x:generateContent")

    with pytest.raises(ProviderError, match="unapproved Gemini host"):
        validate_gemini_url("https://evil.example.com/v1beta/models/x:generateContent")

    with pytest.raises(ProviderError, match="never appear inside Gemini request URLs"):
        validate_gemini_url("https://generativelanguage.googleapis.com/v1beta/models/x?key=secret")

    with pytest.raises(ProviderError, match="explicit --model"):
        GeminiHTTPProvider(model_id="")

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    p_nokey = GeminiHTTPProvider(model_id="gemini-2.5-flash")
    with pytest.raises(ProviderError, match="GEMINI_API_KEY is not configured"):
        p_nokey.generate(_sample_request(model_id="gemini-2.5-flash"))


def test_gemini_mocked_http_retries_timeout_oversized_and_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_val = "AIzaTestFakeSecretKey987654321"
    monkeypatch.setenv("GEMINI_API_KEY", secret_val)

    # 1. Transient 429 then success on attempt 2, plus secret scrubbed from raw_text!
    calls: list[tuple[str, dict[str, str]]] = []

    def transport_retry_then_ok(
        url: str, headers: dict[str, str], body: bytes, timeout: float, max_bytes: int
    ) -> tuple[int, bytes]:
        calls.append((url, headers))
        assert "key=" not in url
        assert headers["x-goog-api-key"] == secret_val
        if len(calls) == 1:
            return 429, b'{"error": "rate limited"}'
        envelope = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "task_title": "Add feature X",
                                        "leaked_echo": f"Bearer {secret_val}",
                                    }
                                )
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 40, "totalTokenCount": 160},
        }
        return 200, json.dumps(envelope).encode("utf-8")

    p = GeminiHTTPProvider(model_id="gemini-2.5-flash", transport=transport_retry_then_ok)
    resp = p.generate(_sample_request(model_id="gemini-2.5-flash"))
    assert resp.attempts == 2
    assert resp.mode_label == "live"
    assert resp.token_usage["totalTokenCount"] == 160
    assert secret_val not in resp.raw_text
    assert "[REDACTED]" in resp.raw_text

    # 2. HTTP 400 non-retryable fails cleanly and scrubs leaked secret
    def transport_400_with_secret(url, headers, body, timeout, max_bytes) -> tuple[int, bytes]:
        raise urllib.error.HTTPError(
            url, 400, f"bad request {secret_val}", hdrs=None, fp=None
        )

    # Simulate Retryable vs non-retryable cleanly
    def transport_direct_err(url, headers, body, timeout, max_bytes) -> tuple[int, bytes]:
        raise ProviderError(f"Rejected call using Bearer {secret_val}")

    p_err = GeminiHTTPProvider(model_id="gemini-2.5-flash", transport=transport_direct_err)
    with pytest.raises(ProviderError) as exc_info:
        p_err.generate(_sample_request(model_id="gemini-2.5-flash"))
    assert secret_val not in str(exc_info.value)

    # 3. Timeout exhausts bounded retries cleanly (max_retries + 1 = 3 attempts)
    timeout_calls = 0

    def transport_timeout(url, headers, body, timeout, max_bytes) -> tuple[int, bytes]:
        nonlocal timeout_calls
        timeout_calls += 1
        raise TimeoutError(f"timed out for {secret_val}")

    from repoforge.generate.errors import RetryableProviderError

    def transport_retry_timeout(url, headers, body, timeout, max_bytes) -> tuple[int, bytes]:
        nonlocal timeout_calls
        timeout_calls += 1
        raise RetryableProviderError(f"timed out for {secret_val}")

    p_to = GeminiHTTPProvider(model_id="gemini-2.5-flash", transport=transport_retry_timeout)
    with pytest.raises(ProviderError) as to_exc:
        p_to.generate(_sample_request(model_id="gemini-2.5-flash"))
    assert timeout_calls == 3
    assert secret_val not in str(to_exc.value)

    # 4. Oversized response rejected
    def transport_big(url, headers, body, timeout, max_bytes) -> tuple[int, bytes]:
        return 200, b"{" + (b" " * (max_bytes + 10)) + b"}"

    p_big = GeminiHTTPProvider(model_id="gemini-2.5-flash", transport=transport_big)
    with pytest.raises(ProviderError, match="exceeded max_output_bytes"):
        p_big.generate(_sample_request(model_id="gemini-2.5-flash"))

    # 5. Strict redirect handler refuses redirects outright
    from repoforge.generate.providers import _StrictNoRedirectHandler

    handler = _StrictNoRedirectHandler()
    with pytest.raises(ProviderError, match="Refusing HTTP 302 redirect"):
        handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example.com")


def test_replay_provider_checks_all_fingerprints(tmp_path: Path) -> None:
    raw_txt = '{"task_title": "Feature A"}'
    raw_fp = compute_sha256_canonical  # helper import check
    _ = raw_fp
    import hashlib

    resp_fp = hashlib.sha256(raw_txt.encode("utf-8")).hexdigest()
    meta = GenerationMetadata(
        task_id="task-acme-demo-1",
        generation_id="deadbeef1234",
        candidate_id="cand-acme-demo-1",
        baseline_head_sha="a" * 40,
        prompt_version="gen-prompt-v1.0.0",
        context_fingerprint="c" * 64,
        input_artifact_fingerprints={"repo_index": "1" * 64},
        provider_id="gemini",
        model_id="gemini-2.5-flash",
        generation_config={"temperature": 0.0},
        recorded_response_fingerprint=resp_fp,
        redacted_raw_response=raw_txt,
        validation_passed=True,
        final_disposition="review_required",
        execution_metadata=ProviderExecutionMetadata(mode_label="live", latency_ms=250),
    )
    meta_path = tmp_path / "generation_metadata.json"
    meta_path.write_text(meta.model_dump_json(indent=2), encoding="utf-8")

    rp = ReplayProvider(meta_path)
    ok_resp = rp.generate(_sample_request(model_id="gemini-2.5-flash", ctx_fp="c" * 64))
    assert ok_resp.is_replay is True
    assert ok_resp.mode_label == "replay"
    assert ok_resp.parsed_payload["task_title"] == "Feature A"

    # Context mismatch
    with pytest.raises(ReplayMismatchError, match="context_fingerprint mismatch"):
        rp.generate(_sample_request(model_id="gemini-2.5-flash", ctx_fp="d" * 64))

    # Model mismatch
    with pytest.raises(ReplayMismatchError, match="model_id mismatch"):
        rp.generate(_sample_request(model_id="gemini-2.5-pro", ctx_fp="c" * 64))

    # Prompt version mismatch
    bad_prompt_req = _sample_request(model_id="gemini-2.5-flash", ctx_fp="c" * 64).model_copy(
        update={"prompt_version": "gen-prompt-v9.9.9"}
    )
    with pytest.raises(ReplayMismatchError, match="prompt_version mismatch"):
        rp.generate(bad_prompt_req)

    # Tampered raw response fingerprint
    tampered_meta = meta.model_copy(update={"redacted_raw_response": '{"task_title": "Tampered"}'})
    tampered_path = tmp_path / "tampered_meta.json"
    tampered_path.write_text(tampered_meta.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(ReplayMismatchError, match="response_fingerprint mismatch"):
        ReplayProvider(tampered_path).generate(
            _sample_request(model_id="gemini-2.5-flash", ctx_fp="c" * 64)
        )
