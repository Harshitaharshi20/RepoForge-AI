"""Provider-independent AI interface with Mock, Replay, and stdlib Gemini HTTP implementations."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import time
from typing import Any
from typing import Callable
from typing import Literal
from typing import Protocol
import urllib.error
import urllib.parse
import urllib.request

from pydantic import BaseModel
from pydantic import Field

from repoforge.assess.provenance import _read_json_model
from repoforge.demand.github_client import redact_secret
from repoforge.generate.errors import ProviderError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.errors import RetryableProviderError
from repoforge.generate.models import GENERATOR_VERSION
from repoforge.generate.models import SCHEMA_VERSION
from repoforge.generate.models import GenerationMetadata
from repoforge.generate.models import PackageCompletionMarker
from repoforge.generate.models import TaskSpecification
from repoforge.generate.models import TaskValidationReport

ALLOWED_GEMINI_HOSTS = frozenset({"generativelanguage.googleapis.com"})
GEMINI_API_BASE = "https://generativelanguage.googleapis.com"
DEFAULT_MAX_OUTPUT_TOKENS = 4096
DEFAULT_MAX_OUTPUT_BYTES = 262_144
DEFAULT_MAX_REQUEST_BYTES = 60_000
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2


class GenerationRequest(BaseModel):
    """Provider-independent structured generation request."""

    provider_id: str
    model_id: str
    schema_version: str = SCHEMA_VERSION
    generator_version: str = GENERATOR_VERSION
    prompt_version: str
    context_fingerprint: str
    system_prompt: str
    user_prompt: str
    response_schema: dict[str, Any]
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES
    temperature: float = 0.0


class GenerationResponse(BaseModel):
    """Provider-independent structured generation response."""

    provider_id: str
    model_id: str
    raw_text: str
    parsed_payload: dict[str, Any]
    response_fingerprint: str
    token_usage: dict[str, int] = Field(default_factory=dict)
    latency_ms: int = 0
    attempts: int = 1
    is_replay: bool = False
    mode_label: Literal["mock", "replay", "live"] = "mock"
    truncated_response: bool = False
    source_replay_path: str | None = None


class AIProvider(Protocol):
    """Abstract provider contract decoupled from vendor SDKs."""

    provider_id: str
    model_id: str

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        ...


class _StrictNoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects outright for live AI API calls."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise ProviderError(
            f"Refusing HTTP {code} redirect during AI provider request to prevent host/credential leakage."
        )


def _response_sha256(raw_text: str) -> str:
    return hashlib.sha256(raw_text.encode("utf-8")).hexdigest()


class MockProvider:
    """Offline deterministic provider returning test fixtures without network access."""

    def __init__(
        self,
        *,
        raw_response: str | Callable[[GenerationRequest], str],
        model_id: str = "mock-task-spec-v1",
    ) -> None:
        self.provider_id = "mock"
        self.model_id = model_id
        self._raw_response = raw_response

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        raw_text = (
            self._raw_response(request)
            if callable(self._raw_response)
            else self._raw_response
        )
        encoded_bytes = raw_text.encode("utf-8")
        if len(encoded_bytes) > request.max_output_bytes:
            raise ProviderError(
                f"Mock response exceeds max_output_bytes={request.max_output_bytes}."
            )
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ProviderError(f"Provider returned malformed JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise ProviderError("Provider JSON root must be an object.")
        return GenerationResponse(
            provider_id=self.provider_id,
            model_id=self.model_id,
            raw_text=raw_text,
            parsed_payload=payload,
            response_fingerprint=_response_sha256(raw_text),
            token_usage={"input_tokens": 0, "output_tokens": 0},
            latency_ms=0,
            attempts=1,
            is_replay=False,
            mode_label="mock",
            truncated_response=False,
        )


class ReplayProvider:
    """Offline deterministic replay provider bound to saved GenerationMetadata."""

    def __init__(self, metadata_path: Path) -> None:
        self._metadata_path = metadata_path
        meta: GenerationMetadata = _read_json_model(
            metadata_path, GenerationMetadata, "GenerationMetadata"
        )
        self._metadata = meta
        self.provider_id = meta.provider_id
        self.model_id = meta.model_id

    @property
    def recorded_metadata(self) -> GenerationMetadata:
        return self._metadata

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        meta = self._metadata
        if request.schema_version != meta.schema_version:
            raise ReplayMismatchError(
                f"Replay schema_version mismatch: current '{request.schema_version}' != recorded '{meta.schema_version}'. "
                "Exact historical replay requires the matching historical engine/schema version."
            )
        if request.generator_version != meta.generator_version:
            raise ReplayMismatchError(
                f"Replay generator_version mismatch: current '{request.generator_version}' != recorded '{meta.generator_version}'. "
                "Exact historical replay requires the matching historical generator version."
            )
        if request.prompt_version != meta.prompt_version:
            raise ReplayMismatchError(
                f"Replay prompt_version mismatch: current '{request.prompt_version}' != recorded '{meta.prompt_version}'."
            )
        if request.context_fingerprint != meta.context_fingerprint:
            raise ReplayMismatchError(
                f"Replay context_fingerprint mismatch: current '{request.context_fingerprint}' != recorded '{meta.context_fingerprint}'."
            )
        if request.model_id and request.model_id != meta.model_id:
            raise ReplayMismatchError(
                f"Replay model_id mismatch: requested '{request.model_id}' != recorded '{meta.model_id}'."
            )
        raw_text = meta.redacted_raw_response
        recomputed_fp = _response_sha256(raw_text)
        if recomputed_fp != meta.recorded_response_fingerprint:
            raise ReplayMismatchError(
                f"Replay response_fingerprint mismatch in '{self._metadata_path}': "
                f"expected '{meta.recorded_response_fingerprint}', found '{recomputed_fp}'."
            )
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ReplayMismatchError(
                f"Recorded replay payload in '{self._metadata_path}' is invalid JSON: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise ReplayMismatchError("Recorded replay JSON root must be an object.")
        return GenerationResponse(
            provider_id=meta.provider_id,
            model_id=meta.model_id,
            raw_text=raw_text,
            parsed_payload=payload,
            response_fingerprint=recomputed_fp,
            token_usage=dict(meta.execution_metadata.token_usage),
            latency_ms=0,
            attempts=1,
            is_replay=True,
            mode_label="replay",
            truncated_response=meta.truncated_response,
            source_replay_path=self._metadata_path.name,
        )


_BEARER_JSON_SAFE_RE = re.compile(r"Bearer\s+[^\s\"'}\]\\]+", re.IGNORECASE)


def _redact_provider_text(text: str, api_key: str | None) -> str:
    """Scrub Bearer tokens and literal API keys without corrupting surrounding JSON quotes."""
    cleaned = _BEARER_JSON_SAFE_RE.sub("Bearer [REDACTED]", text)
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    return cleaned


def validate_gemini_url(url: str) -> None:
    """Validate strictly HTTPS and explicit Gemini API host without credentials in URL."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ProviderError(f"Refusing non-HTTPS Gemini URL scheme '{parsed.scheme}'.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_GEMINI_HOSTS:
        raise ProviderError(
            f"Refusing unapproved Gemini host '{host}'; allowed={sorted(ALLOWED_GEMINI_HOSTS)}."
        )
    if parsed.query and "key=" in parsed.query.lower():
        raise ProviderError("API keys must never appear inside Gemini request URLs.")


class GeminiHTTPProvider:
    """Bounded stdlib HTTPS Gemini REST provider with strict host, redirect, byte, and secret controls."""

    def __init__(
        self,
        *,
        model_id: str,
        transport: Callable[[str, dict[str, str], bytes, float, int], tuple[int, bytes]] | None = None,
    ) -> None:
        if not model_id or not model_id.strip():
            raise ProviderError("GeminiHTTPProvider requires an explicit --model identifier.")
        cleaned_model = model_id.strip()
        if "/" in cleaned_model or ".." in cleaned_model or "?" in cleaned_model:
            raise ProviderError(f"Invalid Gemini model identifier: '{cleaned_model}'.")
        self.provider_id = "gemini"
        self.model_id = cleaned_model
        self._transport = transport

    def _build_endpoint(self) -> str:
        encoded_model = urllib.parse.quote(self.model_id, safe=".-_")
        url = f"{GEMINI_API_BASE}/v1beta/models/{encoded_model}:generateContent"
        validate_gemini_url(url)
        return url

    def _build_request_body(self, request: GenerationRequest) -> bytes:
        body = {
            "system_instruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_output_tokens,
                "responseMimeType": "application/json",
            },
        }
        return json.dumps(body, ensure_ascii=False).encode("utf-8")

    def _default_transport(
        self,
        url: str,
        headers: dict[str, str],
        body: bytes,
        timeout: float,
        max_bytes: int,
    ) -> tuple[int, bytes]:
        validate_gemini_url(url)
        opener = urllib.request.build_opener(_StrictNoRedirectHandler())
        req = urllib.request.Request(url=url, data=body, headers=headers, method="POST")
        try:
            with opener.open(req, timeout=timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise ProviderError(
                        f"Gemini HTTP response exceeded max_output_bytes={max_bytes}."
                    )
                return int(status), raw
        except urllib.error.HTTPError as exc:
            err_body = b""
            try:
                err_body = exc.read(1024)
            except OSError:
                pass
            if exc.code in {429, 500, 502, 503, 504}:
                raise RetryableProviderError(
                    f"Gemini API HTTP {exc.code}: {err_body.decode('utf-8', errors='replace')}"
                ) from exc
            raise ProviderError(
                f"Gemini API HTTP {exc.code}: {err_body.decode('utf-8', errors='replace')}"
            ) from exc
        except (TimeoutError, urllib.error.URLError, http.client.HTTPException) as exc:
            raise RetryableProviderError(f"Gemini HTTP transport failure: {exc}") from exc

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ProviderError(
                "GEMINI_API_KEY is not configured; live Gemini generation cannot proceed."
            )

        url = self._build_endpoint()
        req_bytes = self._build_request_body(request)
        if len(req_bytes) > request.max_request_bytes:
            raise ProviderError(
                f"Serialized Gemini HTTP request body ({len(req_bytes)} bytes) exceeds max_request_bytes={request.max_request_bytes}."
            )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }
        send_fn = self._transport or self._default_transport

        t0 = time.monotonic()
        attempts = 0
        last_exc: Exception | None = None
        for attempt in range(request.max_retries + 1):
            attempts = attempt + 1
            try:
                status, raw_bytes = send_fn(
                    url,
                    headers,
                    req_bytes,
                    request.timeout_seconds,
                    request.max_output_bytes,
                )
                if status in {429, 500, 502, 503, 504}:
                    raise RetryableProviderError(f"Gemini API transient HTTP {status}.")
                if status < 200 or status >= 300:
                    raise ProviderError(f"Gemini API returned non-2xx status {status}.")
                if len(raw_bytes) > request.max_output_bytes:
                    raise ProviderError(
                        f"Gemini HTTP response exceeded max_output_bytes={request.max_output_bytes}."
                    )
                break
            except RetryableProviderError as exc:
                last_exc = ProviderError(_redact_provider_text(str(exc), api_key))
                if attempt >= request.max_retries:
                    raise last_exc from exc
            except ProviderError as exc:
                raise ProviderError(_redact_provider_text(str(exc), api_key)) from exc
        else:  # pragma: no cover
            raise last_exc or ProviderError("Gemini request failed.")

        latency_ms = int((time.monotonic() - t0) * 1000)
        try:
            envelope = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError(
                _redact_provider_text(f"Invalid JSON in Gemini API response envelope: {exc}", api_key)
            ) from exc

        try:
            candidates = envelope.get("candidates") or []
            parts = candidates[0]["content"]["parts"]
            raw_text = "".join(str(p.get("text", "")) for p in parts).strip()
        except (IndexError, KeyError, TypeError, AttributeError) as exc:
            raise ProviderError("Gemini API response missing candidate text parts.") from exc

        raw_text = _redact_provider_text(raw_text, api_key)
        if len(raw_text.encode("utf-8")) > request.max_output_bytes:
            raise ProviderError(
                f"Extracted model text exceeds max_output_bytes={request.max_output_bytes}."
            )
        try:
            parsed_payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                _redact_provider_text(f"Gemini model returned malformed JSON task draft: {exc}", api_key)
            ) from exc
        if not isinstance(parsed_payload, dict):
            raise ProviderError("Gemini task draft JSON root must be an object.")

        usage_raw = envelope.get("usageMetadata") or {}
        usage = {
            k: int(usage_raw[k])
            for k in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")
            if isinstance(usage_raw.get(k), int)
        }
        return GenerationResponse(
            provider_id=self.provider_id,
            model_id=self.model_id,
            raw_text=raw_text,
            parsed_payload=parsed_payload,
            response_fingerprint=_response_sha256(raw_text),
            token_usage=usage,
            latency_ms=latency_ms,
            attempts=attempts,
            is_replay=False,
            mode_label="live",
            truncated_response=False,
        )


def inspect_historical_package(package_dir: Path) -> dict[str, Any]:
    """Read-only verification of an archived 1.0.0, 1.1.0, or 1.2.0 task package without mutation."""
    meta = _read_json_model(
        package_dir / "generation_metadata.json",
        GenerationMetadata,
        "GenerationMetadata",
    )
    spec = _read_json_model(
        package_dir / "task_spec.json",
        TaskSpecification,
        "TaskSpecification",
    )
    val = _read_json_model(
        package_dir / "validation.json",
        TaskValidationReport,
        "TaskValidationReport",
    )
    comp = _read_json_model(
        package_dir / "COMPLETE.json",
        PackageCompletionMarker,
        "PackageCompletionMarker",
    )
    recomputed_fp = _response_sha256(meta.redacted_raw_response)
    if recomputed_fp != meta.recorded_response_fingerprint:
        raise ReplayMismatchError(
            f"Historical package '{package_dir}' has tampered redacted_raw_response fingerprint."
        )
    return {
        "schema_version": meta.schema_version,
        "generator_version": meta.generator_version,
        "prompt_version": meta.prompt_version,
        "generation_id": meta.generation_id,
        "final_disposition": val.final_disposition,
        "recorded_response_fingerprint": meta.recorded_response_fingerprint,
        "spec_title": spec.task_title,
        "completed_files": comp.completed_files,
        "requires_historical_checkout_for_replay": meta.schema_version != SCHEMA_VERSION,
    }
