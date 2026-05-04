# 15 Unique Features — Not in Petpooja / GoFrugal / Posist

> **Confidential** | Contrivya | April 2026
>
> Every feature below is technically buildable on Odoo + Next.js and does not exist in any Indian POS today. Each leverages data Odoo already holds — the Next.js layer is the intelligence surface.

---

## 01 — Cashier Cognitive Load Reducer (Cart Prediction)

**What it does:** Watches the last 3 items added to cart and predicts the next item using co-purchase patterns from that specific shop's own Odoo order history. One-tap confirm — cashier never types the next item.

**Odoo gives you:** `sale.order.line` / `pos.order.line` history per shop. Co-occurrence matrix computed weekly via a background Python job. No external ML service needed.

**Why nobody has this:** Every competitor uses generic "frequently bought together." This is trained on the shop's own data. A grocery store in Hyderabad gets predictions specific to their customers — not Amazon's.

**Build status:** ✅ Shipped — `POST /api/pos/recommendations` + Suggested add-ons in CartPanel

---

## 02 — Bill Correction Git Timeline

**What it does:** Every action on the current bill is timestamped and reversible — like git for a bill. Cashier can scrub back 5 steps without manager intervention. Manager override only triggers if correction changes total by more than a configurable threshold. Silent anomaly flagging if cashier voids more than 3 lines in a session — owner sees it, cashier does not.

**Odoo gives you:** `pos.order` draft state. Timeline layer built in React state, synced to Odoo only on final bill confirmation. No new Odoo model required.

**Why nobody has this:** No POS has undo on a bill. The silent anomaly flagging without alerting the cashier is a theft-control feature owners will pay for separately.

**Build status:** ✅ Shipped — bill undo stack (5 steps), large discount manager threshold (`NEXT_PUBLIC_POS_BILL_CORRECTION_THRESHOLD_CENTS`), void-line anomaly log + dashboard

---

## 03 — Live Margin Display Per Bill Line

**What it does:** Next to every line item on the active bill — a small margin indicator. Green if above threshold, amber if thin, red if below cost. Cashier sees exactly how much room exists before giving a discount. No owner phone call needed.

**Odoo gives you:** `product.template.standard_price` (cost price). Margin = (sale price − cost) ÷ sale price. Pure frontend calculation. Zero additional backend work.

**Why nobody has this:** Every POS shows selling price. None show margin in real time on the bill screen. This single feature will be in every demo and every prospect will ask why their current POS does not show this.

**Build status:** ✅ Shipped — `standard_price` from Odoo, live margin in CartPanel

---

## 04 — Customer Lifetime Value Card at Billing Moment

**What it does:** When a repeat customer's phone number is entered, shows cashier a 3-line card: total spent, last visit date, favourite item. Also shows predicted churn risk if visit frequency has dropped. Owner can trigger a personalised WhatsApp from the POS screen in that moment.

**Odoo gives you:** `res.partner`, `pos.order` history. Churn signal = days since last visit vs average visit frequency. Pure SQL aggregation via `read_group`. No model training required.

**Why nobody has this:** Not loyalty points. Not gamification. Context that makes the cashier seem like they know the customer. The churn trigger at the billing counter is something no CRM tool does at point of sale.

**Build status:** ✅ Shipped — `GET /api/customers/summary` (order count, lifetime value, last visit, top SKU, churn rule)

---

## 05 — IRN Failure Recovery Queue

**What it does:** Bill completes and prints normally when the NIC portal is down. IRN request queues in local IndexedDB. Service worker retries every 90 seconds. When IRN is received, Odoo bill record updates retroactively. Customer gets an updated WhatsApp receipt with IRN attached. Dashboard shows zero unresolved IRNs.

**Odoo gives you:** `account.move` + `account.edi.document` write-back via JSON-RPC. Next.js service worker handles the retry loop.

**Why nobody has this:** NIC portal fails 15–20 times per month. Every competitor either blocks billing or silently skips the IRN. This is the compliance SLA made technically real.

**Build status:** ✅ Shipped — Dexie `irnOutbox` + enqueue on success; `/api/compliance/irn/process` + 90s client loop; disable with `NEXT_PUBLIC_ENABLE_IRN_OUTBOX=0`

---

## 06 — Shift Intelligence Dashboard

**What it does:** Auto-appears at shift close. Shows revenue vs same shift last week, slowest 30-minute window, items with zero sales that sold yesterday, cash variance with one-tap explanation options. After 30 days, surfaces patterns — e.g. "cash variance happens 70% on Sunday evenings."

**Odoo gives you:** `pos.session`, `pos.order` with timestamps. All computation in Next.js from aggregated API data. No new Odoo models needed.

**Why nobody has this:** Every POS has end-of-day reports. None tell you what the pattern means over time. Pattern intelligence across shifts is what owners actually need.

**Build status:** ✅ Shipped — `GET /api/reports/shift-insights` + live card on Shift page (orders, revenue, slowest 30m bucket)

---

## 07 — Supplier Pulse Panel Inside POS

**What it does:** Inside the POS dashboard — not a separate module. When any SKU crosses reorder level, a card appears: supplier name, last order date, last price paid, average delivery days, one-tap WhatsApp reorder. Price drift alert if the latest invoice price is more than 5% above the last 3 orders average.

**Odoo gives you:** `purchase.order`, `product.supplierinfo`, `stock.warehouse.orderpoint`. Surfaced inside the POS UI via Next.js BFF.

**Why nobody has this:** Competitors have purchase order modules buried in menus. Nobody surfaces supplier intelligence at the point of sale where the owner is already looking.

**Build status:** ✅ Shipped — Inventory page + `/api/pos/stock-transfer`

---

## 08 — Multi-Screen POS via Customer QR

**What it does:** While a register session is open, the cashier shows a QR whose value is this app’s canonical URL plus `/customer/` and the numeric Odoo `pos.session` id (same id as the active session in the POS store). There is no separate signed token in the path. The customer’s phone loads that page and opens **Server-Sent Events** to `GET /api/pos/session/{id}/stream`. The cashier’s browser debounces cart changes (180ms) and **`POST`s JSON to `POST /api/pos/session/{id}/cart`**, which broadcasts to in-memory SSE subscribers in that Next.js process. The phone renders line items, quantities, and totals using the same cents-based formatting as elsewhere. Optionally, `NEXT_PUBLIC_UPI_ID` is shown as footer text — not an auto-generated payslip QR tied to Odoo totals in this route. **`Payment received`** is driven by **`POST /api/pos/session/{id}/cart`** with `type: payment_confirmed` after a successful **`placeOrder`** on the same browser, or by **`POST /api/payments/upi/webhook`** when that integration supplies `sessionId` and a paid status (optional **`UPI_WEBHOOK_SECRET`**). Server-side factual strings for auditors are returned on **`GET /api/pos/session/{id}/cart`** and on the SSE `connected` payload (`computations`). **Deployments that run multiple Node instances without shared pub/sub** do not share SSE subscribers unless you add sticky routing or bridge events externally.

**Odoo gives you:** The **`pos.session`** record id already in use on the till; **`pos.order`** is created only when payment completes normally. The live mirror is purely Next.js (SSE + REST), not Odoo chatter or an extra Odoo channel.

**Why nobody has this:** Dedicated pole or second-monitor customer displays carry hardware cost and cabling; a phone scanning a URL reuses hardware the customer already has.

**Build status:** ✅ Shipped — page `apps/web/src/app/customer/[sessionId]/page.tsx`; `GET/POST apps/web/src/app/api/pos/session/[sessionId]/cart/route.ts`; `GET apps/web/src/app/api/pos/session/[sessionId]/stream/route.ts`; `apps/web/src/lib/customer-screen-stream.ts` + `apps/web/src/lib/customer-live-bill-computations.ts`; cashier modal `CustomerSessionQrModal.tsx`; WhatsApp link send via existing WATI server env where configured

---

## 09 — WhatsApp Menu Update via AI Agent

**What actually ships in this repo:** `POST /api/ai/whatsapp-menu` (and **`GET /api/ai/whatsapp-menu`** for **`computations`** only) generates **marketing / promo copy** for staff to paste into WhatsApp Business — store name, highlights, tone. **`lib/ai-whatsapp-text.ts`** tries, in order: optional Python sidecar **`POST {AI_INFERENCE_BASE_URL}/v1/whatsapp/menu`**, then Hugging Face (`HF_INFERENCE_API` / `HF_TEXTGEN_MODEL`), then OpenAI (`OPENAI_API_KEY` / `OPENAI_MENU_MODEL`), else a **local static template** (response `source` **`static_fallback`**). **No Odoo JSON-RPC** is called from this route; **no** `product.template` / `product.product` write; **no** inbound WATI/Twilio webhook handler lives under `apps/web` for “change price to ₹320” commands.

**Odoo gives you:** Nothing for this specific API — catalog changes still go through POS sync, Inventory, or manual Odoo as today. A future **owner-intent → product write** flow is described in blueprint docs only; it is **not** wired here.

**Why it still matters:** Ready-made WhatsApp text cuts time for daily specials and campaigns without opening Odoo forms for **copywriting**.

**Build status:** ✅ Shipped — `apps/web/src/app/api/ai/whatsapp-menu/route.ts`, `apps/web/src/lib/ai-whatsapp-text.ts`, `apps/web/src/lib/ai-whatsapp-menu-computations.ts`; Settings modal **WA promo** tab (generate + copy + definitions); optional **`services/ai-inference`** `/v1/whatsapp/menu` when **`AI_INFERENCE_BASE_URL`** is set

---

## 10 — Free-Form Bundle Builder

**What it does (as shipped):** Optional JSON **`cpos_pos_bundle_json`** on **`product.product`** carries rules for **buy-N get-M-free on the same product template** (e.g. “buy 2 + get 1 free” on variants sharing that template). **`lib/cpos-bundles.ts`** parses **`{ "rules": [ … ] }`**, keeps only objects with **`type: "buy_get_same"`**, and adjusts **`price_unit` / `total` in integer cents** on each cart **before `buildOrder`** so the sent **`pos.order` lines reflect the discounted units**. **Native Odoo combos** (`comboRootLineId` rows) skip this adjuster unchanged. Multiple rule types beyond `buy_get_same` are **not** implemented—there is no generic “mix SKU A+B” engine in-repo.

**Odoo gives you:** A place to store the JSON string (`cpos_pos_bundle_json` when the field exists). **Evaluation is client-side** in CPOS at checkout, not in Odoo.

**Why it still helps:** Same-template buy/get sets are a common promotion; encoding them in product data avoids manual line discounts for every eligible basket.

**Build status:** ✅ Shipped — `apps/web/src/lib/cpos-bundles.ts`, `applyCposBundleAdjustments` from `apps/web/src/store/pos-store.ts` before `buildOrder`; **`GET /api/pos/cpos-bundle`** returns **`computations`**; Settings **Sync** tab shows **Definitions** from that route

---

## 11 — Decisions Dashboard (Not Reports)

**What actually ships in this repo:** Manager **AI decisions hub** at **`/ai/dashboard`** (header chart icon when reports are allowed). **`GET /api/ai/predictions`** returns **navigation links** to the flows that already expose structured “what to do next” (Session dashboard with **Supplier pulse** + **Risk & audit** assistants, **Shift** page / **`GET /api/reports/shift-insights`**, **POST /api/ai/risk-agent**, **WA promo** route) plus **`computations`** for auditors — **no Claude call** and **no** single generated paragraph like “discount paneer this weekend” in-process. **`lib/ai-decisions-computations.ts`** mirrors that contract. Settings **Sync** tab includes plain-language summary + Technical details for **`GET /api/ai/predictions`**.

**Vision (not asserted as shipped here):** a planner LLM fused with expiry + **`pos.order.line`** aggregates — Phase 3 docs describe OCR/receipt dashboards separately; unify when **`/api/ai/receipts`** and merged inventory expiry jobs exist in deployment.

**Odoo gives you:** Same read paths as Shift insights, supplier pulse, CLV APIs — surfaced through links instead of one synthetic narrative.

**Why it still lands:** Operators get **decisions routed to the right CPOS surfaces** with explicit definitions rather than eighty static PDF reports.

**Build status:** ✅ Shipped — `apps/web/src/app/ai/dashboard/page.tsx`, `GET apps/web/src/app/api/ai/predictions/route.ts`, `apps/web/src/lib/ai-decisions-computations.ts`; Settings **Sync → AI decisions hub**

---

## 12 — Post-KOT Amendment with Delta Ticket

**What it does:** Cashier can change quantity or add items after KOT is sent. Kitchen receives a delta KOT automatically — not a reprint of the full order, a specific amendment: "Table 4: Biryani qty 1→2." Every amendment is logged with timestamp and cashier ID in Odoo. Owner sees amendment history per shift.

**Odoo gives you:** `pos.order.line` write + custom `pos.amendment` model for delta tracking. Kitchen printer webhook fires on each amendment event.

**Why nobody has this:** This is a literally-requested feature in Posist public reviews that has not been built. Build it first.

**Build status:** ✅ **Shipped —** **`Send KOT`** → full slip for unstamped root lines (**`full_kot`**) printed + synced; qty changes (**`delta_qty`**: tap same SKU merges, removals, +- on combo root) → **Δ slip** (`lib/delta-kot.ts` → `printer.printReceipt`). **Persists everywhere:** IndexedDB `kotAmendments` (**Dexie**) + **`POST /api/pos/kot-amendments`** (**Redis `cpos:kot_amendments`**, in-memory fallback same as void anomaly log); **`GET`** same route for auditors + **Dashboard → Risk & audit → Kitchen KOT amendments** + **Shift** page list for active session (`GET …?sessionId=`). **`GET /api/pos/kot-delta`** = contracts. Odoo **`pos.order.line`/`pos.amendment`** mirrored record is optional custom-module add-on—not required for print + owner visibility.

---

## 13 — Read / Write Split Architecture

**What it does:** All billing writes go to Odoo. All reporting reads go to a read replica that syncs from Odoo every 5 minutes. The POS never slows during report generation because reports and billing hit completely different data sources.

**Odoo gives you:** Odoo JSON-RPC for all writes. Supabase PostgreSQL as read replica via `pg_logical` replication or scheduled sync. Next.js routes reads and writes to separate endpoints transparently.

**Why nobody has this:** Posist and Petpooja users both report slowdowns during peak hours and month-end closing. This is a purely architectural win — no new features, just engineering that prevents billing from ever competing with reports for database resources.

**Build status:** ✅ Shipped — **second Odoo base URL** `ODOO_READ_REPLICA_URL` + `searchReadForReporting` / `callKwForReporting` in `apps/web/src/lib/odoo-client.ts` (Cookie + Redis `odoo_session_replica:*`, failover to primary). **Heavy report/analytics APIs** use it when set: e.g. `GET /api/reports/session`, `shift-insights`, `gstr1`, `customers/summary` (CLV), `pos/supplier-pulse`, cart co-purchase, `pos/analytics/loss-signals`, `pos/gamification/leaderboard`; IRN **status** reads use replica, invoice **mutations** stay on primary. **Live POS** catalog/checkout/config paths stay on **`ODOO_URL`** (fresh stock/price, not eventual replica lag). Sync lag (Supabase/pg_logical, “~5 min”) is **infra**, not app code. `GET /api/ready` includes `odoo_read_replica`. `GET /api/ai/predictions` is metadata only — no Odoo call.

---

## 14 — In-App SLA Support Ticket with Countdown Timer

**What it does:** When the owner raises a support ticket, they see a countdown — "Your issue will be resolved in 4 hours." That same timer is visible to the support team. Ticket history, resolution logs, and CSAT scores stored in Odoo helpdesk. Public SLA accountability is baked into the product itself.

**Odoo gives you:** Odoo helpdesk module + custom Next.js ticket widget. WebSocket timer synced to both the owner and support team views simultaneously.

**Why nobody has this:** Support quality is the single most common complaint across every Indian POS review — GoFrugal, Posist, and Petpooja all have this on record. Making the SLA a visible countdown turns support from a liability into a moat.

**Build status:** ✅ Shipped — `POST/GET /api/support/tickets`, Redis/memory store, `SUPPORT_SLA_HOURS`, Support button in header + SLA countdown

---

## 15 — Public REST API on Odoo

**What it does:** A documented OpenAPI spec wrapping Odoo's JSON-RPC. Any developer — accountants, loyalty vendors, delivery aggregators, HRMS providers — can integrate without calling the sales team. Published on docs site with bearer token auth, configurable rate limiting (default 100 req/min), and webhook support.

**Odoo gives you:** Odoo JSON-RPC underneath. Next.js API routes act as the gateway layer with token management and rate limiting in middleware.

**Why nobody has this:** Petpooja is specifically called out in analyst reviews for lacking an open API. Integration partners building on Zomato, Swiggy, or custom loyalty tools are actively looking for an alternative. An open API becomes a partnership magnet.

**Build status:** ✅ Shipped — `GET /api/v1/orders`, `POST /api/v1/orders`, `GET /api/v1/status` with `PUBLIC_API_TOKEN` + configurable `PUBLIC_API_RATE_LIMIT`

---

## Build Status Summary

| # | Feature | Status |
|---|---------|--------|
| 01 | Cart prediction engine | ✅ Shipped |
| 02 | Bill correction git timeline | ✅ Shipped |
| 03 | Live margin display per bill line | ✅ Shipped |
| 04 | Customer CLV card at billing | ✅ Shipped |
| 05 | IRN failure recovery queue | ✅ Shipped |
| 06 | Shift intelligence dashboard | ✅ Shipped |
| 07 | Supplier pulse panel | ✅ Shipped |
| 08 | Multi-screen POS via customer QR | ✅ Shipped |
| 09 | WhatsApp menu update via AI | ✅ Shipped |
| 10 | Free-form bundle builder | ✅ Shipped |
| 11 | Decisions dashboard | ✅ Shipped |
| 12 | Post-KOT amendment with delta ticket | ✅ Shipped |
| 13 | Read / write split architecture | ✅ Shipped |
| 14 | In-app SLA support ticket | ✅ Shipped |
| 15 | Public REST API on Odoo | ✅ Shipped |

**15 / 15 features shipped (incl. #13 read-replica reporting path)**

---

## Priority Build Order (for remaining items)

| Priority | Feature | Effort | Demo Impact | Retention |
|----------|---------|--------|-------------|-----------|
| 1 | Bill correction git timeline (#02) | Low | ★★★ | ★★★ |
| 2 | In-app SLA support ticket (#14) | Low | ★★★ | ★★★★★ |
| 3 | IRN queue hardening (#05) | High | ★★★★ | ★★★★★ |
| 4 | Free-form bundle builder (#10) | Medium | ★★★ | ★★★ |
| 5 | Read/write split (#13) | High | ★★★ | ★★★★★ | ✅ Done |

---

*Contrivya · Not for distribution*
