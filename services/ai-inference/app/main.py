"""
AI inference service — swap pipelines in `app.pipelines` for fine-tuned weights.
Run: `uvicorn app.main:app --host 0.0.0.0 --port 8088`
"""
from __future__ import annotations

import os

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from fastapi.responses import JSONResponse

from app.hf_client import HFInferenceError
from app.pipelines import run_receipt_pipeline
from app.pipelines.guest_menu import GUEST_MENU_FEATURE_RUNNERS
from app.pipelines.inventory_intelligence import INVENTORY_FEATURE_RUNNERS
from app.pipelines.supplier_agent import run_supplier_agent_turn
from app.pipelines.risk_agent import run_risk_agent_turn

ALLOW_ORIGIN = os.environ.get("AI_CORS_ORIGIN", "*")

app = FastAPI(title="cpos AI inference", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[ALLOW_ORIGIN] if ALLOW_ORIGIN != "*" else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    from app.inference_config import hf_token_set

    return {
        "ok": True,
        "service": "cpos-ai-inference",
        "hf_token_configured": hf_token_set(),
    }


@app.post("/v1/pipeline/receipt")
async def pipeline_receipt(
    file: UploadFile = File(..., description="Receipt or invoice image/PDF (first page = image)"),
    transaction_notes: str = Form(default="", description="Free-text for DistilBERT + tabular context"),
):
    data = await file.read()
    content_type = file.content_type
    try:
        out = await run_receipt_pipeline(data, transaction_notes, content_type)
        return {"success": True, "data": out}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})


class MenuIn(BaseModel):
    store_name: str
    highlights: str = ""
    tone: str = "friendly"


class InventoryInferIn(BaseModel):
    feature: str
    payload: dict = Field(default_factory=dict)


class GuestMenuInferIn(BaseModel):
    feature: str
    payload: dict = Field(default_factory=dict)


class SupplierAgentTurnIn(BaseModel):
    """
    Mirrors dashboard supplier-pulse alerts (camelCase JSON from Next.js).
    """

    alerts: list[dict] = Field(default_factory=list)
    selectedProductId: int | None = None
    userMessage: str = ""


class RiskAgentTurnIn(BaseModel):
    """Void rows + lossSignals payload from CPOS dashboard (`voidRows` + `/api/pos/analytics/loss-signals`)."""

    voidRows: list[dict] = Field(default_factory=list)
    lossSignals: dict = Field(default_factory=dict)
    userMessage: str = ""


@app.post("/v1/inventory/infer")
async def inventory_infer(body: InventoryInferIn):
    """
    AI inventory: uses Hugging Face when `HF_API_TOKEN` is set; otherwise **offline heuristics**
    (real math / rules on your payload — not fake demo data).
    """
    key = (body.feature or "").strip()
    if key not in INVENTORY_FEATURE_RUNNERS:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "Unknown feature",
                "allowed": sorted(INVENTORY_FEATURE_RUNNERS.keys()),
            },
        )
    runner = INVENTORY_FEATURE_RUNNERS[key]
    try:
        data = await runner(body.payload)
        return {"success": True, "data": data}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except HFInferenceError as e:
        return JSONResponse(
            status_code=502,
            content={
                "success": False,
                "error": str(e),
                "hf_detail": (e.body or "")[:2000],
            },
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            status_code=500, content={"success": False, "error": str(e)},
        )


@app.post("/v1/guest-menu/infer")
async def guest_menu_infer(body: GuestMenuInferIn):
    """
    Kiosk / guest self-order: recommendations, low-stock, summary, upsell, post_order.
    Same HF + offline fallbacks as inventory routes.
    """
    key = (body.feature or "").strip()
    if key not in GUEST_MENU_FEATURE_RUNNERS:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "Unknown feature",
                "allowed": sorted(GUEST_MENU_FEATURE_RUNNERS.keys()),
            },
        )
    runner = GUEST_MENU_FEATURE_RUNNERS[key]
    try:
        data = await runner(body.payload)
        return {"success": True, "data": data}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except HFInferenceError as e:
        return JSONResponse(
            status_code=502,
            content={
                "success": False,
                "error": str(e),
                "hf_detail": (e.body or "")[:2000],
            },
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            status_code=500, content={"success": False, "error": str(e)},
        )


@app.post("/v1/risk-agent/turn")
async def risk_agent_turn(body: RiskAgentTurnIn):
    """
    Risk & audit briefing for managers from void list + loss heuristic API — **read-only** narration; no Odoo write.
    """
    try:
        data = await run_risk_agent_turn(
            {
                "voidRows": body.voidRows,
                "lossSignals": body.lossSignals,
                "userMessage": body.userMessage,
            }
        )
        return {"success": True, "data": data}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@app.post("/v1/supplier-agent/turn")
async def supplier_agent_turn(body: SupplierAgentTurnIn):
    """
    Supplier-side agent: summarizes one alert row with **confirmation-first** wording and a structured `recommended`
    block for POS to POST `/api/pos/supplier/reorder` — this route does **not** call Odoo or WhatsApp itself.
    """
    try:
        data = await run_supplier_agent_turn(
            {
                "alerts": body.alerts,
                "selectedProductId": body.selectedProductId,
                "userMessage": body.userMessage,
            }
        )
        return {"success": True, "data": data}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@app.post("/v1/whatsapp/menu")
async def whatsapp_menu(body: MenuIn):
    """WhatsApp promo: FLAN when HF is available; else structured template from store + highlights."""
    from app.hf_client import hf_text2text
    from app.inference_config import HF_MODEL_TEXT2TEXT, hf_token_set

    inst = (
        f"Write a 6 line WhatsApp style promo for a venue named {body.store_name!r}. "
        f"Highlight: {body.highlights or 'today’s specials'}. Tone: {body.tone}. "
        f"No hashtags. Use line breaks between lines."
    )
    if hf_token_set():
        try:
            text = await hf_text2text(HF_MODEL_TEXT2TEXT, inst, max_length=200)
            return {
                "success": True,
                "data": {
                    "text": (text or "").strip(),
                    "source": "hf_text2text",
                    "model": HF_MODEL_TEXT2TEXT,
                },
            }
        except HFInferenceError:
            pass
    lines = [
        f"*{body.store_name}*",
        "",
        body.highlights or "Ask the team for today’s picks.",
        "",
        f"_Tone: {body.tone}_",
        "Reply on WhatsApp to order.",
    ]
    return {
        "success": True,
        "data": {
            "text": "\n".join(lines),
            "source": "offline_template",
            "model": None,
        },
    }
