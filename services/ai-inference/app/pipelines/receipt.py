"""
Receipt pipeline: HuggingFace when `HF_API_TOKEN` is set; otherwise **offline analysis**
of user notes + image metadata only (no fake vendor names or invented receipt totals).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from ..hf_client import HFInferenceError, hf_image_to_text, hf_text_classification, hf_zero_shot
from ..inference_config import (
    HF_MODEL_BLIP,
    HF_MODEL_RECEIPT_NLI,
    HF_MODEL_SST,
    RECEIPT_NLI_LABELS,
    hf_token_set,
)
from .base import LayoutLMResult, TabularResult, TextClassResult


def _extract_money_hints(text: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    m = re.search(r"total[:\s]*([₹$€]?\s*[\d,]+\.?\d*)", text, re.I)
    if m:
        kv["total"] = m.group(1).strip()
    m2 = re.search(r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})", text)
    if m2:
        kv["date"] = m2.group(1)
    return kv


def _offline_notes_risk(notes: str) -> float:
    """Keyword risk from staff notes only — not fake random scores."""
    low = (notes or "").lower()
    base = 0.1
    if any(x in low for x in ("refund", "chargeback", "dispute", "fraud")):
        base += 0.35
    if any(x in low for x in ("urgent", "manager", "investigate")):
        base += 0.15
    return min(0.95, base)


def _offline_sentiment_label(notes: str) -> tuple[str, float]:
    low = (notes or "").lower()
    neg = sum(1 for w in ("not", "never", "bad", "wrong", "refund", "dispute") if w in low)
    pos = sum(1 for w in ("thanks", "ok", "good", "paid") if w in low)
    if neg > pos:
        return "NEGATIVE", 0.65
    if pos > neg:
        return "POSITIVE", 0.6
    return "NEUTRAL", 0.55


async def run_receipt_pipeline(
    image_bytes: bytes,
    transaction_notes: str,
    content_type: str | None = None,
) -> dict[str, Any]:
    if not image_bytes:
        raise ValueError("receipt: empty image bytes")
    t0 = datetime.now(timezone.utc).isoformat()
    notes = (transaction_notes or "").strip()
    fingerprint = hashlib.sha256(image_bytes).hexdigest()[:16]

    if hf_token_set():
        try:
            caption = await hf_image_to_text(HF_MODEL_BLIP, image_bytes, content_type)
            if not caption.strip():
                raise ValueError("receipt: image-to-text returned empty caption")
            text_for_sentiment = (notes or caption)[:2000]
            sent_label, sent_score, _sent_all = await hf_text_classification(
                HF_MODEL_SST, text_for_sentiment
            )
            merged = f"Image caption: {caption[:1200]}. User notes: {notes[:500]}"
            nli_label, nli_score, _nli_raw = await hf_zero_shot(
                HF_MODEL_RECEIPT_NLI, merged, RECEIPT_NLI_LABELS
            )
            lname = nli_label.lower()
            if "suspicious" in lname or "incomplete" in lname or "tamper" in lname:
                fraud = min(0.99, 0.4 + 0.55 * float(nli_score))
            elif "not a receipt" in lname or "wrong" in lname:
                fraud = min(0.99, 0.45 + 0.5 * float(nli_score))
            else:
                fraud = min(0.45, 0.08 + 0.2 * (1.0 - float(nli_score)))
            if (sent_label or "").upper() in ("NEGATIVE", "LABEL_0"):
                fraud = min(0.99, fraud + 0.12 * float(sent_score))
            layout = LayoutLMResult(
                model_id=HF_MODEL_BLIP,
                text_blocks=[{"type": "caption", "text": caption}],
                key_values=_extract_money_hints(caption),
                confidence=float(nli_score),
                raw={"content_type": content_type, "image_bytes": len(image_bytes)},
            )
            tab = TabularResult(
                model_id=f"tabular_nli+{HF_MODEL_RECEIPT_NLI}",
                fraud_score=round(fraud, 3),
                expense_cluster_id=None,
                feature_importance={
                    "nli_suspicious": float(nli_score) if "suspicious" in lname else 0.0,
                    "sentiment": float(sent_score),
                },
                raw={"nli_top_label": nli_label, "nli_model": HF_MODEL_RECEIPT_NLI},
            )
            nlp = TextClassResult(
                model_id=HF_MODEL_SST,
                category=(nli_label or "receipt")[:64],
                category_confidence=float(nli_score),
                sentiment="negative"
                if "NEG" in (sent_label or "").upper()
                else "positive"
                if "POS" in (sent_label or "").upper()
                else "neutral",
                tags=[sent_label, nli_label],
                raw={"sst_label": sent_label, "sst_score": sent_score, "sst_model": HF_MODEL_SST},
            )
            return {
                "version": 1,
                "pipeline": "receipt_v2_hf",
                "started_at": t0,
                "layoutlm": asdict(layout),
                "tabtransformer": asdict(tab),
                "distilbert": asdict(nlp),
                "odoo_payload": {
                    "summary": {
                        "fraud_risk": tab.fraud_score,
                        "expense_category": nlp.category,
                        "sentiment": nlp.sentiment,
                        "caption": caption,
                    },
                    "raw_model_outputs": {
                        "blip_model": HF_MODEL_BLIP,
                        "nli": {"label": nli_label, "score": nli_score, "model": HF_MODEL_RECEIPT_NLI},
                        "sentiment": {"label": sent_label, "score": sent_score, "model": HF_MODEL_SST},
                    },
                },
            }
        except (HFInferenceError, ValueError, Exception) as err:  # noqa: BLE001
            # Fall through to offline (e.g. HF down, bad image format)
            pass

    # --- Offline: no vision model; no invented receipt line items ---
    sent_l, sent_sc = _offline_sentiment_label(notes)
    fraud = _offline_notes_risk(notes)
    layout = LayoutLMResult(
        model_id="offline_metadata",
        text_blocks=[
            {
                "type": "offline_notice",
                "text": (
                    "Offline mode: vision models not used. "
                    f"Image fingerprint sha256[:16]={fingerprint}. "
                    f"Byte size={len(image_bytes)}. "
                    "Parse amounts from staff notes only."
                ),
            }
        ],
        key_values=_extract_money_hints(notes),
        confidence=0.55,
        raw={
            "content_type": content_type,
            "image_bytes": len(image_bytes),
            "fingerprint_sha256_16": fingerprint,
        },
    )
    tab = TabularResult(
        model_id="offline_keyword_risk",
        fraud_score=round(fraud, 3),
        expense_cluster_id=None,
        feature_importance={"notes_keywords": 1.0},
        raw={"source": "offline_notes"},
    )
    nlp = TextClassResult(
        model_id="offline_sentiment",
        category="notes_review",
        category_confidence=sent_sc,
        sentiment="negative" if "NEG" in sent_l else "positive" if "POS" in sent_l else "neutral",
        tags=[sent_l],
        raw={"label": sent_l, "score": sent_sc},
    )
    return {
        "version": 1,
        "pipeline": "receipt_offline_fallback",
        "started_at": t0,
        "layoutlm": asdict(layout),
        "tabtransformer": asdict(tab),
        "distilbert": asdict(nlp),
        "odoo_payload": {
            "summary": {
                "fraud_risk": tab.fraud_score,
                "expense_category": nlp.category,
                "sentiment": nlp.sentiment,
                "caption": None,
            },
            "raw_model_outputs": {
                "mode": "offline",
                "fingerprint_sha256_16": fingerprint,
            },
        },
    }
