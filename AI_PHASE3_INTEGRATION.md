# Phase 3 — AI integration (Hugging Face + Next.js + Odoo)

This document matches the **Phase 3** track: **non-AI cpos is complete**; here we wire **LayoutLM** (OCR/structure), **TabTransformer** (structured expense/fraud features), and **DistilBERT** (transaction text) behind a **pluggable** Python service, with a **Next.js** UI and **Odoo** persistence.

## End-to-end workflow

```mermaid
flowchart LR
  A[User uploads receipt + notes] --> B[Next.js /api/ai/receipts]
  B --> C[AI microservice POST /v1/pipeline/receipt]
  C --> D1[LayoutLM* — OCR and key values]
  D1 --> D2[Tabular scorer* — fraud / expense signals]
  D2 --> D3[DistilBERT* — category + sentiment]
  D3 --> B
  B --> E[JSON-RPC: cpos.ai.receipt create]
  E --> F[Odoo]
  B --> G[Response JSON to browser]
  G --> H[/ai/receipts dashboard]
```

\* `*` = current repo ships **stub** implementations in `services/ai-inference/app/pipelines/receipt.py` so you can run without GPU. Replace stubs with `transformers` + checkpoint IDs.

## What was added in this repo

| Piece | Path |
|-------|------|
| **HF inference API** | `services/ai-inference/` (FastAPI, Uvicorn) |
| **Next.js upload API** | `POST /api/ai/receipts` → `apps/web/src/app/api/ai/receipts/route.ts` |
| **BFF client** | `apps/web/src/lib/ai-inference-client.ts` |
| **Odoo write helper** | `apps/web/src/lib/odoo-ai-predictions.ts` (`call_kw` on `cpos.ai.receipt`) |
| **UI** | `GET /ai/receipts` — `apps/web/src/app/ai/receipts/page.tsx` (managers: `effectivePosManager`); old `/ai/phase3` redirects here |
| **Odoo addon (minimal)** | `integrations/odoo/cpos_ai/` — model `cpos.ai.receipt` + ACL |

## Environment

| Variable | Where | Description |
|----------|--------|-------------|
| `AI_INFERENCE_BASE_URL` | `apps/web` (Next server) | e.g. `http://127.0.0.1:8088` |
| `ODOO_AI_RECEIPT_MODEL` | `apps/web` | Default `cpos.ai.receipt` (override if you rename the model) |
| `AI_CORS_ORIGIN` | `services/ai-inference` | Optional; lock down in production |
| `AI_WHATSAPP_ENRICH` | `apps/web` | Set to `1` to polish outgoing WhatsApp body in `POST /api/whatsapp` (OpenAI or HF) |
| `HF_INFERENCE_API` / `HF_INFERENCE_TOKEN` | `apps/web` | Optional; [HF Inference](https://huggingface.co/docs/api-inference) for menu + enrich |
| `HF_TEXTGEN_MODEL` | `apps/web` | Default `google/flan-t5-small` (menu; adjust for your project) |
| `OPENAI_API_KEY` / `OPENAI_MENU_MODEL` / `OPENAI_ENRICH_MODEL` | `apps/web` | Optional; chat completions for menu or enrich |

## How to run locally

1. **Start inference**

   ```bash
   cd services/ai-inference
   python -m venv .venv
   . .venv/Scripts/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8088
   ```

2. **Set Next.js** (e.g. `apps/web/.env.local`):

   ```env
   AI_INFERENCE_BASE_URL=http://127.0.0.1:8088
   ```

3. **Install Odoo module** (copy `integrations/odoo/cpos_ai` to your Odoo `addons` path, **Update Apps List**, install **cpos AI - receipt predictions**).

4. **Open POS in browser** — manager/owner (or `canManageSession` without cashier) → **Sparkle** icon → **AI — receipts and invoices** (`/ai/receipts`).

## Swapping and fine-tuning models

- **Pipelines** are isolated in `services/ai-inference/app/pipelines/`. Replace `_stub_layoutlm` / `_stub_tabular` / `_stub_distilbert` with real `transformers` `Pipeline` or `AutoModel` instances.
- Keep the **output dataclass** shape in `app/pipelines/base.py` (or version the JSON) so the Next app and `cpos.ai.receipt` fields stay stable, or add migration when you add fields.
- **TabTransformer** expects **tabular** features: join LayoutLM `key_values` with numeric/encoded columns before your PyTorch/TabNet head (the stub merges text only).
- **DistilBERT** can be a `text-classification` head on HF with your own labels (`expense_category`, `sentiment`).

## Odoo “REST” integration (illustration)

The production path in this repo is **Next.js BFF** → `call_kw` (same as the rest of cpos), not a public Odoo HTTP route (avoids exposing DB credentials).

**Illustration** of creating a record from a trusted worker (e.g. Celery) using the same JSON-RPC that Next uses — usually via the Odoo shell or a small **internal** `ir.http` route with `auth="api_key"` in a private module.

**Example JSON-RPC (generic Odoo) — *do not* expose to the public internet without TLS + auth:**

```http
POST /web/dataset/call_kw
Content-Type: application/json
Cookie: session_id=... 

{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "call",
  "params": {
    "model": "cpos.ai.receipt",
    "method": "create",
    "args": [{ "name": "test", "fraud_score": 0.2, "expense_category": "travel", "sentiment": "neutral" }],
    "kwargs": {}
  }
}
```

(Exact cookie/session handling matches your existing cpos `odoo-client` authentication.)

## Extended AI features (implemented)

| Item | What was built |
|------|----------------|
| **WhatsApp menu (AI copy)** | Tab on `/ai/receipts`, **`POST /api/ai/whatsapp-menu`**, Python **`POST /v1/whatsapp/menu`**, optional HF/OpenAI in **`lib/ai-whatsapp-text.ts`**. Optional receipt SMS polish: **`AI_WHATSAPP_ENRICH=1`** on **`POST /api/whatsapp`** (body `enrich: false` skips). |
| **AI decisions dashboard** | **`/ai/dashboard`**, **`GET /api/ai/predictions`**, Recharts; header icon when user can view reports. |
| **Basket recommendations** | **`POST /api/pos/recommendations`** + **Suggested add-ons** in **CartPanel**; extend API for trained models. |

## Example response shape (upload API)

`POST /api/ai/receipts` returns:

```json
{
  "success": true,
  "data": {
    "pipeline": { "layoutlm": {}, "tabtransformer": {}, "distilbert": {}, "odoo_payload": { "summary": {} } },
    "odooRecordId": 42,
    "odooWarning": null
  }
}
```

If the Odoo model is not installed, `odooRecordId` is missing and `odooWarning` explains the RPC error; the **pipeline still returns** for UI and debugging.

## GraphQL

Odoo 17 **does not** enable GraphQL for arbitrary models out of the box. Options: **Graphene**-based custom server, or **Store API** in Odoo 18+ if you move versions. The recommended pattern here remains **BFF (Next) + `call_kw`**.

---
*This file is the Phase 3 deliverable summary; the blueprint `production_pos_next_js_odoo_blueprint.md` may be updated in a follow-up to reference these paths.*
