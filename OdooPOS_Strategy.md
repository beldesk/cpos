# Odoo POS + Next.js Wrapper — Product Strategy

> **CONFIDENTIAL** | Prepared by Contrivya | April 2026

---

## 📊 At a Glance

| **15** Unique Features | **8** Competitor Gaps | **1** Category Unlock |
|---|---|---|

---

## Executive Summary

This document captures the complete product strategy for building an Odoo-backed, Next.js-wrapped POS system that competes and wins in the Indian SMB market. It covers unique features not available in Petpooja, GoFrugal, or Posist; verified competitor gaps derived from real user complaints; one category-level unlock; and a prioritised build sequence.

> **🎯 Core Positioning**
> You are not building POS software. You are building a **retail operating system that thinks for the owner**. Odoo is the free, powerful backend. Your Next.js layer is the experience moat — and the compliance guarantee nobody else can match.

> **⚡ The Compliance Moat**
> Your Odoo backend gives you **48-hour GST rule compliance** — the fastest in the market. Write this as an SLA guarantee. No Petpooja or GoFrugal reseller can match it because they do not control their stack.

---

## Part 1: Unique Features Nobody Has Built

These 15 features are technically buildable on Odoo + Next.js and do not exist in any Indian POS today. Each leverages data Odoo already holds — your Next.js layer is the intelligence surface.

---

### 01 — Cashier Cognitive Load Reducer (Cart Prediction)

**What you build:** Watch the last 3 items added to cart and predict the next item using co-purchase patterns from that specific shop's own Odoo sale order history. One-tap confirm. Cashier never types the next item.

**Odoo gives you:** `sale.order.line` history per shop. Run co-occurrence matrix weekly via background Python job. No external ML needed.

**Why nobody has this:** Every competitor uses generic frequently-bought-together. This is trained on the shop's own data. A grocery store in Hyderabad gets predictions specific to their customers — not Amazon's.

---

### 02 — Bill Correction Git Timeline

**What you build:** Every action on the current bill is timestamped and reversible — like git for a bill. Cashier can scrub back 5 steps without manager intervention. Manager override only triggers if correction changes total by more than X%. Silent anomaly flagging if cashier voids more than 3 lines in a session.

**Odoo gives you:** `pos.order` draft state. Build timeline layer in React state, sync to Odoo only on final bill confirmation.

**Why nobody has this:** No POS has undo on a bill. The anomaly flagging without alerting the cashier is a theft-control feature owners will pay for.

---

### 03 — Live Margin Display Per Bill Line

**What you build:** Next to every line item on the active bill — a small margin indicator. Green if above threshold, amber if thin, red if below cost. Cashier sees exactly how much room exists before giving a discount. No owner phone call needed.

**Odoo gives you:** `product.template.standard_price` (cost). Margin = (sale price - cost) / sale price. Pure frontend calculation. Zero additional backend work.

**Why nobody has this:** Every POS shows selling price. None show margin in real time on the bill screen. This single feature will be in every demo and every customer will ask why their current POS doesn't show this.

---

### 04 — Customer Lifetime Value Card at Billing Moment

**What you build:** When a repeat customer's phone number is entered, show cashier a 3-line card: total spent, last visit date, favourite item. Also show predicted churn risk if visit frequency has dropped. Owner can trigger a personal WhatsApp from the POS screen in that moment.

**Odoo gives you:** `res.partner`, `pos.order` history. Churn signal = days since last visit vs average visit frequency. Pure SQL aggregation.

**Why nobody has this:** Not loyalty points. Not gamification. Just context that makes the cashier seem like they know the customer. The churn trigger at the billing counter is something no CRM tool does at point of sale.

---

### 05 — IRN Failure Recovery Queue

**What you build:** Bill completes and prints normally when NIC portal is down. IRN request queues in local IndexedDB. Service worker retries every 90 seconds. When IRN is received, Odoo bill record updates retroactively. Customer gets updated WhatsApp receipt with IRN attached. Dashboard shows zero unresolved IRNs.

**Odoo gives you:** Next.js service worker + IndexedDB + Odoo `account.move` write-back via JSON-RPC.

**Why nobody has this:** NIC portal fails 15-20 times per month. Every competitor either blocks billing or silently skips IRN. This is your compliance SLA made technically real.

---

### 06 — Shift Intelligence Dashboard

**What you build:** Auto-appears at shift close. Shows revenue vs same shift last week, slowest 30-minute window, items with zero sales that sold yesterday, cash variance with one-tap explanation options. Variance explanations stored — after 30 days shows patterns like 'cash variance happens 70% on Sunday evenings'.

**Odoo gives you:** `pos.session`, `pos.order` with timestamps. All computation in Next.js from API data. No new Odoo models needed.

**Why nobody has this:** Every POS has end-of-day reports. None tell you what the pattern means. Pattern intelligence over time is what owners actually need.

---

### 07 — Supplier Pulse Panel Inside POS

**What you build:** Inside POS dashboard — not a separate module. When any SKU crosses reorder level, a card appears: supplier name, last order date, last price paid, average delivery days, one-tap WhatsApp reorder. Price drift alert if invoice price is more than 5% above last 3 orders average — flagged at goods receipt entry.

**Odoo gives you:** `purchase.order`, `product.supplierinfo`, `stock.warehouse.orderpoint`. Surface inside POS UI.

**Why nobody has this:** Competitors have purchase order modules buried in menus. Nobody surfaces supplier intelligence at the point of sale where the owner is already looking.

---

### 08 — Multi-Screen POS via Customer QR

**What you build:** When billing starts, generate a session URL with a live token. Customer scans a QR code with their own phone. Their phone becomes the customer-facing display — shows items being added, running total, UPI QR for payment. Payment confirmation returns to POS via webhook.

**Odoo gives you:** Next.js with WebSocket or SSE. Odoo session ID as channel key. Customer phone connects to hosted Next.js and subscribes to session events.

**Why nobody has this:** Customer-facing displays cost Rs. 8,000-15,000 extra. This eliminates that hardware cost entirely. In a price-sensitive market that is a closing argument.

---

### 09 — WhatsApp Menu Update via AI Agent

**What you build:** Owner sends a voice note or text to a WhatsApp number — 'Change dal makhani to Rs. 320' or 'Add new item Paneer Tikka at Rs. 280, category Starters'. AI agent parses it and updates Odoo product price or creates new product. POS reflects change instantly. No login, no navigation, no form.

**Odoo gives you:** Twilio/WATI webhook → Claude API for parsing → Odoo JSON-RPC write. Three API calls total.

**Why nobody has this:** Menu updates are the top complaint in Petpooja reviews — described as time-consuming and manual. This makes it a 10-second WhatsApp action.

---

### 10 — Free-Form Bundle Builder

**What you build:** Any item can be part of any bundle including itself — e.g. Buy 2 Biryanis get 1 free works. Rules stored as JSON on Odoo `product.template` custom field. Next.js evaluates bundle eligibility at cart build time, not billing time. No restriction on item overlap.

**Odoo gives you:** Odoo `product.template` custom field for bundle rules. Cart evaluation logic purely in Next.js before any Odoo call.

**Why nobody has this:** Posist explicitly cannot add the same item twice in a set menu. GoFrugal combo rules are rigid. This is zero-restriction bundling.

---

### 11 — Decisions Dashboard (Not Reports)

**What you build:** Replace 'Reports' navigation with 'Decisions'. Instead of Sales Report, show: 'You should run a discount on Paneer Butter Masala this weekend — it is 34% below last week's volume and you have 8kg of paneer expiring in 3 days.' One Claude API call with the right inventory + sales context.

**Odoo gives you:** Odoo inventory expiry dates + `pos.order` line aggregation. Context constructed in Next.js, Claude API generates the recommendation.

**Why nobody has this:** Every POS has 80+ reports. None tell owners what to do. Data without action is noise. Owners who see decisions instead of dashboards will never go back.

---

### 12 — Post-KOT Amendment with Delta Ticket

**What you build:** Cashier can change quantity or add items after KOT is sent. Kitchen receives a delta KOT automatically — not a new KOT, a specific amendment: 'Table 4: Biryani qty 1→2'. Every amendment logged with timestamp and cashier ID in Odoo. Owner sees amendment history per shift.

**Odoo gives you:** Odoo `pos.order` line update + custom `pos.amendment` model for delta tracking. Kitchen printer webhook on amendment.

**Why nobody has this:** This is a literally-requested feature in Posist reviews that was not built. You build it before they do.

---

### 13 — Read/Write Split Architecture

**What you build:** All billing writes go to Odoo. All reporting reads go to a Supabase read replica that syncs from Odoo every 5 minutes. POS never slows during report generation because reports and billing hit completely different data sources.

**Odoo gives you:** Odoo JSON-RPC for writes. Supabase PostgreSQL as read replica via `pg_logical` replication or scheduled sync. Next.js routes reads and writes to different endpoints.

**Why nobody has this:** Posist and Petpooja users both report slowdowns during peak hours and month closing. This is a purely architectural win — no new features, just smart engineering.

---

### 14 — In-App Support SLA Timer

**What you build:** When owner raises a support ticket, they see a countdown — 'Your issue will be resolved in 4 hours.' That same timer is visible to your support team. Public SLA accountability baked into the product itself. Ticket history, resolution logs, and CSAT stored in Odoo helpdesk module.

**Odoo gives you:** Odoo helpdesk module + custom Next.js ticket widget. WebSocket timer synced to both owner and support views.

**Why nobody has this:** Support quality is the single most common complaint across every Indian POS review. Making your SLA a visible countdown in the product turns support into a differentiator, not a liability.

---

### 15 — Public REST API on Odoo

**What you build:** Documented OpenAPI spec wrapping Odoo's JSON-RPC. Any developer — accountants, loyalty vendors, delivery aggregators — can integrate without calling your sales team. Publish it on docs site. Integration partners who are frustrated with Petpooja's closed system will come to you.

**Odoo gives you:** Odoo JSON-RPC wrapped in Next.js API routes layer with OAuth2 tokens, rate limiting, and webhook support.

**Why nobody has this:** Petpooja has been specifically called out for lacking an open API. Your open API becomes a partnership magnet.

---

## Part 2: Competitor Gaps — Verified from Real User Complaints

These gaps are not assumptions. They are extracted from verified user reviews on Capterra, G2, Trustpilot, and SoftwareSuggest for Petpooja, GoFrugal, Posist, and DotPe.

---

### GAP 01 — Menu Updates Are Manual and Slow

**What you build:** AI-assisted WhatsApp menu sync. Voice note or text to a WhatsApp number updates Odoo product immediately. No POS login required.

**Technical stack:** Twilio/WATI webhook + Claude API for natural language parsing + Odoo product write via JSON-RPC.

**Sales weapon:** Petpooja users specifically cite 'menu management is time-consuming, manual updates required' in reviews. Demo this in your first 60 seconds.

---

### GAP 02 — Billing Slowdowns During Peak Hours and Month Close

**What you build:** Read/write split architecture. Billing always hits Odoo directly. Reporting always hits Supabase read replica. Billing speed is never affected by report generation load.

**Technical stack:** Supabase PostgreSQL read replica synced from Odoo every 5 minutes. Next.js API router separates read and write endpoints.

**Sales weapon:** Posist users report backend slowness at week start and month closing. Petpooja users report peak hour slowdowns. You guarantee no slowdowns — in writing.

---

### GAP 03 — Combo and Set Menu Item Restrictions

**What you build:** Free-form bundle builder with zero item overlap restrictions. Same item can appear in multiple roles within one bundle. Rules evaluated at cart build time in Next.js.

**Technical stack:** Bundle rules as JSON in Odoo `product.template` custom field. Cart evaluation in Next.js before any Odoo API call.

**Sales weapon:** A verified Posist user explicitly states 'combo cannot be added to set menu, same item cannot be added again.' This is a daily frustration for QSR operators.

---

### GAP 04 — Quantity Locked After KOT Is Punched

**What you build:** Post-KOT amendment with delta kitchen ticket. Quantity changes allowed after KOT with full audit trail. Kitchen receives only the delta — not a reprint of the entire order.

**Technical stack:** Custom Odoo `pos.amendment` model + delta KOT generation + kitchen printer webhook on amendment event.

**Sales weapon:** A verified Posist user requests this specific feature in a public review. Build it before Posist does. It is a daily cashier pain point.

---

### GAP 05 — Feature Requests Rejected or Take Months

**What you build:** This is your positioning weapon, not a feature. Odoo's open-source module system means any custom field, workflow, or logic is buildable in 2 weeks without touching core code. Offer a written 2-week feature SLA.

**Technical stack:** Odoo module architecture. No vendor lock-in. Custom fields, computed fields, and automation rules via Odoo Studio or custom modules.

**Sales weapon:** A GoFrugal user reports six months of rejected feature requests. Your pitch: *'We run open source. If it is possible, we build it in 2 weeks. In writing.'* No SaaS black box can say this.

---

### GAP 06 — No Open API for Third-Party Integration

**What you build:** Documented public REST API as OpenAPI spec over Odoo JSON-RPC with OAuth2, rate limiting, and webhooks.

**Technical stack:** Next.js API routes as the API gateway layer. Odoo JSON-RPC underneath. Token management and rate limiting in Next.js middleware.

**Sales weapon:** Petpooja is specifically identified in analyst reviews as lacking an open API. Integration partners building on Zomato, Swiggy, or custom loyalty tools are actively looking for an alternative.

---

### GAP 07 — Customer Support Is Universally Terrible

**What you build:** In-app SLA support ticket with countdown timer visible to both owner and support team. Ticket history and CSAT stored in Odoo helpdesk.

**Technical stack:** Odoo helpdesk module + custom Next.js ticket widget with WebSocket timer.

**Sales weapon:** Support quality is the top complaint across GoFrugal, Posist, and Petpooja. Accountability built into the product — a visible countdown — turns support from a liability into a moat.

---

### GAP 08 — Reports Are Data Without Action

**What you build:** Replace report navigation with a Decisions screen. AI generates specific action recommendations from inventory and sales data — not charts, not numbers, specific actions.

**Technical stack:** Odoo inventory + sales aggregation in Next.js. Claude API generates recommendations from structured context. One API call per session open.

**Sales weapon:** Every POS has 80+ reports that owners do not read. Owners who see 'run a weekend discount on X, you have expiring stock' will pay more for this than for any report.

---

## Part 3: The Category-Level Unlock

> **🏆 Your POS Is Also Your Accountant**
> Odoo has a world-class native accounting module. Petpooja, GoFrugal, and Posist all require a Tally integration that breaks, lags, and needs reconciliation. Every rupee through your POS automatically hits the correct accounting journal. GST payable is computed in real time. Month-end close takes 10 minutes.

This is not a feature comparison. This is a category difference. Do not advertise it as 'accounting integration.' Advertise it as:

> ***"Your POS is also your accountant."***

### What This Means in Practice

- Every billing transaction automatically creates the correct Odoo journal entry — no manual accounting entry
- GST payable (CGST + SGST + IGST) computed in real time from each bill — no month-end calculation
- GSTR-1 auto-export in JSON format uploadable directly to the GST portal — no accountant data entry
- Profit and loss statement available inside the POS dashboard — not in a separate accounting app
- Bank reconciliation via Odoo bank statement import — one step, not a week of work
- CA partner dashboard shows all client compliance status in one view — your distribution channel

> **💡 The Retention Hook This Creates**
> Once an SMB owner's 12 months of billing, inventory, and accounting history lives in your system — GST filings done, journals posted, P&L clean — switching to another POS means rebuilding all of that. The data gravity is your retention moat. Switching cost is real and painful.

---

## Part 4: Build Sequence — Priority Matrix

Build based on impact-to-effort ratio. The first 3 features below close deals. The next 3 retain customers. Everything else is expansion.

| Feature | Effort | Demo Impact | Retention |
|---|---|---|---|
| Live Margin Display Per Bill | **Low** | ★★★★★ | ★★★★ |
| Customer CLV Card at Billing | **Low** | ★★★★★ | ★★★★ |
| IRN Failure Recovery Queue | **High** | ★★★★ | ★★★★★ |
| Post-KOT Amendment + Audit | **Medium** | ★★★★ | ★★★★ |
| Cashier Prediction Engine | **Medium** | ★★★★ | ★★★★ |
| Shift Intelligence Dashboard | **Medium** | ★★★ | ★★★★ |
| WhatsApp Menu Update via AI | **Medium** | ★★★★★ | ★★★★ |
| Multi-Screen via Customer QR | **Medium** | ★★★★★ | ★★★ |
| Free-Form Bundle Builder | **Medium** | ★★★ | ★★★ |
| In-App SLA Support Ticket | **Low** | ★★★ | ★★★★★ |
| Read/Write Split Architecture | **High** | ★★★ | ★★★★★ |
| Public REST API on Odoo | **Medium** | ★★★ | ★★★★ |
| Decisions Dashboard (not Reports) | **Medium** | ★★★★ | ★★★★ |
| Supplier Pulse Panel | **Medium** | ★★★ | ★★★ |
| Bill Correction Git Timeline | **Low** | ★★★ | ★★★ |

### Phase 1 — Build This Week (Days 1–14)

- **Live Margin Display:** 2-3 days frontend work on existing Odoo cost data. Every demo will produce the reaction 'why doesn't my current POS show this.'
- **Customer CLV Card:** 2 days. Uses existing `pos.order` history. The churn risk signal requires one SQL query.
- **In-App SLA Support Ticket:** 2 days. Odoo helpdesk already exists. Build the Next.js widget and WebSocket timer.

### Phase 2 — Before First 50 Customers (Days 15–45)

- **IRN Failure Recovery Queue:** Your compliance moat. Build before pitching compliance-anxious customers. 1-2 weeks.
- **WhatsApp Menu Update Agent:** Removes the top Petpooja complaint. High demo impact. 1 week.
- **Decisions Dashboard:** Replace reports with AI recommendations. 1 week once Claude API integration is in place.

### Phase 3 — After 50 Paying Customers (Days 46–90)

- **Read/Write Split Architecture:** Engineering investment that prevents churn at scale.
- **Multi-Screen via Customer QR:** Reduces hardware cost per install. Strong sales argument.
- **Post-KOT Amendment:** Operational need for restaurants. Closes deals where Posist has failed customers.
- **Public REST API:** Partnership magnet. Do after product is stable.

---

## Part 5: Additional Features to Add Later

These are not in the immediate build sequence but represent genuine differentiation opportunities at scale.

### Theft & Loss Prevention Intelligence

- Correlate void patterns, cash variances, and peak hour billing anomalies across shifts
- Generate a weekly 'Loss Risk Score' per cashier — not accusations, pattern signals for owner
- Alert owner when discount percentage on a single bill exceeds threshold without manager approval

### Expiry-Driven Auto-Discounting

- Items with tracked expiry dates in Odoo get automatic discount rules as expiry approaches
- Day-3 before expiry: 10% auto-discount applied at POS. Day-1: 25% auto-discount
- Zero manual intervention. Reduces waste. Pharmacies and grocery stores will specifically want this

### Table Turn-Time Optimisation (Restaurant)

- Track KOT timestamp to bill-close timestamp per table. Build average turn-time per table size
- Alert waiter on POS when a table has exceeded average turn-time by 20%
- Over 30 days, surface which tables are consistently slow — structural issue, not staff issue

### Multi-Location Intelligent Stock Transfer

- When Location A runs low on an SKU and Location B has excess, POS surfaces a transfer suggestion
- One-tap approval triggers an internal stock transfer in Odoo across locations
- GoFrugal and Posist have multi-location but no intelligence layer on transfer timing

### Staff Gamification — Silent Competition

- Invisible to customers but visible to staff: real-time leaderboard of upsell conversions, bills per hour, average bill value
- Weekly winner gets a badge visible on their POS login screen
- This increases cashier motivation without expensive incentive programs

### UPI Autopay for Subscription Billing

- For businesses with subscription customers — milk delivery, tiffin services, water cans — build UPI autopay
- Customer authorises a UPI mandate once. Monthly billing happens without customer action
- Odoo handles the recurring invoice. NACH/UPI mandate via Razorpay API

### Regional Language POS Interface

- Telugu, Tamil, Kannada, Hindi, Marathi interfaces for cashiers who are not comfortable with English
- Product names, categories, and bill labels in regional language
- This is a GTM wedge in Tier 2 and Tier 3 cities where English literacy among staff is low
- No current POS has done this seriously — they offer it as a checkbox, not as a primary interface

---

## Part 6: Non-Negotiables Before First Paid Customer

These are not features. These are table stakes that must exist before any sales conversation.

| | Requirement |
|---|---|
| ✅ | GST e-Invoice (IRN) generation working end-to-end for all three business types |
| ✅ | GSTR-1 JSON export uploadable to GST portal without modification |
| ✅ | Offline billing with sync — minimum 4 hours of offline operation before sync required |
| ✅ | Thermal printer support for the top 5 printers in India (Epson, TVS, Citizen, Star, Xprinter) |
| ✅ | UPI QR code on bill with payment confirmation webhook |
| ✅ | Multi-user with role-based access — cashier vs manager vs owner permissions |
| ✅ | Day-close reconciliation with cash variance entry |
| ✅ | Basic inventory tracking — stock deduction per bill, low stock alert |

---

> ### The Single Most Important Thing to Remember
>
> ***50 customers with zero compliance failures and documented proof***
> *is worth more than 1,000 customers acquired through noise.*
>
> Build the proof. The thousand follows.

---

*Contrivya | Not for distribution*
