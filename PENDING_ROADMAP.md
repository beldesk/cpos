# cpos — pending work (sequenced)

Use this with **Post-audit** in `OdooPOS_Gap_Audit.md`. Status below is a living checklist.

## Still open (larger than one PR / needs Odoo spike)

| Area | Notes |
|------|--------|
| **Loyalty (full)** | **Gift cards**; applying promo **before** a paid order in Odoo’s native sense (e.g. auto-generated coupons); cheapest/free-product if your DB uses nonstandard reward shapes. **In repo now:** `POST /api/pos/loyalty/promo-lookup` + cart **Check**; preview supports cheapest / `per_point` / product; **rewards list** loads for any customer with a loaded CLV (not only if summary returned cards in an edge case). |
| **Combos (hardening)** | Edge cases across **Odoo 17.x minors**; optional **full attribute configurator** on one template (variants MVP exists). |
| **IRN (full prod)** | Observability, NIC edge cases, dashboards — outbox + `/api/compliance/irn/process` exist; `pos.order` read uses `fields_get` defensively. |
| **4C Restaurant (polish)** | Course fire, **kitchen printer / IoT**, **QR pay**, **open-tab** self-order (unpaid → pay at register), full table state machine. KDS + `/menu` MVP is in repo. |
| **Multi-warehouse (full)** | “Pick from other location” / fulfillment **flow** beyond grid + transfer. **Inventory** links managers to **`/stock-transfer`**. |
| **Scale** | Shift analytics beyond **session dashboard**, PSP→Odoo settlement automation. |

## Shipped in this repo (verify on your Odoo DB)

- **Register:** split pay, refunds, hold/recall, line notes, barcode, discounts, taxes, pricelists, fiscal, on-account, tips, UPI (session/confirm/webhook), cash rounding, cashier PIN, combos (parent/child + `price_extra`), loyalty redeem MVP, `create_from_ui` + `confirm_coupon_programs`.
- **Session / money:** `/api/session`, **Shift** page, cash in/out, close.
- **Dashboard:** **`/dashboard`** — session report via **`GET /api/reports/session`** (managers / `canViewReports`); totals, payment mix, top products, tax summary, IRN/GSTR links.
- **Inventory & stock:** inventory page, **inter-warehouse transfer** (`/stock-transfer`, `POST /api/pos/stock-transfer`).
- **Restaurant MVP:** tables (`/restaurant`), `table_id` on order, **KDS** (`/kitchen`, `/api/pos/kitchen`), **self-order** (`/menu`, `/api/pos/self-order`).
- **Warehouses:** list + product grid scope + **Settings → Sync** `pos_warehouse_id`.
- **India:** GSTR-1 link, IRN outbox when enabled, compliance routes.
- **Public API:** **`/api/v1/orders`** (GET/POST) with **`PUBLIC_API_TOKEN`**; **`GET /api/v1/status`** (ops, same bearer, **no rate-limit hit**); configurable **`PUBLIC_API_RATE_LIMIT`** (default 100/min); **Settings → Connection** shows token/rate hints.
- **Product variants (MVP):** template grouping + `VariantPickerModal`.  
- **Loyalty promo (MVP):** `POST /api/pos/loyalty/promo-lookup` (program `code` or `loyalty.rule` `code` on this register); cart **Check**; hint when customer is missing vs refresh rewards when set.

## BFF / UI (stubbed items — now wired)

| Item | What happens | Notes |
|------|----------------|--------|
| **WhatsApp receipt** | `POST /api/whatsapp` + `lib/whatsapp-send.ts` | Configure **`WHATSAPP_WEBHOOK_URL`** (POST JSON: `{ to, message, source }`) **or** Twilio: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` (e.g. `whatsapp:+1…`). Optional **`WHATSAPP_DEFAULT_COUNTRY_CODE`** (e.g. `91`) for bare 10-digit numbers. **503** if not configured. |
| **Settings → Staff** | **`GET /api/pos/cashiers`** (live Odoo) | Read-only; add/change users in Odoo, not in this UI. |
| **Settings → Tax** | **`GET /api/taxes`** → `account.tax` (sale) | Matches register tax set. |
| **Settings → Store / Terminal** | `localStorage` only | Device / receipt header / IoT IP — not written to Odoo (by design). |
| **Demo catalog** | N/A | Unused **`lib/demo-data.ts` removed** (no imports). |

## Remaining backlog (priority)

1. Loyalty: gift cards + **native** auto-coupon / checkout flows — **spike** your Odoo minor.  
2. Combos: minor-version regression tests.  
3. IRN hardening for production India.  
4. Restaurant polish (printers, tab, QR) if vertical is sold.  
5. Multi-warehouse fulfillment UX; optional OpenAPI ops beyond `v1/status`.  

## Suggested sprint split

| Sprint | Scope |
|--------|--------|
| Done | Variants MVP, 4C MVP, stock transfer, dashboard, `v1/status` + API rate env |
| Next | Loyalty full **or** IRN hardening (pick by market) |
| Then | 4C polish or multi-warehouse fulfillment |

---
*Revisit `OdooPOS_Gap_Audit.md` for gap-level detail and GAP 1–16 narratives.*
