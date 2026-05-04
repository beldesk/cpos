"""
Structured logger for all inventory / receipt inference (latency, feature, model).
Use logger name "ai_inference" for log aggregation in ops.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

log = logging.getLogger("ai_inference")
if not log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [ai-inference] %(message)s"
        )
    )
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False


def log_inference(
    feature: str,
    model_used: str,
    latency_ms: float,
    *,
    success: bool = True,
    error: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    record: dict[str, Any] = {
        "event": "inference",
        "feature": feature,
        "model_used": model_used,
        "latency_ms": round(latency_ms, 2),
        "success": success,
    }
    if error:
        record["error"] = error
    if extra:
        for k, v in extra.items():
            if k in record:
                continue
            # avoid huge blobs
            if k == "raw_preview" and isinstance(v, str) and len(v) > 400:
                record[k] = v[:400] + "…"
            else:
                record[k] = v
    try:
        log.info("%s", json.dumps(record, default=str, ensure_ascii=True))
    except Exception:
        log.info("inference feature=%s model=%s ms=%.2f", feature, model_used, latency_ms)


def timing_start() -> float:
    return time.perf_counter()


def timing_ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000.0
