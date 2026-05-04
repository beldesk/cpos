"""
Inventory intelligence: try HuggingFace when configured; otherwise or on API errors,
use **offline heuristics** (formulas and rules on your data — not fake stub demos).
"""
from __future__ import annotations

import json
import math
import re
from typing import Any

from ..hf_client import HFInferenceError, hf_summarization, hf_text2text, hf_zero_shot
from ..inference_config import (
    ANOMALY_CANDIDATE_LABELS,
    HF_MODEL_SUMMARIZE,
    HF_MODEL_TEXT2TEXT,
    HF_MODEL_ZERO_SHOT,
    PROMPT_MAX_CHARS,
    hf_token_set,
)
from ..inference_log import log_inference, timing_ms, timing_start


def _parse_json_loose(text: str) -> dict[str, Any] | None:
    text = text.strip()
    m = re.search(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _as_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _as_int(x: Any) -> int:
    return int(float(x)) if x is not None and str(x).strip() != "" else 0


# --- Offline heuristics (derived from payload) ---


def _offline_low_stock(product: str, stock: float, avg_daily: float) -> dict[str, Any]:
    avg = max(avg_daily, 0.0)
    if avg <= 1e-9:
        days = 999.0 if stock > 0 else 0.0
    else:
        days = stock / avg
    reorder = bool(days <= 7.0 or (avg > 0 and stock < 3 * avg))
    conf = 0.72 + min(0.25, 0.02 * min(10, max(0.0, 14 - days)))
    return {
        "days_until_stockout": round(days, 2),
        "reorder_recommended": reorder,
        "rationale": (
            f"Offline: at {avg_daily:.2f} units/day, {stock:.1f} units last ~{days:.1f} days."
            if avg > 0
            else "Offline: no recent sales — cannot project days to stockout from averages."
        ),
        "confidence": round(min(0.99, conf), 3),
    }


def _offline_eod_text(rows: list[dict[str, Any]]) -> str:
    n = len(rows)
    lines: list[str] = []
    for r in rows[:30]:
        p = str(r.get("product", "?"))
        o = r.get("opening_stock")
        s = r.get("units_sold")
        c = r.get("closing_stock")
        o_f, s_f, c_f = _as_float(o), _as_float(s), _as_float(c)
        implied = o_f - s_f
        v = c_f - implied
        lines.append(
            f"- {p}: opening {o}, sold {s}, closing {c} (book vs close variance hint {v:+.1f})"
        )
    rest = f"\n... and {n - 30} more lines." if n > 30 else ""
    return (
        f"End-of-day inventory snapshot (offline): {n} line(s). "
        f"Review lines with high absolute variance in Odoo.\n"
        f"{chr(10).join(lines)}{rest}"
    )


def _offline_anomaly_line(e: float, a: float) -> tuple[str, str, float, bool]:
    delta = a - e
    th = max(2.0, 0.15 * max(abs(e), 1.0))
    is_anom = abs(delta) > 1e-6 and abs(delta) > th
    if not is_anom:
        return ANOMALY_CANDIDATE_LABELS[0], "normal_variance", 0.78, False
    if delta < -0.1 * max(abs(e), 1.0):
        return ANOMALY_CANDIDATE_LABELS[2], "theft_or_shrinkage", 0.72, True
    if abs(delta) > 0.2 * max(abs(e), 1.0):
        return ANOMALY_CANDIDATE_LABELS[1], "damage_spoilage", 0.7, True
    return ANOMALY_CANDIDATE_LABELS[3], "expiry_dating", 0.65, True


def _offline_reorder(closing: float, lead: float, demand: float) -> dict[str, Any]:
    target = 3.0 * max(0.0, demand) * max(0.0, lead)
    need = max(0.0, target - closing)
    qty = int(math.ceil(need)) if need > 0.05 else 0
    if demand > 0 and closing < 2 * demand:
        urgency = "high"
    elif demand > 0 and closing < 5 * demand:
        urgency = "medium"
    else:
        urgency = "low"
    return {
        "reorder_qty": qty,
        "urgency": urgency,
        "target_cover_days": 3.0 * max(lead, 0.01),
        "rationale": (
            f"Offline: cover ~3× lead time ({lead} d) at {demand:.2f} units/day vs closing {closing:.1f}."
        ),
        "confidence": 0.76,
    }


def _map_label_to_reason(label: str) -> str:
    low = label.lower()
    if "theft" in low or "shrinkage" in low:
        return "theft_or_shrinkage"
    if "damage" in low or "spoilage" in low or "breakage" in low:
        return "damage_spoilage"
    if "expiry" in low or "perishable" in low or "dating" in low:
        return "expiry_dating"
    if "normal" in low or "counting" in low or "variance" in low:
        return "normal_variance"
    return "unknown"


def _build_daily_bullet(rows: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for r in rows:
        p = str(r.get("product", "?"))
        o = r.get("opening_stock")
        s = r.get("units_sold")
        c = r.get("closing_stock")
        lines.append(f"{p}: open={o} sold={s} close={c}")
    return "\n".join(lines)


async def run_low_stock_alert(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    product = str(payload.get("product", "Product"))
    stock = _as_float(payload.get("current_stock"))
    avg_daily = _as_float(payload.get("avg_daily_sales_7d"))
    model_used = HF_MODEL_TEXT2TEXT

    if hf_token_set():
        try:
            instruction = (
                "You are a retail inventory model. Return one JSON object only, no markdown. "
                'Keys: "days_until_stockout" (number, use 0 if out of stock), '
                '"reorder" (boolean), "reason" (one short string). '
                f"Data: product name: {product[:120]!r}, current_stock: {stock}, "
                f"avg_daily_units_sold_last_7_days: {avg_daily}."
            )
            gen = await hf_text2text(model_used, instruction, max_length=256)
            parsed = _parse_json_loose(gen)
            if isinstance(parsed, dict) and "days_until_stockout" in parsed:
                d = _as_float(parsed.get("days_until_stockout"))
                r = bool(parsed.get("reorder", parsed.get("reorder_recommended", False)))
                reason = str(parsed.get("reason", ""))[:500]
                out = {
                    "feature": "low_stock_alert",
                    "product": product,
                    "result": {
                        "days_until_stockout": round(d, 2),
                        "reorder_recommended": r,
                        "rationale": reason,
                        "source": "hf_text2text",
                    },
                    "confidence": 0.88,
                    "model_used": model_used,
                    "latency_ms": timing_ms(t0),
                }
                log_inference("low_stock_alert", model_used, out["latency_ms"], extra={"source": "hf"})
                return out
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(
                "low_stock_alert", model_used, timing_ms(t0), success=False, error=str(e)
            )

    r_off = _offline_low_stock(product, stock, avg_daily)
    out = {
        "feature": "low_stock_alert",
        "product": product,
        "result": {**r_off, "source": "offline_heuristic"},
        "confidence": float(r_off.get("confidence", 0.75)),
        "model_used": "offline_heuristic",
        "latency_ms": timing_ms(t0),
    }
    log_inference("low_stock_alert", "offline_heuristic", out["latency_ms"])
    return out


async def run_daily_summary(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    rows = payload.get("rows")
    if not isinstance(rows, list):
        rows = []
    rows = [r for r in rows if isinstance(r, dict)][:100]
    if not rows:
        raise ValueError("eod_stock_summary: payload.rows must be a non-empty list of line objects")
    text_in = _build_daily_bullet([dict(x) for x in rows])  # type: ignore[arg-type]
    if len(text_in) < 2:
        raise ValueError("eod_stock_summary: rows produced no text")
    text_in = text_in[:PROMPT_MAX_CHARS]
    model_used = HF_MODEL_SUMMARIZE
    n = len(rows)

    if hf_token_set():
        try:
            hf_text = (
                f"End-of-day stock movements for a retail or restaurant back office. "
                f"Summarise in three sentences for a manager. Data:\n{text_in}\n"
            )
            summary = await hf_summarization(model_used, hf_text)
            if summary and summary.strip():
                out = {
                    "feature": "eod_stock_summary",
                    "product": None,
                    "result": {
                        "summary": summary.strip(),
                        "line_count": n,
                        "source": "hf_summarization",
                    },
                    "confidence": 0.9,
                    "model_used": model_used,
                    "latency_ms": timing_ms(t0),
                }
                log_inference("daily_summary", model_used, out["latency_ms"], extra={"lines": n})
                return out
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(
                "daily_summary", model_used, timing_ms(t0), success=False, error=str(e)
            )

    summary = _offline_eod_text(rows)
    out = {
        "feature": "eod_stock_summary",
        "product": None,
        "result": {
            "summary": summary,
            "line_count": n,
            "source": "offline_template",
        },
        "confidence": 0.78,
        "model_used": "offline_template",
        "latency_ms": timing_ms(t0),
    }
    log_inference("daily_summary", "offline_template", out["latency_ms"], extra={"lines": n})
    return out


async def run_anomaly_detection(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    log_lines = payload.get("stock_delta_log")
    if not isinstance(log_lines, list) or not log_lines:
        raise ValueError("wastage_anomaly_detection: stock_delta_log must be a non-empty list")
    model_used = HF_MODEL_ZERO_SHOT
    results: list[dict[str, Any]] = []
    all_scores: list[float] = []
    token = hf_token_set()

    for i, line in enumerate(log_lines[:50]):
        if not isinstance(line, dict):
            continue
        product = str(line.get("product", f"line_{i}"))
        exp = line.get("expected", line.get("expected_qty"))
        act = line.get("actual", line.get("actual_qty"))
        try:
            ev = float(exp) if exp is not None else 0.0
            av = float(act) if act is not None else 0.0
        except (TypeError, ValueError):
            ev, av = 0.0, 0.0
        sentence = (
            f"Inventory line for {product}: expected {ev:.2f}, actual {av:.2f}, delta {av - ev:+.2f}."
        )
        top_label: str
        score: float
        is_anom: bool
        reason_code: str
        src: str

        if token:
            try:
                top_label, score, _ = await hf_zero_shot(
                    model_used, sentence, ANOMALY_CANDIDATE_LABELS
                )
                normal_label = ANOMALY_CANDIDATE_LABELS[0]
                is_anom = top_label.strip() != normal_label
                reason_code = _map_label_to_reason(top_label) if is_anom else "normal_variance"
                src = "hf_zero_shot"
            except (HFInferenceError, Exception) as err:  # noqa: BLE001
                log_inference(
                    "anomaly_line", model_used, timing_ms(t0), success=False, error=str(err)
                )
                top_label, reason_code, score, is_anom = _offline_anomaly_line(ev, av)
                src = "offline_rule"
        else:
            top_label, reason_code, score, is_anom = _offline_anomaly_line(ev, av)
            src = "offline_rule"

        results.append(
            {
                "id": _as_int(line.get("id", i)),
                "product": product,
                "expected": ev,
                "actual": av,
                "anomaly": is_anom,
                "label": top_label,
                "reason_code": reason_code,
                "score": round(float(score), 4),
                "inference": src,
            }
        )
        if is_anom:
            all_scores.append(float(score))

    if not results:
        raise ValueError("wastage_anomaly_detection: no valid line items after parsing")
    avg_conf = sum(all_scores) / len(all_scores) if all_scores else 0.82
    out = {
        "feature": "wastage_anomaly_detection",
        "product": None,
        "result": {
            "items": results,
            "anomaly_count": sum(1 for r in results if r.get("anomaly")),
            "source": "hf_with_offline_fallback" if token else "offline_rule",
        },
        "confidence": round(min(0.99, avg_conf or 0.8), 3),
        "model_used": model_used if token else "offline_rule",
        "latency_ms": timing_ms(t0),
    }
    log_inference("anomaly_detection", out["model_used"], out["latency_ms"], extra={"items": len(results)})  # type: ignore[arg-type]
    return out


async def run_reorder_suggestion(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    product = str(payload.get("product", "Product"))
    closing = _as_float(payload.get("closing_stock"))
    lead = _as_float(payload.get("lead_time_days", 1))
    demand = _as_float(payload.get("historical_demand_7d_avg"))
    model_used = HF_MODEL_TEXT2TEXT

    if hf_token_set():
        try:
            p1 = (
                "Return a single JSON object only. Keys: reorder_qty (non-negative integer), "
                'urgency ("low","medium", or "high"), note (string), target_cover_days (number). '
                f"Data: product={product[:80]!r}, closing_stock={closing}, lead_time_days={lead}, "
                f"historical_demand_7d_avg_per_day={demand}."
            )
            g1 = await hf_text2text(model_used, p1, max_length=256)
            draft = g1[: min(600, PROMPT_MAX_CHARS)]
            p2 = f"Refine the JSON. Output JSON only, same four keys. Draft: {draft!r}"
            g2 = await hf_text2text(model_used, p2, max_length=200)
            parsed = _parse_json_loose(g2) or _parse_json_loose(g1)
            if isinstance(parsed, dict) and "reorder_qty" in parsed:
                q = int(float(parsed.get("reorder_qty", 0)))
                u = str(parsed.get("urgency", "medium")).lower()
                if u not in ("low", "medium", "high"):
                    u = "medium"
                note = str(parsed.get("note", ""))[:400]
                tcd = _as_float(parsed.get("target_cover_days", 3.0 * max(lead, 0.01)))
                out = {
                    "feature": "smart_reorder",
                    "product": product,
                    "result": {
                        "reorder_qty": max(0, q),
                        "urgency": u,
                        "target_cover_days": tcd,
                        "rationale": note,
                        "source": "hf_chained_text2text",
                    },
                    "confidence": 0.9,
                    "model_used": model_used,
                    "latency_ms": timing_ms(t0),
                }
                log_inference("reorder_suggestion", model_used, out["latency_ms"], extra={"source": "hf"})
                return out
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(
                "reorder_suggestion", model_used, timing_ms(t0), success=False, error=str(e)
            )

    r0 = _offline_reorder(closing, lead, demand)
    out = {
        "feature": "smart_reorder",
        "product": product,
        "result": {**r0, "source": "offline_heuristic"},
        "confidence": float(r0.get("confidence", 0.8)),
        "model_used": "offline_heuristic",
        "latency_ms": timing_ms(t0),
    }
    log_inference("reorder_suggestion", "offline_heuristic", out["latency_ms"], extra={"product": product[:80]})
    return out


INVENTORY_FEATURE_RUNNERS: dict[str, Any] = {
    "low_stock_alert": run_low_stock_alert,
    "eod_stock_summary": run_daily_summary,
    "wastage_anomaly_detection": run_anomaly_detection,
    "smart_reorder_suggestion": run_reorder_suggestion,
    "daily_summary": run_daily_summary,
    "anomaly_detection": run_anomaly_detection,
    "reorder_suggestion": run_reorder_suggestion,
}
