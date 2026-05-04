"""
Guest self-order kiosk: recommendations, low-stock line, order summary, upsell, post-order.
Reuses hf_client patterns; logs via inference_log; offline fallbacks when HF is unavailable.
"""
from __future__ import annotations

import json
import re
from typing import Any

from ..hf_client import (
    HFInferenceError,
    hf_summarization,
    hf_text2text,
    hf_zero_shot_all_scores,
)
from ..inference_config import (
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


def _envelope(
    feature: str,
    result: dict[str, Any],
    confidence: float,
    model_used: str,
    latency_ms: float,
) -> dict[str, Any]:
    return {
        "feature": feature,
        "result": result,
        "confidence": round(min(1.0, max(0.0, confidence)), 3),
        "model_used": model_used,
        "latency_ms": round(latency_ms, 2),
    }


# --- 1) Recommendations (zero-shot on product names) ---


def _offline_recommendation(
    added_name: str, candidates: list[dict[str, Any]], exclude_ids: set[int]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in candidates:
        if len(out) >= 3:
            break
        pid = int(c.get("id", 0) or 0)
        if pid in exclude_ids:
            continue
        nm = str(c.get("name", ""))[:80]
        if not nm or nm == added_name:
            continue
        out.append({"product_id": pid, "name": nm, "score": 0.5})
    return out[:3]


async def run_recommendation(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    feature = "recommendation"
    ap = payload.get("added_product")
    if isinstance(ap, dict):
        added = str((ap or {}).get("name", ""))[:200].strip()
    else:
        added = str(ap or "")[:200].strip()
    candidates = list(payload.get("candidates", []) or [])
    if not added or not candidates:
        out = _envelope(
            feature,
            {"suggestions": [], "source": "no_input"},
            0.0,
            "none",
            timing_ms(t0),
        )
        log_inference(feature, "none", out["latency_ms"], extra={"source": "empty"})
        return out

    by_name: dict[str, int] = {}
    for c in candidates[:60]:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name", ""))[:120].strip()
        pid = int(c.get("id", 0) or 0)
        if name and pid > 0 and name not in by_name:
            by_name[name] = pid
    exc = payload.get("exclude_product_ids", [])
    exclude_ids: set[int] = set()
    if isinstance(exc, list):
        for x in exc:
            try:
                exclude_ids.add(int(x))
            except (TypeError, ValueError):
                pass

    names = [n for n in by_name if by_name[n] not in exclude_ids and n != added]
    if len(names) < 1:
        sug = _offline_recommendation(added, candidates, exclude_ids)
        o = _envelope(
            feature,
            {"suggestions": sug, "source": "offline_no_candidates"},
            0.55,
            "offline_heuristic",
            timing_ms(t0),
        )
        log_inference(feature, "offline_heuristic", o["latency_ms"], extra={"n": 0})
        return o

    # Cap labels for HF (map truncated label back to product id)
    cap = names[:30]
    label_to_id: dict[str, int] = {}
    for n in cap:
        pid = by_name[n]
        label_to_id[n] = pid
        label_to_id[n[:80]] = pid
    short_labels = [n[:80] for n in cap]
    premise = (
        f"The guest at a restaurant kiosk just added this item: {added[:200]!r}. "
        f"Which menu item is the best complementary add-on? Pick from the labels."
    )
    model_used = HF_MODEL_ZERO_SHOT
    if hf_token_set() and short_labels:
        try:
            scores = await hf_zero_shot_all_scores(model_used, premise, short_labels)
            top: list[dict[str, Any]] = []
            for lab, sc in scores[:8]:
                pid = label_to_id.get(lab) or label_to_id.get(lab[:80])
                if not pid:
                    for k, v in label_to_id.items():
                        if k.startswith(lab[:20]) or lab.startswith(k[:20]):
                            pid = v
                            break
                if pid and pid not in exclude_ids and lab != added:
                    top.append(
                        {
                            "product_id": int(pid),
                            "name": lab,
                            "score": round(float(sc), 4),
                        }
                    )
                if len(top) >= 3:
                    break
            if not top:
                top = _offline_recommendation(added, candidates, exclude_ids)
            o = _envelope(
                feature,
                {
                    "suggestions": (top if isinstance(top, list) else [])[:3]
                    or _offline_recommendation(added, candidates, exclude_ids),
                    "source": "hf_zero_shot",
                },
                0.82 if top else 0.5,
                model_used,
                timing_ms(t0),
            )
            log_inference(feature, model_used, o["latency_ms"], extra={"n_sug": len(top)})
            return o
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(feature, model_used, timing_ms(t0), success=False, error=str(e)[:200])

    sug = _offline_recommendation(added, candidates, exclude_ids)
    o = _envelope(
        feature,
        {"suggestions": sug, "source": "offline_heuristic"},
        0.55,
        "offline_heuristic",
        timing_ms(t0),
    )
    log_inference(feature, "offline_heuristic", o["latency_ms"], extra={"n": len(sug)})
    return o


# --- 2) Low stock (text-gen JSON; offline: qty heuristics) ---


def _offline_low_stock_kiosk(
    name: str, stock: float, avg_daily: float
) -> dict[str, Any]:
    warn = stock <= 0 or (avg_daily > 0 and stock < max(1.0, 2.0 * avg_daily))
    msg = ""
    if stock <= 0:
        msg = "Out of stock — ask staff"
    elif stock <= 3:
        msg = f"Only {int(stock)} left" if stock == int(stock) else f"Only {stock:.0f} left"
    elif warn and avg_daily > 0:
        msg = f"Running low (~{int(stock)} on hand)"
    return {"warn": bool(warn and msg), "message": msg, "source": "offline"}


async def run_low_stock_kiosk(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    feature = "low_stock"
    name = str(payload.get("product_name", "Item"))[:120]
    stock = _as_float(payload.get("qty_available"), 0.0)
    avg_daily = _as_float(payload.get("avg_daily_sales", 0.0))
    model_used = HF_MODEL_TEXT2TEXT
    p = (
        "Return a single JSON object with keys: warn (boolean), message (string, max 60 chars). "
        f"Kiosk: product={name!r}, stock_units={stock}, avg_daily_sales={avg_daily}. "
        "Warn if stock is very low for typical demand. English only, short message."
    )
    if hf_token_set():
        try:
            g = await hf_text2text(
                model_used, p[:PROMPT_MAX_CHARS], max_length=200
            )
            parsed = _parse_json_loose(g)
            if isinstance(parsed, dict) and "warn" in parsed:
                o = _envelope(
                    feature,
                    {
                        "warn": bool(parsed.get("warn")),
                        "message": str(parsed.get("message", ""))[:80],
                        "source": "hf_text2text",
                    },
                    0.75,
                    model_used,
                    timing_ms(t0),
                )
                log_inference(feature, model_used, o["latency_ms"])
                return o
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(feature, model_used, timing_ms(t0), success=False, error=str(e)[:200])

    off = _offline_low_stock_kiosk(name, stock, avg_daily)
    o = _envelope(
        feature,
        {**off, "source": "offline_heuristic"},
        0.7,
        "offline_heuristic",
        timing_ms(t0),
    )
    log_inference(feature, "offline_heuristic", o["latency_ms"])
    return o


# --- 3) Order summary (summarization) ---


def _offline_summary(
    items: list[dict[str, Any]], total_inr: float, table_label: str, time_of_day: str
) -> str:
    n = len(items)
    return (
        f"Thanks! Your {table_label} order of ₹{total_inr:.0f} has {n} line(s) — the team will get started. "
        f"Time: {time_of_day or 'now'}."
    )


async def run_order_summary(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    feature = "summary"
    items = list(payload.get("items", []) or [])
    total_cents = int(_as_float(payload.get("total_cents", 0.0)))
    total_inr = total_cents / 100.0
    table_label = str(payload.get("table_number", "your table"))[:80]
    time_of_day = str(payload.get("time_of_day", "evening"))[:40]
    model_used = HF_MODEL_SUMMARIZE
    line_bits = [str(x.get("name", "item"))[:60] for x in items if isinstance(x, dict)][:12]
    blob = f"Table {table_label}. Order total {total_inr:.0f} INR. Items: {', '.join(line_bits)}. Short friendly 1-2 sentence summary for a kiosk confirmation screen. No markdown."
    if hf_token_set():
        try:
            text = await hf_summarization(model_used, blob[:PROMPT_MAX_CHARS])
            msg = (text or "").strip()[:400] or _offline_summary(items, total_inr, table_label, time_of_day)
            o = _envelope(
                feature,
                {"text": msg, "source": "hf_summarization"},
                0.8,
                model_used,
                timing_ms(t0),
            )
            log_inference(feature, model_used, o["latency_ms"])
            return o
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(feature, model_used, timing_ms(t0), success=False, error=str(e)[:200])

    msg = _offline_summary(items, total_inr, table_label, time_of_day)
    o = _envelope(
        feature,
        {"text": msg, "source": "offline_template"},
        0.6,
        "offline_template",
        timing_ms(t0),
    )
    log_inference(feature, "offline_template", o["latency_ms"])
    return o


# --- 4) Upsell (text-gen one line) ---


async def run_upsell(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    feature = "upsell"
    cart = str(payload.get("cart_summary", ""))[:500]
    total_cents = int(_as_float(payload.get("total_cents", 0.0)))
    total = total_cents / 100.0
    prods = str(payload.get("product_names", ""))[:400]
    model_used = HF_MODEL_TEXT2TEXT
    p = (
        "One short upsell line (max 20 words) for a self-order tablet. No markdown. English. "
        f"Cart total (INR) ~{total:.0f}. Cart: {cart}. Suggest one add-on from: {prods}."
    )
    if hf_token_set():
        try:
            g = await hf_text2text(model_used, p[:PROMPT_MAX_CHARS], max_length=120)
            line = (g or "").strip().split("\n")[0][:200]
            o = _envelope(
                feature,
                {"line": line, "source": "hf_text2text"},
                0.72,
                model_used,
                timing_ms(t0),
            )
            log_inference(feature, model_used, o["latency_ms"])
            return o
        except (HFInferenceError, Exception) as e:  # noqa: BLE001
            log_inference(feature, model_used, timing_ms(t0), success=False, error=str(e)[:200])

    o = _envelope(
        feature,
        {
            "line": "Add a drink or side to go with your order when you're ready.",
            "source": "offline_template",
        },
        0.5,
        "offline_template",
        timing_ms(t0),
    )
    log_inference(feature, "offline_template", o["latency_ms"])
    return o


# --- 5) Post-order analysis (log + light text) ---


async def run_post_order_analysis(payload: dict[str, Any]) -> dict[str, Any]:
    t0 = timing_start()
    feature = "post_order"
    order_id = payload.get("order_id")
    p = f"Kiosk post-order: order_id={order_id!s}, lines={str(payload.get('line_count', 0))}."
    model_used = HF_MODEL_TEXT2TEXT
    o = _envelope(
        feature,
        {"logged": True, "note": p[:200], "source": "noop"},
        1.0,
        "logger",
        timing_ms(t0),
    )
    log_inference("post_order", model_used, o["latency_ms"], extra={"order_id": order_id})
    return o


GUEST_MENU_FEATURE_RUNNERS: dict[str, Any] = {
    "recommendation": run_recommendation,
    "low_stock": run_low_stock_kiosk,
    "summary": run_order_summary,
    "upsell": run_upsell,
    "post_order": run_post_order_analysis,
}
