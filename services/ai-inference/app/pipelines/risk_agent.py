"""
Risk & audit assistant — summarizes **logged** loss/void aggregates for managers.

- Uses only numbers and labels present in the payload (Odoo anomaly log + CPOS heuristic scores).
- **Does not accuse named individuals**; references employee/session ids only when structured that way upstream.
"""
from __future__ import annotations

from typing import Any

from app.hf_client import HFInferenceError, hf_text2text
from app.inference_config import HF_MODEL_TEXT2TEXT, hf_token_set


def _int(x: Any, default: int = 0) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return default


def _f(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
        return v
    except (TypeError, ValueError):
        return None


def _offline_core(void_rows: list[dict[str, Any]], loss: dict[str, Any]) -> dict[str, Any]:
    n_void_sessions = len(void_rows)
    void_total = sum(_int(r.get("voidCount")) for r in void_rows if isinstance(r, dict))

    recent_ev = _int(loss.get("recentAnomalyLogEvents7d") if loss else None)
    disc_pct = loss.get("discountThresholdPercent") if loss else None
    thr = _f(disc_pct) if disc_pct is not None else None

    note = ""
    if loss and isinstance(loss.get("note"), str):
        note = (loss.get("note") or "").strip()[:500]

    cashiers = []
    if loss:
        cw = loss.get("cashiers")
        if isinstance(cw, list):
            cashiers = [c for c in cw if isinstance(c, dict)]

    risk_flags: list[str] = []
    if n_void_sessions > 0:
        risk_flags.append("void_sessions_logged_here")
    if recent_ev > 0:
        risk_flags.append("anomaly_events_7d")
    if thr is not None and thr > 25:
        risk_flags.append("discount_threshold_high")

    worst: dict[str, Any] | None = None
    if cashiers:
        try:
            sorted_cashiers = sorted(
                cashiers,
                key=lambda c: (_f(c.get("lossRiskScore")) or 0.0),
                reverse=True,
            )
            wc = sorted_cashiers[0]
            cid = wc.get("cashierId")
            score = wc.get("lossRiskScore")
            worst = {
                "cashier_id": cid,
                "combined_score": score,
                "vs_team_multiplier": wc.get("vsTeamAverageEventRatio"),
                "void_anomaly_events": wc.get("voidAnomalyEvents"),
            }
            if isinstance(score, (int, float)) and float(score) >= 65:
                risk_flags.append("elevated_combined_loss_score")
        except Exception:  # noqa: BLE001
            worst = None

    peak = loss.get("peakHour") if loss else None
    peak_hint = ""
    if isinstance(peak, dict):
        hrs = peak.get("topHours")
        if isinstance(hrs, list) and hrs:
            peak_hint = f"Store busy hours (UTC hour from date_order) include: {', '.join(str(h) for h in hrs[:6])}."
        exp = peak.get("explain")
        if isinstance(exp, str) and exp.strip():
            peak_hint = (peak_hint + " " + exp.strip()[:400]).strip()
        if peak.get("detail"):
            risk_flags.append("peak_hour_breakdown_available")

    high_disc = loss.get("highDiscLeaders") if loss else None
    n_high_disc = len(high_disc) if isinstance(high_disc, list) else 0
    if n_high_disc > 0:
        risk_flags.append("high_line_discount_leaders_present")

    cash_leaders = loss.get("cashClosingLeaders") if loss else None
    n_cash = len(cash_leaders) if isinstance(cash_leaders, list) else 0
    if n_cash > 0:
        risk_flags.append("cash_close_variance_leaders_present")

    lines: list[str] = [
        "**Informational summary** — use with your store’s procedures; scores are heuristics, not proof of wrongdoing.",
        "",
        f"- **Line void audit (this server):** {n_void_sessions} session(s) listed; total void events in view: {void_total}.",
        f"- **Anomaly log (7d):** {recent_ev} event(s) across the window.",
    ]
    if thr is not None:
        lines.append(f"- **Line discount review threshold:** {thr:g}% (env `CPOS_LOSS_DISCOUNT_PCT`).")
    if note:
        lines.append(f"- **API note:** {note}")
    if worst:
        lines.append(
            f"- **Highest combined score row (this table):** employee id {worst.get('cashier_id')}, "
            f"combined {worst.get('combined_score')}, vs team ratio {worst.get('vs_team_multiplier')}×, "
            f"void anomaly events {worst.get('void_anomaly_events')}."
        )
    if peak_hint:
        lines.append(f"- **Peak hours:** {peak_hint}")
    if n_high_disc:
        lines.append(f"- **High line-discount leaders (30d):** {n_high_disc} row(s) in the supporting table.")
    if n_cash:
        lines.append(f"- **Cash close variance leaders (30d):** {n_cash} user row(s).")

    lines.extend(
        [
            "",
            "**Suggested next steps (manager):** review CCTV / till procedure for sessions with repeated voids; "
            "reconcile cash sessions with large |expected − counted|; spot-check high line discounts without `MGR-OK`.",
        ]
    )

    msg = "\n".join(lines)

    return {
        "assistant_message": msg,
        "risk_flags": sorted(set(risk_flags)),
        "highlights": {
            "void_sessions_listed": n_void_sessions,
            "void_event_sum": void_total,
            "anomaly_events_7d": recent_ev,
            "cashier_rows": len(cashiers),
            "worst_combined": worst,
        },
        "requires_user_review": True,
        "computations_note": (
            "Python risk agent only reads voidRows + lossSignals JSON; no DB access. "
            "HF may rewrite wording but must not add new facts."
        ),
        "source": "offline_rule",
        "model": None,
    }


async def _maybe_hf_polish(offline_msg: str) -> str:
    if not hf_token_set():
        return offline_msg
    inst = (
        "Rewrite the following risk & audit briefing for a retail store manager. "
        "Keep every number and id exactly the same. Do not add accusations or new names. "
        "Use short sections with bullet points where helpful.\n\n"
        f"{offline_msg}"
    )
    try:
        polished = await hf_text2text(HF_MODEL_TEXT2TEXT, inst, max_length=400)
        t = (polished or "").strip()
        return t if len(t) >= 80 else offline_msg
    except HFInferenceError:
        return offline_msg


async def run_risk_agent_turn(payload: dict[str, Any]) -> dict[str, Any]:
    void_rows = payload.get("voidRows") or payload.get("void_rows") or []
    if not isinstance(void_rows, list):
        void_rows = []
    void_norm = [r for r in void_rows[:100] if isinstance(r, dict)]

    loss = payload.get("lossSignals") or payload.get("loss_signals") or {}
    if not isinstance(loss, dict):
        loss = {}

    if not void_norm and len(loss) == 0:
        raise ValueError("Provide voidRows and/or a non-empty lossSignals object")

    um = payload.get("userMessage") or payload.get("user_message") or ""
    user_tail = ""
    if isinstance(um, str) and um.strip():
        user_tail = f"\n\n**Manager note (free text):** _{um.strip()[:800]}_\n"

    base = _offline_core(void_norm, loss)
    offline_msg = base["assistant_message"]

    polished = await _maybe_hf_polish(offline_msg)
    hf_used = polished != offline_msg
    base["assistant_message"] = polished + user_tail

    if hf_used:
        base["source"] = "hf_text2text_polish"
        base["model"] = HF_MODEL_TEXT2TEXT

    return base
