# cpos — AI inference microservice (Hugging Face + offline fallbacks)

- **Hugging Face Inference API** runs when `HF_API_TOKEN` is set (or `HUGGING_FACE_HUB_TOKEN`).
- **Offline fallbacks** run when the token is missing **or** an HF call fails: deterministic **heuristics** on your real inputs (stock/averages, deltas, lead times, EOD row text). This is *not* “stub” fake demo data.
- **Stubs (removed):** we do not invent phony vendor names, fixed `₹1,200` receipt totals, or hash-based mock merchants.

## Run

```bash
cd services/ai-inference
pip install -r requirements.txt
# optional: set HF_API_TOKEN for cloud models
uvicorn app.main:app --reload --port 8088
```

- `GET /health` — includes `hf_token_configured: true|false`
- `POST /v1/pipeline/receipt` — HF vision + NLI + sentiment when configured; else **offline** (image fingerprint, notes-based regex for amounts, keyword risk on notes)
- `POST /v1/inventory/infer` — HF when possible; else **offline_heuristic** / **offline_template** / **offline_rule** (see `result.source` in JSON)
- `POST /v1/supplier-agent/turn` — **Supplier reorder assistant** JSON in → `assistant_message`, `recommended` (qty/supplier/product/price for draft PO), `risk_flags`, `requires_user_confirmation: true`. Uses **offline_rule** only, or **HF text polish** when `HF_API_TOKEN` is set (`source` in response). Does **not** create POs or send WhatsApp — CPOS still confirms and calls Next.js `/api/pos/supplier/reorder`.
- `POST /v1/risk-agent/turn` — **Risk & audit briefing** from `voidRows` + `lossSignals` (same JSON as CPOS dashboard). Returns `assistant_message`, `risk_flags`, `highlights`, `requires_user_review: true`. Offline core or **HF polish**; no Odoo write. **Next.js** `POST /api/ai/risk-agent` proxies here when `AI_INFERENCE_BASE_URL` is set, else uses `offline_rule_next` in-process.
- `POST /v1/whatsapp/menu` — `hf_text2text` when possible; else **offline_template** from store name + highlights

### Supplier agent (example body)

Matches **GET `/api/pos/supplier-pulse`** alert rows (`productId`, `supplierName`, `reorderQty`, `supplierPhone`, …). Optional `selectedProductId` picks one row; otherwise the first alert is used.

```bash
curl -s -X POST http://localhost:8088/v1/supplier-agent/turn \
  -H "Content-Type: application/json" \
  -d "{\"alerts\":[{\"productId\":1,\"productName\":\"Basmati 5kg\",\"supplierName\":\"Sharma Traders\",\"supplierId\":42,\"supplierinfoPrice\":85.0,\"avgPriceLastPolLines\":81.0,\"priceDriftPctVsAvgPolLines\":4.9,\"reorderQty\":50,\"supplierPhone\":\"+91 98765 43210\",\"onHand\":35,\"reorderPoint\":40}]}"
```

## Env

| Variable | Role |
|----------|------|
| `HF_API_TOKEN` | Optional; enables HF routes. Without it, inventory + receipt + menu use **offline** paths. |
| `HF_API_BASE`, `HF_INVENTORY_*`, `HF_RECEIPT_*`, `INVENTORY_PROMPT_MAX_CHARS`, `HF_INFERENCE_TIMEOUT_S` | See `app/inference_config.py` |

**Next.js** should set `AI_INFERENCE_BASE_URL` to this service. The web app cache still applies; responses always include `result.source` so the UI can show “cloud” vs “offline”.
