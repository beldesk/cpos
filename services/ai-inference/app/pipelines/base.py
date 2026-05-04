"""
Modular base types — swap or subclass for fine-tuned / commercial checkpoints.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class LayoutLMResult:
    """OCR + layout: vendor, line items, totals, tax hints (schema may vary by checkpoint)."""
    model_id: str
    text_blocks: list[dict[str, Any]] = field(default_factory=list)
    key_values: dict[str, str] = field(default_factory=dict)  # e.g. "total" -> "₹1,234.00"
    confidence: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class TabularResult:
    """Structured risk / pattern scores from tabular MLP-Transformer (TabTransformer-style)."""
    model_id: str
    fraud_score: float  # 0..1
    expense_cluster_id: int | None
    feature_importance: dict[str, float] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class TextClassResult:
    """DistilBERT (or any seq classifier) for notes + line text."""
    model_id: str
    category: str
    category_confidence: float
    sentiment: str  # positive / neutral / negative
    tags: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


class DocumentEncoder(Protocol):
    def encode_image(self, image_bytes: bytes, content_type: str | None) -> LayoutLMResult: ...


class TabularScorer(Protocol):
    def score(
        self,
        layout: LayoutLMResult,
        user_notes: str,
    ) -> TabularResult: ...


class TextClassifier(Protocol):
    def classify(self, text: str) -> TextClassResult: ...


# Default stub model IDs (replace in env or registry)
DEFAULT_LAYOUTLM = "stub-layoutlmv3-base"
DEFAULT_TAB = "stub-tabtransformer"
DEFAULT_BERT = "distilbert-base-uncased-finetuned-sst-2-english"  # placeholder name only
