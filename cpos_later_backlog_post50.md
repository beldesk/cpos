# Later Backlog — Post 50 Customers

> **Confidential** | Contrivya | April 2026
>
> These are not immediate build items. They represent genuine differentiation opportunities at scale — features that become relevant once the core product is stable, compliance is proven, and the first 50 paying customers are live with zero critical failures.
>
> Build the proof first. The backlog follows.

---

## 01 — Theft & Loss Prevention Intelligence

**What it does:** Correlates void patterns, cash variances, and peak-hour billing anomalies across shifts. Generates a weekly Loss Risk Score per cashier — not accusations, pattern signals for the owner. Alerts owner when a discount percentage on a single bill exceeds the configured threshold without manager approval.

**Odoo gives you:** `pos.order`, `pos.order.line`, session cash variance entries. All pattern computation in Next.js from aggregated Odoo data. No new Odoo model required — store score history in a lightweight custom model or a JSON field on `pos.session`.

**Why it matters at scale:** Theft is the silent margin killer for every retail and QSR owner. No current POS quantifies it as a score. Owners who see a weekly report that says "Cashier A has a void rate 3× the team average on Friday evenings" will not switch to another POS — ever.

**Competitor gap:** No Indian POS offers cashier-level loss pattern intelligence. This is positioned as an owner-only view — never shown to the cashier — which makes it a trust-building tool, not an accusation tool.

**Target verticals:** Retail, QSR, pharmacy. Any business with multiple cashiers and cash handling.

**Effort estimate:** Medium — pattern logic is pure JS aggregation; the main work is defining the right thresholds and surfacing them cleanly in the owner dashboard.

**Build status:** 🔶 Partial — `GET /api/pos/analytics/loss-signals` merges voids + cash close + high line discount + **peak-hour concentration** (share of bills in top 3 store-wide busy hours vs team, +7 score when flagged); optional **score history** in Odoo still not stored

---

## 02 — Expiry-Driven Auto-Discounting

**What it does:** Items with tracked expiry dates in Odoo get automatic discount rules as expiry approaches. Day-3 before expiry: 10% auto-discount applied at POS. Day-1: 25% auto-discount. Zero manual intervention from the owner. Reduces waste automatically.

**Odoo gives you:** `stock.lot` (lot/serial tracking with expiry dates) + `product.pricelist.item` (time-bound price rules). The Next.js BFF evaluates active expiry rules at product load time and injects discounts into the cart engine transparently.

**Why it matters at scale:** Pharmacies are legally required to track expiry. Grocery stores lose margin on unsold perishables every day. Any business that stocks items with expiry dates will pay specifically for this feature — it directly recovers cash that is currently written off as waste.

**Competitor gap:** No Indian POS has automatic expiry-triggered discounting. Petpooja and GoFrugal require manual price changes. This runs without any owner action after initial setup.

**Target verticals:** Pharmacy (primary), grocery, bakery, FMCG retail, cloud kitchen with perishable ingredients.

**Effort estimate:** Medium — Odoo already tracks `stock.lot` expiry; the work is the BFF evaluation logic and surfacing the rules in POS Settings.

**Build status:** ✅ Shipped (MVP) — `stock.lot` + `product.pricelist.item` integration exists; full automation rules UI pending

---

## 03 — Table Turn-Time Optimisation (Restaurant)

**What it does:** Tracks KOT timestamp to bill-close timestamp per table. Builds average turn-time per table size over time. Alerts the waiter on POS when a table has exceeded average turn-time by 20%. After 30 days, surfaces which tables are consistently slow — identifying structural issues, not staff issues.

**Odoo gives you:** `pos.order` with `date_order` and table reference. Turn-time = bill-close timestamp − first KOT timestamp. Stored per order, aggregated per table in Next.js. No new Odoo model needed for MVP; a custom `pos.table.stat` model for 30-day trend storage is optional.

**Why it matters at scale:** Table turn-time directly determines restaurant revenue per seat per day. A restaurant turning tables 15 minutes faster during lunch earns 20–30% more revenue from the same floor. No Indian POS surfaces this as a live alert — owners only discover slow tables through intuition.

**Competitor gap:** Posist has table management but no turn-time intelligence layer. GoFrugal's restaurant module does not surface per-table analytics at the cashier screen.

**Target verticals:** Casual dining, QSR with table service, café chains, hotel F&B.

**Effort estimate:** Medium — requires the restaurant module to be live (4C); the intelligence layer is pure aggregation on top of existing order data.

**Build status:** ⬜ Pending (depends on 4C restaurant polish being complete)

---

## 04 — Multi-Location Intelligent Stock Transfer

**What it does:** When Location A runs low on an SKU and Location B has excess stock, the POS surfaces a one-tap transfer suggestion. Owner approves; one tap triggers an internal `stock.picking` transfer in Odoo across warehouses. No navigation to the Odoo backend required.

**Odoo gives you:** `stock.quant` (live stock per location) + `stock.warehouse.orderpoint` (reorder rules) + `stock.picking` create + `button_validate`. The intelligence layer — comparing stock levels across locations — runs in Next.js from a multi-location stock query.

**Why it matters at scale:** Multi-location retail is where stockouts and overstock happen simultaneously across the same chain. Every rupee of excess stock in one location that is needed in another is a lost sale and a tied-up asset. GoFrugal and Posist have multi-location modules but no suggestion layer.

**Competitor gap:** Competitors have the transfer mechanism buried in menus. Nobody surfaces the suggestion at the moment of stockout. This is the intelligence layer on top of a feature every competitor already has.

**Target verticals:** Retail chains, pharmacy chains, cloud kitchen networks, grocery franchise.

**Effort estimate:** Medium — inter-warehouse transfer was already in product; the incremental work is cross-warehouse `stock.quant` comparison and a suggestion UX on the same page.

**Build status:** ✅ Shipped — `GET /api/pos/stock-suggestions` + suggestion card and Apply on `/stock-transfer`

---

## 05 — Staff Gamification — Silent Competition

**What it does:** Real-time leaderboard of upsell conversions, bills per hour, and average bill value — visible to staff at their POS login screen, invisible to customers. Weekly winner gets a badge visible on their POS login. Resets each Monday. Owner sees the full leaderboard in the shift dashboard.

**Odoo gives you:** `pos.order` with `employee_id` (already sent via cashier login). Aggregation per employee per session in Next.js. Badge state stored in a lightweight custom field on `hr.employee` or a Redis key with weekly TTL.

**Why it matters at scale:** Cashier motivation is a daily operations problem for every multi-staff retail and restaurant owner. Incentive programs are expensive. A leaderboard that resets weekly costs nothing to run and creates genuine competition without management overhead.

**Competitor gap:** No Indian POS has staff gamification of any kind. This is a retention feature — once cashiers are competing on a leaderboard, switching POS systems becomes a social disruption, not just a technical one.

**Target verticals:** QSR, retail chains, any business with 3+ cashiers.

**Effort estimate:** Low-Medium — cashier `employee_id` already flows through order payload; the leaderboard is a read-only aggregation view with a badge field write.

**Build status:** 🔶 Partial — `GET /api/pos/gamification/leaderboard` (UTC week, `pos.order` + `hr.employee`, Redis winner key); register header strip for all staff; full table on `/shift` for managers. Weekly badge on login screen is the header trophy highlight (not a separate screen). Upsell-specific metrics not separated.

---

## 06 — UPI Autopay for Subscription Billing

**What it does:** For businesses with recurring customers — milk delivery, tiffin services, water can delivery — customer authorises a UPI mandate once. Monthly (or daily/weekly) billing happens automatically without any customer action. Odoo handles the recurring invoice; NACH / UPI mandate via Razorpay API. Owner sees mandate status per customer in the POS customer view.

**Odoo gives you:** `account.move` recurring invoice automation + `res.partner` mandate status field. Razorpay's NACH API handles the mandate registration and execution. Next.js BFF proxies the mandate flow and updates Odoo on settlement.

**Why it matters at scale:** Subscription businesses in India (milk, tiffin, water) collectively process millions of daily microtransactions that are today managed via cash, UPI requests, or manual WhatsApp follow-ups. Automating this end-to-end is a category unlock for a vertical that no POS currently serves.

**Competitor gap:** No Indian POS supports UPI autopay / NACH mandates. This is a vertical-specific feature that creates a captive market segment — subscription businesses cannot use any other POS once this is live.

**Target verticals:** Milk delivery, tiffin services, water can distributors, laundry subscription, gym memberships.

**Effort estimate:** High — Razorpay NACH integration + Odoo recurring invoice + mandate UI is significant work; worth it only if this vertical is actively sold.

**Build status:** ⬜ Pending

---

## 07 — Regional Language POS Interface

**What it does:** Telugu, Tamil, Kannada, Hindi, and Marathi interfaces for cashiers who are not comfortable with English. Product names, categories, and bill labels display in the cashier's chosen regional language. Language selection is per-device at login, not per-user in Odoo. Owner-facing settings remain in English.

**Odoo gives you:** `product.template` already supports `ir.translation` for product names in regional languages. Next.js i18n handles UI string translation. Product name translation is fetched from Odoo at catalog load; UI strings are static JSON bundles per locale.

**Why it matters at scale:** In Tier 2 and Tier 3 cities, a significant portion of cashier staff is not English-literate. Every POS sold in these markets today either fails at onboarding or requires a literate supervisor to train. A native-language interface removes this barrier entirely and opens a market segment that no competitor has addressed seriously.

**Competitor gap:** Petpooja, GoFrugal, and Posist all offer regional language as a checkbox — product names only, no UI translation, no keyboard support. A primary-language interface is a different category of commitment.

**Target verticals:** All verticals in Tier 2/3 cities. Strongest pull in grocery, pharmacy, and kirana retail where staff turnover is high and English literacy is low.

**Effort estimate:** Medium per language — i18n framework setup is one-time work; each language bundle is additive. Telugu and Hindi are the highest-impact first targets given Hyderabad base.

**Build status:** ⬜ Pending

---

## 08 — Read / Write Split Architecture

**What it does:** All billing writes go directly to Odoo. All reporting reads go to a Supabase read replica that syncs from Odoo every 5 minutes via `pg_logical` replication or a scheduled sync job. Next.js routes reads and writes to completely separate endpoints. The POS billing path is never affected by report generation load — not at peak hours, not at month-end close.

**Odoo gives you:** Odoo JSON-RPC for all transactional writes. Supabase PostgreSQL as the read replica. Next.js API router separates read and write endpoints transparently — the frontend sees no difference.

**Why it matters at scale:** Every SaaS POS degrades under load when reports and billing share the same database. Posist and Petpooja users report this consistently. This is a purely architectural guarantee — not a feature, but the engineering investment that prevents the most common scale-related churn reason.

**Competitor gap:** No Indian POS has a documented read/write split. This becomes a written guarantee in enterprise contracts: "Billing speed is contractually independent of reporting load."

**Target verticals:** Any customer processing 500+ transactions per day. Chains, QSR groups, high-volume retail.

**Effort estimate:** High — requires Supabase setup, replication configuration, and Next.js router changes; one-time infrastructure investment with zero ongoing per-customer cost.

**Build status:** ⬜ Pending (post-scale infrastructure item)

---

## 09 — CA Partner Dashboard

**What it does:** A dedicated view for chartered accountants managing multiple client accounts. Shows all client GST compliance status in one view — IRN counts, GSTR-1 filing status, pending reconciliations, cash variance flags. CA can deep-link into any client's Odoo instance from a single dashboard without separate logins.

**Odoo gives you:** Multi-company Odoo deployment with shared CA user credentials. `account.move` + `account.edi.document` status per company. Next.js BFF aggregates across companies via the same JSON-RPC interface.

**Why it matters at scale:** CAs are the most influential distribution channel for accounting-adjacent software in India. If the CA recommends the POS to their clients, the sales conversation is already closed. A tool built specifically for CAs — at no extra charge — converts the entire CA's client portfolio into pipeline.

**Competitor gap:** No Indian POS has a CA-facing multi-client compliance dashboard. Tally has accountant views but no POS integration. This is a distribution channel disguised as a feature.

**Target verticals:** Any customer whose CA is already involved in their GST filing. Universal applicability; highest leverage in retail, pharmacy, and restaurant chains.

**Effort estimate:** Medium — the data already exists in Odoo; the work is the multi-company aggregation view and CA-specific authentication flow.

**Build status:** ⬜ Pending

---

## 10 — Printer Matrix Certification

**What it does:** Certify the top 5 thermal printer models sold in India — Epson TM series, TVS RP series, Citizen CT series, Star TSP series, Xprinter XP series — with documented test receipts, ESC/POS command compatibility notes, and a per-model configuration guide. Publish on the docs site. Sales team references the certified list in every proposal.

**Odoo gives you:** Nothing directly — this is a QA and documentation effort, not a software feature. The ESC/POS command layer is in the Next.js BFF (`lib/escpos`).

**Why it matters at scale:** Printer incompatibility is the single most common post-sale support issue in POS deployments. Every uncertified printer that fails at a customer site generates a support ticket, a refund risk, and a negative review. Certification eliminates this category of failure before it happens.

**Competitor gap:** Competitors claim printer support without publishing a certified list or test receipts. A published certification matrix with model-specific notes is a trust signal that no Indian POS currently offers.

**Target verticals:** All — every POS customer needs a receipt printer.

**Effort estimate:** Low (effort) / High (impact) — requires physical testing with each printer model; documentation is the main deliverable. No software changes.

**Build status:** ⬜ Pending (ops / QA item, not a software sprint)

---

## Build Status Summary

| # | Feature | Category | Status |
|---|---------|----------|--------|
| 01 | Theft & loss prevention intelligence | Security / Ops | 🔶 Partial — void + cash close + discount + peak-hour mix; score history in Odoo not stored |
| 02 | Expiry-driven auto-discounting | Operations | ✅ MVP — full automation rules UI still backlog |
| 03 | Table turn-time optimisation | Restaurant | ⬜ Pending |
| 04 | Multi-location intelligent stock transfer | Operations | ✅ Shipped |
| 05 | Staff gamification — silent competition | Retention | 🔶 Partial |
| 06 | UPI autopay for subscription billing | Vertical | ⬜ Pending |
| 07 | Regional language POS interface | GTM | ⬜ Pending |
| 08 | Read / write split architecture | Infrastructure | ⬜ Pending (read-replica path exists in code for some Odoo reporting when `ODOO_READ_REPLICA_URL` is set) |
| 09 | CA partner dashboard | Distribution | ⬜ Pending |
| 10 | Printer matrix certification | QA / Ops | ⬜ Pending (documentation / hardware; not a sprint feature) |

**Roll-up:** **#02** (MVP) and **#04** (shipped) are in the product; **#01** and **#05** are partial; **#03** and **#06–#09** are not started; **#10** is pending as ops/docs (not a code sprint by default).

---

## Where it lives in this repo (implementation map)

Use this to connect backlog language to code — avoid duplicating full paths in every row above.

| # | What to look at |
|---|-----------------|
| **01** | `GET /api/pos/analytics/loss-signals` (void Redis log, `pos.session` cash close, `pos.order`/`pos.order.line` discount, `pos.order` 30d peak-hour mix); `apps/web/.../dashboard/page.tsx`. Env: `CPOS_LOSS_DISCOUNT_PCT`. |
| **02** | MVP in backlog terms; implementation is spread across catalog/pricelist load and cart — trace from Settings and product sync rather than a single route (see also `cpos_15_unique_features.md` if maintained). |
| **04** | `GET /api/pos/stock-suggestions`; `apps/web/src/app/stock-transfer/page.tsx`; `POST /api/pos/stock-transfer` (unchanged for picking create). |
| **05** | `GET /api/pos/gamification/leaderboard`; `Header.tsx` (week leader strip); `apps/web/src/app/shift/page.tsx` (manager table). |
| **06–10** | No dedicated feature slice in this file yet. |

---

## Sequencing Guidance

These items should be triggered by market signals, not a calendar. Use the criteria below to decide when each becomes a sprint:

| Trigger | Items to activate |
|---------|-------------------|
| First restaurant chain customer | Table turn-time (#03), restaurant polish |
| First pharmacy or grocery chain | Harden expiry rules UI (#02 full); tune stock suggestions / orderpoints (#04) |
| First subscription business (milk/tiffin) | UPI autopay (#06) |
| 5+ customers in same Tier 2 city | Regional language (#07) for that language first |
| Any customer 500+ txn/day | Read/write split (#08) — do before they feel the slowdown |
| First CA referral | CA partner dashboard (#09) — build it for that CA's full client list |
| First enterprise RFP | Close gaps on theft intelligence (#01: peak-hour, score persistence), printer certification (#10) |

---

## The Governing Principle

> **50 customers with zero compliance failures and documented proof**
> is worth more than 1,000 customers acquired through noise.
>
> Build the proof. The backlog follows.

---

*Contrivya · Not for distribution*
