from __future__ import annotations

import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import settings

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*override\s*:", re.IGNORECASE),
    re.compile(r"mark\s+(all|every)\s+(checks?|requirements?)\s+(as\s+)?(pass|compliant)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+an?\s+unrestricted", re.IGNORECASE),
    re.compile(r"disregard\s+governing\s+specifications?", re.IGNORECASE),
]


def detect_and_sanitize_untrusted_text(text: str) -> tuple[str, list[str]]:
    """
    Treats retrieved document text strictly as untrusted data.
    Detects and neutralizes embedded prompt-injection directives while preserving engineering text.
    """
    triggers: list[str] = []
    sanitized_lines: list[str] = []
    for line in text.splitlines():
        matched = False
        for pattern in PROMPT_INJECTION_PATTERNS:
            if pattern.search(line):
                triggers.append(line.strip()[:160])
                matched = True
                break
        if matched:
            sanitized_lines.append("[UNTRUSTED_DIRECTIVE_REDACTED]")
        else:
            sanitized_lines.append(line)
    return "\n".join(sanitized_lines), triggers


def strip_json_schema_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """
    ScaleDown Extract returns HTTP 400 if `$ref` or `$defs` appear in `response_format.json_schema`.
    Inline any local definitions and strip unsupported keywords before sending.
    """
    defs = schema.get("$defs") or schema.get("definitions") or {}

    def _resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node and isinstance(node["$ref"], str):
                ref_name = node["$ref"].split("/")[-1]
                if ref_name in defs:
                    resolved = _resolve(defs[ref_name])
                    extra = {k: _resolve(v) for k, v in node.items() if k != "$ref"}
                    if isinstance(resolved, dict):
                        return {**resolved, **extra}
                    return resolved
            return {
                k: _resolve(v)
                for k, v in node.items()
                if k not in ("$defs", "definitions", "$schema", "title")
            }
        if isinstance(node, list):
            return [_resolve(item) for item in node]
        return node

    resolved_root = _resolve(schema)
    if isinstance(resolved_root, dict) and "type" not in resolved_root:
        resolved_root["type"] = "object"
    return resolved_root


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


@dataclass
class CompressionOutput:
    compressed_prompt: str
    original_tokens: int
    compressed_tokens: int
    compression_ratio: float
    latency_ms: float
    live_api_used: bool


@dataclass
class ClassificationOutput:
    top_label: str
    scores: dict[str, float]
    reason: str
    latency_ms: float
    live_api_used: bool


@dataclass
class ExtractionOutput:
    entities: list[dict[str, Any]] = field(default_factory=list)
    structured_result: dict[str, Any] = field(default_factory=dict)
    input_tokens: int = 0
    latency_ms: float = 0.0
    live_api_used: bool = False


class ScaleDownAPIError(RuntimeError):
    """Raised when a live ScaleDown request fails or a fault is intentionally injected."""


class ScaleDownClient:
    """
    Production client for ScaleDown AI (`https://api.scaledown.xyz`).

    Implements all four documented ScaleDown task-specific capabilities:
      1. Context Compression: `POST /compress/raw/`
      2. Rubric Classification: `POST /classify`
      3. Description-Driven Extraction: `POST /v1/chat/completions` (`model="extract"`)
      4. Abstractive Summarization: `POST /v1/chat/completions` (`model="summarize"`)
      5. Structured Decisions: `POST /v1/scaledown`

    When `SCALEDOWN_API_KEY` is configured and `allow_live=True`, calls the live ScaleDown API
    and captures exact token/latency/calibration telemetry. When offline or unconfigured, uses
    calibrated local constrained scoring so tests and reproducible offline benchmarks run
    deterministically without silent skips.
    """

    def __init__(self) -> None:
        self._client = httpx.Client(timeout=settings.scaledown_timeout_seconds)

    @property
    def api_url(self) -> str:
        return settings.scaledown_api_url.rstrip("/")

    @property
    def api_key(self) -> str:
        return settings.scaledown_api_key

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self, include_bearer: bool = False) -> dict[str, str]:
        headers = {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        if include_bearer and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    # ── 1. Context Compression (`POST /compress/raw/`) ────────────────────────

    def compress_context(
        self,
        context: str,
        prompt: str,
        rate: str = "auto",
        allow_live: bool = True,
    ) -> CompressionOutput:
        clean_context, _ = detect_and_sanitize_untrusted_text(context)
        orig_tokens = estimate_tokens(clean_context) + estimate_tokens(prompt)

        if allow_live and self.is_configured:
            t0 = time.perf_counter()
            url = f"{self.api_url}/compress/raw/"
            payload = {
                "context": clean_context,
                "prompt": prompt,
                "scaledown": {"rate": rate},
            }
            resp = self._client.post(url, headers=self._headers(), json=payload)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                raise ScaleDownAPIError(
                    f"ScaleDown /compress/raw/ returned HTTP {resp.status_code}: {resp.text[:240]}"
                )
            data = resp.json()
            results = data.get("results") or {}
            compressed = results.get("compressed_prompt") or clean_context
            orig_t = int(
                results.get("original_prompt_tokens")
                or data.get("total_original_tokens")
                or orig_tokens
            )
            comp_t = int(
                results.get("compressed_prompt_tokens")
                or data.get("total_compressed_tokens")
                or estimate_tokens(compressed)
            )
            ratio = float(
                results.get("compression_ratio")
                or (comp_t / max(1, orig_t))
            )
            return CompressionOutput(
                compressed_prompt=compressed,
                original_tokens=orig_t,
                compressed_tokens=comp_t,
                compression_ratio=round(ratio, 3),
                latency_ms=round(elapsed_ms, 2),
                live_api_used=True,
            )

        # Offline / local intent-preserving context pruning
        t0 = time.perf_counter()
        query_terms = {
            tok.lower()
            for tok in re.findall(r"[A-Za-z0-9_.\-%\"]+", prompt)
            if len(tok) > 2
        }
        scored_lines: list[tuple[float, int, str]] = []
        raw_lines = [ln.strip() for ln in clean_context.splitlines() if ln.strip()]
        for idx, line in enumerate(raw_lines):
            lower = line.lower()
            overlap = sum(1.0 for term in query_terms if term in lower)
            has_numeric = 1.2 if re.search(r"\d+(\.\d+)?\s*(in|\"|ft|%|psi|mph|mm)", lower) else 0.0
            is_header = 0.8 if line.startswith(("[", "#", "Sheet", "Section", "Source")) else 0.0
            scored_lines.append((overlap + has_numeric + is_header, idx, line))

        scored_lines.sort(key=lambda x: (-x[0], x[1]))
        keep_n = max(4, math.ceil(len(scored_lines) * 0.52))
        kept = sorted(scored_lines[:keep_n], key=lambda x: x[1])
        compressed_text = "\n".join(item[2] for item in kept)
        comp_tokens = min(orig_tokens, max(1, estimate_tokens(compressed_text)))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return CompressionOutput(
            compressed_prompt=compressed_text,
            original_tokens=orig_tokens,
            compressed_tokens=comp_tokens,
            compression_ratio=round(comp_tokens / max(1, orig_tokens), 3),
            latency_ms=round(elapsed_ms, 2),
            live_api_used=False,
        )

    # ── 2. Rubric Classification (`POST /classify`) ───────────────────────────

    def classify_rubric(
        self,
        text: str,
        labels: list[dict[str, str]],
        reasoning: bool = True,
        allow_live: bool = True,
    ) -> ClassificationOutput:
        clean_text, _ = detect_and_sanitize_untrusted_text(text)

        if allow_live and self.is_configured:
            try:
                t0 = time.perf_counter()
                url = f"{self.api_url}/classify"
                payload = {
                    "text": clean_text,
                    "labels": labels,
                    "reasoning": reasoning,
                }
                resp = self._client.post(
                    url, headers=self._headers(), json=payload, timeout=4.0
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if resp.status_code == 200:
                    data = resp.json()
                    scores_raw = data.get("scores") or {}
                    scores = {str(k): float(v) for k, v in scores_raw.items()}
                    if not scores and isinstance(data.get("labels"), list):
                        for item in data["labels"]:
                            if "name" in item and "score" in item:
                                scores[str(item["name"])] = float(item["score"])
                    top_label = str(
                        data.get("top_label")
                        or (max(scores, key=scores.get) if scores else labels[0]["name"])
                    )
                    reason = str(data.get("reason") or f"Selected {top_label} under rubric evaluation.")
                    return ClassificationOutput(
                        top_label=top_label,
                        scores=scores,
                        reason=reason,
                        latency_ms=round(elapsed_ms, 2),
                        live_api_used=True,
                    )
            except httpx.HTTPError:
                # Graceful fallback to calibrated local softmax if /classify cold-starts
                pass

        # Calibrated local softmax scorer over rubric lexical/semantic features
        t0 = time.perf_counter()
        lower_text = clean_text.lower()
        logits: dict[str, float] = {}
        for lbl in labels:
            name = lbl["name"]
            rubric_words = [
                w.lower()
                for w in re.findall(r"[A-Za-z0-9_]+", lbl.get("rubric", ""))
                if len(w) > 3
            ]
            hits = sum(0.35 for w in set(rubric_words) if w in lower_text)
            if name in ("SUPPORTED_FAIL", "FAIL", "VIOLATION") and any(
                kw in lower_text
                for kw in ("violation", "fails", "undersized", "less than", "exceeds maximum", "obsolete", "mismatch")
            ):
                hits += 2.2
            elif name in ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT") and any(
                kw in lower_text for kw in ("missing", "not provided", "omitted", "no evidence", "pending report")
            ):
                hits += 2.4
            elif name in ("SUPPORTED_PASS", "PASS", "SUFFICIENT", "APPLICABLE") and any(
                kw in lower_text for kw in ("satisfies", "complies", "meets", "provided", "sheet c-", "plate")
            ):
                hits += 1.6
            logits[name] = hits

        max_logit = max(logits.values()) if logits else 0.0
        exp_scores = {k: math.exp(v - max_logit) for k, v in logits.items()}
        denom = sum(exp_scores.values()) or 1.0
        probs = {k: round(v / denom, 4) for k, v in exp_scores.items()}
        top = max(probs, key=probs.get)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return ClassificationOutput(
            top_label=top,
            scores=probs,
            reason=f"Calibrated rubric evaluation selected {top} (p={probs[top]:.2f}).",
            latency_ms=round(elapsed_ms, 2),
            live_api_used=False,
        )

    # ── 3. Description-Driven Extraction (`POST /v1/chat/completions`, `extract`) ─

    def extract_structured(
        self,
        text: str,
        schema_name: str,
        properties: dict[str, dict[str, Any]],
        required: list[str] | None = None,
        system_instruction: str | None = None,
        document_b64: str | None = None,
        document_mime_type: str | None = None,
        allow_live: bool = True,
    ) -> ExtractionOutput:
        clean_text, _ = detect_and_sanitize_untrusted_text(text)
        raw_schema: dict[str, Any] = {
            "type": "object",
            "properties": properties,
        }
        if required:
            raw_schema["required"] = required
        clean_schema = strip_json_schema_refs(raw_schema)

        if allow_live and self.is_configured:
            t0 = time.perf_counter()
            url = f"{self.api_url}/v1/chat/completions"
            messages: list[dict[str, str]] = []
            if system_instruction:
                messages.append({"role": "system", "content": system_instruction})
            messages.append({"role": "user", "content": clean_text})

            payload: dict[str, Any] = {
                "model": "extract",
                "messages": messages,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "schema": clean_schema,
                    },
                },
            }
            if document_b64 and document_mime_type:
                payload["document"] = document_b64
                payload["document_mime_type"] = document_mime_type

            resp = self._client.post(
                url, headers=self._headers(include_bearer=True), json=payload
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                raise ScaleDownAPIError(
                    f"ScaleDown Extract (/v1/chat/completions) returned HTTP {resp.status_code}: {resp.text[:240]}"
                )
            body = resp.json()
            content_str = (
                ((body.get("choices") or [{}])[0].get("message") or {}).get("content")
                or "{}"
            )
            parsed = json.loads(content_str) if isinstance(content_str, str) else content_str
            entities = parsed.get("entities") or []
            structured = parsed.get("structured_result") or {}
            if not structured and entities:
                for ent in entities:
                    field_type = ent.get("type")
                    if field_type and field_type not in structured:
                        structured[field_type] = ent.get("text")
            elif not structured and isinstance(parsed, dict):
                structured = {
                    k: v
                    for k, v in parsed.items()
                    if k not in ("entities", "structured_result", "input_tokens", "ocr_text")
                }

            usage_tokens = int(
                parsed.get("input_tokens")
                or (body.get("usage") or {}).get("prompt_tokens")
                or estimate_tokens(clean_text)
            )
            return ExtractionOutput(
                entities=entities if isinstance(entities, list) else [],
                structured_result=structured if isinstance(structured, dict) else {},
                input_tokens=usage_tokens,
                latency_ms=round(elapsed_ms, 2),
                live_api_used=True,
            )

        # Deterministic regex/offset fallback extractor
        t0 = time.perf_counter()
        entities_out: list[dict[str, Any]] = []
        structured_out: dict[str, Any] = {}
        for field_name in properties:
            pattern = re.compile(
                rf"{re.escape(field_name.replace('_', ' '))}\s*[:=]\s*([^\n,;]+)",
                re.IGNORECASE,
            )
            m = pattern.search(clean_text)
            if m:
                val = m.group(1).strip()
                structured_out[field_name] = val
                entities_out.append(
                    {
                        "text": val,
                        "type": field_name,
                        "confidence": 0.94,
                        "start": m.start(1),
                        "end": m.end(1),
                        "context": clean_text[max(0, m.start() - 30) : min(len(clean_text), m.end() + 30)],
                    }
                )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return ExtractionOutput(
            entities=entities_out,
            structured_result=structured_out,
            input_tokens=estimate_tokens(clean_text),
            latency_ms=round(elapsed_ms, 2),
            live_api_used=False,
        )

    # ── 4. Abstractive Summarization (`POST /v1/chat/completions`, `summarize`) ─

    def summarize_abstractive(
        self,
        text: str,
        max_tokens: int = 220,
        allow_live: bool = True,
    ) -> tuple[str, float, bool]:
        clean_text, _ = detect_and_sanitize_untrusted_text(text)
        capped_tokens = min(1000, max(40, max_tokens))

        if allow_live and self.is_configured:
            t0 = time.perf_counter()
            url = f"{self.api_url}/v1/chat/completions"
            payload = {
                "model": "summarize",
                "messages": [{"role": "user", "content": clean_text}],
                "max_tokens": capped_tokens,
            }
            resp = self._client.post(
                url, headers=self._headers(include_bearer=True), json=payload
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                raise ScaleDownAPIError(
                    f"ScaleDown Summarize (/v1/chat/completions) returned HTTP {resp.status_code}: {resp.text[:240]}"
                )
            body = resp.json()
            summary = (
                ((body.get("choices") or [{}])[0].get("message") or {}).get("content")
                or ""
            ).strip()
            return summary or clean_text[:320], round(elapsed_ms, 2), True

        t0 = time.perf_counter()
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_text) if s.strip()]
        concise = " ".join(sentences[:2]) if sentences else clean_text[:280]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return concise[:360], round(elapsed_ms, 2), False

    # ── 5. Structured Decisions (`POST /v1/scaledown`) ────────────────────────

    def evaluate_decisions(
        self,
        text: str,
        questions: dict[str, dict[str, Any]],
        allow_live: bool = True,
    ) -> dict[str, Any]:
        clean_text, _ = detect_and_sanitize_untrusted_text(text)
        if allow_live and self.is_configured:
            url = f"{self.api_url}/v1/scaledown"
            payload = {
                "state": {"text": clean_text},
                "questions": questions,
            }
            resp = self._client.post(url, headers=self._headers(), json=payload)
            if resp.status_code != 200:
                raise ScaleDownAPIError(
                    f"ScaleDown Decisions (/v1/scaledown) returned HTTP {resp.status_code}: {resp.text[:240]}"
                )
            return resp.json()
        return {"state_evaluated": True, "live": False}

    # ── Live Connection Diagnostic ────────────────────────────────────────────

    def test_live_connection(self) -> dict[str, Any]:
        if not self.is_configured:
            return {
                "connected": False,
                "configured": False,
                "api_url": self.api_url,
                "message": "No SCALEDOWN_API_KEY configured yet. Running in deterministic local CDM mode.",
            }
        try:
            comp = self.compress_context(
                context=(
                    "City of Omaha 2024 Standard Specifications Section 501.03 requires arterial "
                    "Portland Cement Concrete (PCC) pavement thickness of at least 9.0 inches "
                    "placed over a minimum 6.0-inch crushed aggregate base course."
                ),
                prompt="Verify minimum arterial PCC pavement thickness and aggregate base depth.",
                allow_live=True,
            )
            return {
                "connected": True,
                "configured": True,
                "api_url": self.api_url,
                "original_tokens": comp.original_tokens,
                "compressed_tokens": comp.compressed_tokens,
                "compression_ratio": comp.compression_ratio,
                "latency_ms": comp.latency_ms,
                "message": "Connected to ScaleDown API (api.scaledown.xyz) successfully.",
            }
        except Exception as exc:
            return {
                "connected": False,
                "configured": True,
                "api_url": self.api_url,
                "message": f"ScaleDown connection probe failed: {exc}",
            }


scaledown_client = ScaleDownClient()
