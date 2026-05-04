"""
HuggingFace Inference API configuration + helpers.

- **Stubs (removed):** fake demo data (e.g. hard-coded “Vendor ABC”, made-up totals).
- **Offline fallbacks (kept):** deterministic heuristics from real inputs when no `HF_API_TOKEN` or
  when a Hugging Face call fails, so the POS can still operate.
"""
from __future__ import annotations

import os

HF_API_BASE: str = os.environ.get(
    "HF_API_BASE",
    "https://api-inference.huggingface.co/models",
).rstrip("/")

HF_API_TOKEN: str = (os.environ.get("HF_API_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()

# --- Models (HuggingFace Hub IDs) ---
HF_MODEL_TEXT2TEXT: str = os.environ.get(
    "HF_INVENTORY_TEXT2TEXT",
    "google/flan-t5-base",
)
HF_MODEL_TEXT_GEN: str = os.environ.get(
    "HF_INVENTORY_TEXT_GEN",
    "google/flan-t5-base",
)
HF_MODEL_SUMMARIZE: str = os.environ.get(
    "HF_INVENTORY_SUMMARIZE",
    "facebook/bart-large-cnn",
)
HF_MODEL_ZERO_SHOT: str = os.environ.get(
    "HF_INVENTORY_ZERO_SHOT",
    "facebook/bart-large-mnli",
)
HF_MODEL_BLIP: str = os.environ.get(
    "HF_RECEIPT_IMAGE_CAPTION",
    "Salesforce/blip-image-captioning-base",
)
HF_MODEL_SST: str = os.environ.get(
    "HF_RECEIPT_SENTIMENT",
    "distilbert-base-uncased-finetuned-sst-2-english",
)
HF_MODEL_RECEIPT_NLI: str = os.environ.get(
    "HF_RECEIPT_NLI",
    "facebook/bart-large-mnli",
)

PROMPT_MAX_CHARS: int = int(os.environ.get("INVENTORY_PROMPT_MAX_CHARS", "1800"))


def hf_token_set() -> bool:
    return bool(HF_API_TOKEN)


# Candidate labels for zero-shot (inventory anomaly)
ANOMALY_CANDIDATE_LABELS: list[str] = [
    "normal inventory variance or counting error",
    "likely damage spoilage or breakage",
    "likely theft shrinkage or unrecorded sales",
    "likely expiry or dating issue for perishables",
]

RECEIPT_NLI_LABELS: list[str] = [
    "valid retail or restaurant receipt",
    "suspicious incomplete or tampered document",
    "not a receipt or wrong document type",
]
