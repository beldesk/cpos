"""
HuggingFace Inference API — async httpx. No stubs; callers must handle httpx errors.
"""
from __future__ import annotations

import base64
import os
from typing import Any, cast

import httpx

from .inference_config import HF_API_BASE, HF_API_TOKEN, PROMPT_MAX_CHARS

DEFAULT_TIMEOUT = float(os.environ.get("HF_INFERENCE_TIMEOUT_S", "60"))


class HFInferenceError(Exception):
    def __init__(self, message: str, status_code: int | None = None, body: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def _headers() -> dict[str, str]:
    h: dict[str, str] = {"Content-Type": "application/json"}
    if not HF_API_TOKEN:
        return h
    h["Authorization"] = f"Bearer {HF_API_TOKEN}"
    return h


def _clip(s: str) -> str:
    s = s.strip()
    if len(s) > PROMPT_MAX_CHARS:
        return s[: PROMPT_MAX_CHARS - 3] + "..."
    return s


def _check_response(r: httpx.Response) -> None:
    if r.is_success:
        return
    body = (r.text or "")[:2000]
    try:
        j = r.json()
        if isinstance(j, dict) and "error" in j:
            body = str(j.get("error", body))
    except Exception:
        pass
    raise HFInferenceError(
        f"HuggingFace API error: {r.status_code} {r.reason_phrase}",
        status_code=r.status_code,
        body=body,
    )


def _get_generated(data: Any) -> str:
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            g = first.get("generated_text")
            if isinstance(g, str):
                return g
    if isinstance(data, dict) and "generated_text" in data:
        return str(data["generated_text"])
    if isinstance(data, str):
        return data
    return str(data)


async def hf_text2text(
    model: str,
    instruction: str,
    *,
    max_length: int = 256,
) -> str:
    """T5/FLAN text2text generation (used for JSON-style outputs)."""
    url = f"{HF_API_BASE}/{model}"
    body: dict[str, Any] = {
        "inputs": _clip(instruction),
        "parameters": {
            "max_length": max(32, min(max_length, 512)),
            "do_sample": False,
            "num_beams": 2,
        },
    }
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        r = await client.post(url, json=body, headers=_headers())
    _check_response(r)
    return _get_generated(r.json()).strip()


async def hf_text_generation(
    model: str,
    prompt: str,
    *,
    max_new_tokens: int = 150,
) -> str:
    """Causal LM continuation."""
    url = f"{HF_API_BASE}/{model}"
    body: dict[str, Any] = {
        "inputs": _clip(prompt),
        "parameters": {
            "max_new_tokens": max(16, min(max_new_tokens, 256)),
            "return_full_text": False,
            "do_sample": False,
        },
    }
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        r = await client.post(url, json=body, headers=_headers())
    _check_response(r)
    return _get_generated(r.json()).strip()


async def hf_summarization(model: str, text: str) -> str:
    url = f"{HF_API_BASE}/{model}"
    body: dict[str, Any] = {
        "inputs": _clip(text),
        "parameters": {
            "max_length": 200,
            "min_length": 24,
            "do_sample": False,
        },
    }
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        r = await client.post(url, json=body, headers=_headers())
    _check_response(r)
    data = r.json()
    if isinstance(data, list) and data:
        s = data[0].get("summary_text")
        if isinstance(s, str):
            return s
    if isinstance(data, dict):
        s = data.get("summary_text")
        if isinstance(s, str):
            return s
    raise HFInferenceError("Unexpected summarization response shape", body=str(data)[:1000])


async def hf_zero_shot(
    model: str,
    text: str,
    candidate_labels: list[str],
) -> tuple[str, float, dict[str, Any]]:
    url = f"{HF_API_BASE}/{model}"
    body: dict[str, Any] = {
        "inputs": _clip(text),
        "parameters": {
            "candidate_labels": candidate_labels,
            "multi_label": False,
        },
    }
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        r = await client.post(url, json=body, headers=_headers())
    _check_response(r)
    data = r.json()
    out = cast(dict[str, Any], data if isinstance(data, dict) else {})
    labels = out.get("labels")
    scores = out.get("scores")
    if isinstance(labels, list) and labels and isinstance(scores, list) and scores:
        return str(labels[0]), float(scores[0]), out
    raise HFInferenceError("Unexpected zero-shot response shape", body=str(data)[:1000])


async def hf_zero_shot_all_scores(
    model: str,
    text: str,
    candidate_labels: list[str],
) -> list[tuple[str, float]]:
    """All (label, score) pairs from zero-shot NLI, sorted by score descending."""
    url = f"{HF_API_BASE}/{model}"
    body: dict[str, Any] = {
        "inputs": _clip(text),
        "parameters": {
            "candidate_labels": candidate_labels,
            # HF returns a score for each label; multi_label is for entailment type
            "multi_label": False,
        },
    }
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        r = await client.post(url, json=body, headers=_headers())
    _check_response(r)
    data = r.json()
    out = cast(dict[str, Any], data if isinstance(data, dict) else {})
    labels = out.get("labels")
    scores = out.get("scores")
    if not (isinstance(labels, list) and isinstance(scores, list) and len(labels) == len(scores)):
        raise HFInferenceError("Unexpected zero-shot (multi) response shape", body=str(data)[:1000])
    pairs: list[tuple[str, float]] = []
    for i, lab in enumerate(labels):
        if isinstance(lab, str) and i < len(scores):
            try:
                pairs.append((lab, float(scores[i])))
            except (TypeError, ValueError):
                pass
    pairs.sort(key=lambda x: -x[1])
    return pairs


async def hf_text_classification(
    model: str,
    text: str,
) -> tuple[str, float, list[dict[str, Any]]]:
    """Sequence classification (e.g. DistilBERT SST-2)."""
    url = f"{HF_API_BASE}/{model}"
    body: dict[str, Any] = {"inputs": _clip(text)}
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        r = await client.post(url, json=body, headers=_headers())
    _check_response(r)
    data = r.json()
    if isinstance(data, list) and data and isinstance(data[0], list) and data[0]:
        top = data[0][0] if isinstance(data[0], list) else data[0]
        if isinstance(top, dict) and "label" in top:
            return str(top["label"]), float(top.get("score", 0.0)), cast(list, data[0])
    if isinstance(data, list) and data and isinstance(data[0], dict):
        d = data[0]
        if "label" in d:
            return str(d["label"]), float(d.get("score", 0.0)), [d]
    raise HFInferenceError("Unexpected text-classification response shape", body=str(data)[:1000])


async def hf_image_to_text(
    model: str, image_bytes: bytes, content_type: str | None = None
) -> str:
    """BLIP / image-to-text on HuggingFace Inference API (base64 in JSON `inputs`)."""
    url = f"{HF_API_BASE}/{model}"
    b64 = base64.b64encode(image_bytes).decode("ascii")
    mime = (content_type or "image/jpeg").split(";")[0].strip() or "image/jpeg"
    variants: list[dict[str, Any]] = [
        {"inputs": b64},
        {"inputs": f"data:{mime};base64,{b64}"},
    ]
    def _caption(data: Any) -> str | None:
        if isinstance(data, list) and data and isinstance(data[0], dict):
            cap = data[0].get("generated_text")
            if isinstance(cap, str) and cap.strip():
                return cap.strip()
        if isinstance(data, dict) and "generated_text" in data:
            t = str(data["generated_text"]).strip()
            return t or None
        if isinstance(data, str) and data.strip():
            return data.strip()
        return None

    last_err: str | None = None
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        for body in variants:
            r = await client.post(url, json=body, headers=_headers())
            if not r.is_success:
                last_err = f"{r.status_code}: {r.text[:500]!s}"
                continue
            text = _caption(r.json())
            if text:
                return text
            last_err = f"200 but empty caption for {body.keys()!s}"
    raise HFInferenceError(
        f"image_to_text failed for {model}: {last_err}",
        body=last_err,
    )
