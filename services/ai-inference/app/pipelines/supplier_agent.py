"""
Supplier reorder assistant — turns **real** pulse alert rows into guidance text + a structured draft.

- **Offline** path is always available (deterministic copy + risk flags from payload).
- **HF text2text** polishes `assistant_message` when `HF_API_TOKEN` is set; on failure, offline text is kept.
"""
from __future__ import annotations

import math
from typing import Any

from app.hf_client import HFInferenceError, hf_text2text
from app.inference_config import HF_MODEL_TEXT2TEXT, hf_token_set


def _f(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
        if math.isnan(v):
            return None
        return v
    except (TypeError, ValueError):
        return None


def _pick_alert(alerts: list[dict[str, Any]], selected_id: int | None) -> dict[str, Any] | None:
    if not alerts:
        return None
    if selected_id is not None:
        for a in alerts:
            if int(a.get("productId", 0) or 0) == int(selected_id):
                return a
    return alerts[0]


def _unit_price(alert: dict[str, Any]) -> float:
    info = _f(alert.get("supplierinfoPrice"))
    avg_pol = _f(alert.get("avgPriceLastPolLines"))
    if info is not None and info >= 0:
        return info
    if avg_pol is not None and avg_pol >= 0:
        return avg_pol
    return 0.0


def _qty(alert: dict[str, Any]) -> float:
    rq = _f(alert.get("reorderQty"))
    if rq is not None and rq > 0:
        return rq
    return 1.0


def _risk_flags(alert: dict[str, Any]) -> list[str]:
    out: list[str] = []
    drift = _f(alert.get("priceDriftPctVsAvgPolLines"))
    if drift is not None and abs(drift) >= 8.0:
        out.append("price_drift_vs_recent_po")
    if alert.get("supplierId") is None or int(alert.get("supplierId") or 0) <= 0:
        out.append("no_vendor_on_supplierinfo")
    phone = alert.get("supplierPhone")
    if phone is None or (isinstance(phone, str) and not phone.strip()):
        out.append("no_supplier_phone_in_odoo")
    return out


async def build_offline_result(alert: dict[str, Any], user_message: str) -> dict[str, Any]:
    """Structured draft + plain assistant copy (facts only — no hallucinated vendors)."""
    sid = alert.get("supplierId")
    pid = alert.get("productId")
    sname = str(alert.get("supplierName") or "Unknown supplier")
    pname = str(alert.get("productName") or "Unknown product")
    unit = _unit_price(alert)
    qty = _qty(alert)
    flags = _risk_flags(alert)
    drift = _f(alert.get("priceDriftPctVsAvgPolLines"))

    lines = [
        f"You selected **{pname}** from vendor **{sname}**.",
        f"Suggested qty: **{qty:g}** units (from reorder rules in Odoo). ",
        f"Suggested unit rate for this draft line: **{unit:g}** (vendor catalog price or avg of recent POLs).",
        "Nothing is booked until POS confirms and creates the draft PO.",
    ]
    if drift is not None:
        lines.append(f"Δ% vs avg recent PO lines: **{drift:.1f}%** (review if unusually high.)")
    if user_message.strip():
        lines.append(f"Your note was saved for context only (not validated): _{user_message.strip()[:500]}_")

    msg = "\n".join(lines)
    supplier_phone = alert.get("supplierPhone")
    sp = supplier_phone.strip() if isinstance(supplier_phone, str) else ""

    recommended: dict[str, Any] = {
        "supplierId": int(sid) if sid is not None and int(sid) > 0 else None,
        "productId": int(pid) if pid is not None else None,
        "qty": qty,
        "price": unit,
        "supplierName": sname,
        "productName": pname,
        "supplierPhone": sp or None,
    }

    return {
        "assistant_message": msg,
        "recommended": recommended,
        "requires_user_confirmation": True,
        "risk_flags": flags,
        "computations_note": (
            "Python agent uses only submitted alert fields; qty defaults to reorderQty "
            "or 1 when zero; unit price prefers supplierinfoPrice then avg POL mean."
        ),
        "source": "offline_rule",
        "model": None,
    }


async def _maybe_hf_polish(offline_assistant_msg: str, alert: dict[str, Any]) -> str:
    """Optional FLAN polish — truncated to keep latency reasonable."""
    if not hf_token_set():
        return offline_assistant_msg
    pname = str(alert.get("productName") or "product")[:180]
    sname = str(alert.get("supplierName") or "supplier")[:120]
    inst = (
        "Rewrite this store reorder assistant text in clear, polite English with short paragraphs. "
        "Do NOT invent vendor names, prices, or quantities; keep all numbers exactly as stated.\n\n"
        f"{offline_assistant_msg}\n\n"
        f"(Context labels only: vendor={sname}, product={pname})"
    )
    try:
        polished = await hf_text2text(HF_MODEL_TEXT2TEXT, inst, max_length=320)
        t = (polished or "").strip()
        return t if len(t) >= 40 else offline_assistant_msg
    except HFInferenceError:
        return offline_assistant_msg


async def run_supplier_agent_turn(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Input keys:
      alerts: list of dict (same shape as GET /api/pos/supplier-pulse alerts)
      selectedProductId: optional int
      userMessage: optional cashier note

    Raises ValueError when nothing to work with.
    """
    alerts = payload.get("alerts")
    if not isinstance(alerts, list):
        alerts = []
    normalized: list[dict[str, Any]] = []
    for a in alerts[:200]:
        if isinstance(a, dict):
            normalized.append(a)
    selected_raw = payload.get("selectedProductId") or payload.get("selected_product_id")
    selected_id = int(selected_raw) if selected_raw is not None and str(selected_raw).strip() != "" else None

    user_message = ""
    um = payload.get("userMessage") or payload.get("user_message") or ""
    if isinstance(um, str):
        user_message = um

    alert = _pick_alert(normalized, selected_id)
    if alert is None:
        raise ValueError("No alerts in payload")

    base = await build_offline_result(alert, user_message)

    polished = await _maybe_hf_polish(base["assistant_message"], alert)
    hf_used = polished != base["assistant_message"]

    base["assistant_message"] = polished
    if hf_used:
        base["source"] = "hf_text2text_polish"
        base["model"] = HF_MODEL_TEXT2TEXT

    base["risk_flags"] = _risk_flags(alert)

    return base
