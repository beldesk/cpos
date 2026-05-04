# Odoo POS — Complete Feature Gap Audit
### What's covered across Phase 1 / 2 / 3 and what still needs a phase

---

## ✅ Already Covered

| Feature | Odoo Model / Method | Phase |
|---|---|---|
| Authentication | `/web/session/authenticate` | 1 |
| POS Config load | `pos.config` `search_read` | 1 |
| Session detection | `pos.session` `search_read` | 1 |
| Product load | `product.product` `search_read` | 1 |
| POS Categories | `pos.category` `search_read` | 1 |
| Tax map load | `account.tax` `search_read` | 1 |
| Payment methods | `pos.payment.method` | 1 |
| Cart engine | Zustand (frontend) | 1 |
| Order submit | `pos.order` `create_from_ui` | 1 |
| Customer search | `res.partner` `search_read` | 1 |
| Offline queue | Dexie + sync worker | 1 |
| Session open from UI | `pos.config` `open_ui` | 2 |
| Session close from UI | `pos.session` `action_pos_session_closing_control` | 2 |
| Opening cash float | `pos.session` `set_cashbox_pos` | 2 |
| GST summary display | `pos.order.line` aggregation | 2 |
| GSTR-1 export link | `l10n_in.gst.return.period` | 2 |
| User role gates | `res.users` `has_group` | 2 |
| Manager PIN | `res.users` `pos_security_pin` | 2 |
| Product create from POS | `product.product` `create` | 2 |
| Stock display on grid | `stock.quant` | 2 |
| Pricelist per customer | `product.pricelist` `get_products_price` | 2 |
| Shift close dashboard | `pos.session` + `pos.order` aggregation | 2 |
| IRN status display | `account.edi.document` | 2 |
| IRN retry | `account.move` `action_process_edi_web_services` | 2 |
| WhatsApp menu update | WATI + Claude API + `product.product` write | 3 |
| AI Decisions dashboard | Claude API + Odoo aggregation | 3 |
| Supplier pulse panel | `stock.warehouse.orderpoint` + `purchase.order` | 3 |
| Multi-location stock transfer | `stock.picking` `create` + `button_validate` | 3 |
| Customer QR screen | SSE stream + Next.js | 3 |
| Post-KOT amendment | `pos.order.line` write + delta ESC/POS | 3 |
| Cashier prediction engine | Co-occurrence matrix from `pos.order.line` | 3 |
| Expiry-driven discounts | `stock.lot` + `product.pricelist.item` | 3 |
| Public REST API | Next.js gateway over JSON-RPC | 3 |

---

## Post-audit — implemented in cpos (Next.js) since this file

Use this to reconcile the gap list with the current repo. Re-verify in code before a sales or compliance claim.

| Item | Notes |
|------|--------|
| **Fiscal position (IGST / partner)** | `fiscal_position_id` on `pos.order` from customer `property_account_position_id` (+ session/config resolution where applicable) — `lib/fiscal.ts`, `order-builder`, `POST /api/orders` |
| **Hardening (split, refunds, notes, barcode, shift cash)** | Split payments, refund API route, line notes, barcode path, session/shift cash flows are present in the app — confirm each feature flag and Odoo method per install |
| **CLV (non-AI)** | `/api/customers/summary` — order count, lifetime value (`read_group`), last visit, **top SKU** (from `pos.order.line`), **churn** rule (days since last vs 90d / vs 1.5× average gap); `CartPanel` card |
| **Cash rounding** | Odoo `pos.config` + `account.cash.rounding` + env `ODOO_CASH_ROUNDING_PRODUCT_ID`; `placeOrder` + receipt line |
| **Live margin** | `standard_price` from Odoo + line margin in cart |
| **UPI** | `GET /api/pos/upi` (VPA from env) + `POST /api/pos/upi/session` (client ref) + `tr=` in deep link. **`GET /api/pos/upi/payment-status`** (poll) and **`POST /api/pos/upi/webhook`** (optional `POS_UPI_WEBHOOK_SECRET`) so the BFF can mark the session **paid** and the POS can place the order without only manual ack; **`POST /api/pos/upi/confirm`** still logs manual with `clientRef` / `source`. **Not in repo:** bank→Odoo auto-posting of settlement (reconciliation still back office / your PSP→Odoo integration) |
| **Cash tips** | Overpayment on cash: `tip_amount` + `is_tipped` on `pos.order` (Odoo 17), validation `amount_return + tip = amount_paid − amount_total`; receipt shows Tip line |
| **On-account / pay later (customer receivable)** | `res.partner` `credit` + `credit_limit` in `/api/customers/summary`; customer chip + CLV; dedicated checkout flow; block without customer, block if over limit when a positive limit is known; `pos.payment.method` must exist in Odoo (name match + optional `NEXT_PUBLIC_POS_ON_ACCOUNT_NAMES`) |
| **GSTR-1 / GST compliance entry** | `GET /api/compliance/gstr1` resolves a stable Odoo `openUrl` (env: `ODOO_GSTR1_URL` or `ODOO_GSTR1_ACTION_ID` / `ODOO_GSTR1_MENU_ID` + `ODOO_URL`). Settings → **Compliance** tab (managers / accountant / owner / reports) with honest copy; filing stays in Odoo back office. |
| **Product variants (MVP)** | `product_tmpl_id` on `product.product` from Odoo; grid groups by template — one card with **From {price}**, `options` tag, **VariantPickerModal** to pick the correct `product.product`. Filter/search still on variant rows. Full Odoo `product.template` configurator (optional attributes matrix) not in scope. |

**Still open vs blueprint (high level):** IRN IndexedDB queue, a single “one export” artifact from *this* stack (filing and most GST work still run in Odoo — see post-audit GSTR-1 / Compliance), **Odoo native combo POS lines**, **loyalty** at payment, **restaurant** tables/KOT, shift analytics, multi-warehouse from POS, public OpenAPI gateway, PSP→Odoo payment reconciliation, etc. *Items already in the post-audit table, including the variants MVP above, are not repeated here.*

---

## ❌ Not Covered — Genuine Gaps

These are real Odoo POS models and methods that exist natively and were not addressed in any phase.

---

## Hardening-Now Overrides (Phase 1 Reliability Gate)

The following are moved into immediate hardening scope because they directly affect billing correctness and daily counter operations:

1. Split payment UI (`statement_ids` multi-line)
2. Refund/return flow (`pos.order.refund`)
3. Cash in / cash out session operations
4. Order line notes (`pos.order.line.note`)
5. Barcode scanner flow for high-throughput retail

**Status in cpos:** All five are **implemented end-to-end** (see **Post-audit** and **Summary — Phase 4 vs this repo (reconciled)** below). Use this list as a **per-install verification** checklist, not a build backlog.

These are no longer deferred as optional future enhancements.

---

### GAP 1 — Refunds and Returns

**Odoo model:** `pos.order` → method `_generate_pos_order_invoice` + refund flow

**What it does:** Customer returns an item. A negative `pos.order` is created referencing the original, stock is reversed, payment is returned.

**The exact call:**
```ts
// Get original order
// Call refund method — Odoo creates the return order automatically
await callKw(cookie, {
  model: "pos.order",
  method: "refund",
  args: [[originalOrderId]],
  kwargs: {},
});
// Returns a new pos.order with negative quantities
// Then submit that order via create_from_ui with negative amount
```

**Why it matters:** Every shop has returns. Without this, cashiers go to Odoo backend — kills the UX promise.

**Phase:** Phase 1 hardening now (P1)

---

### GAP 2 — Loyalty Programs and Gift Cards

**Odoo model:** `loyalty.program`, `loyalty.card`, `loyalty.reward`

**What Odoo 17 ships:** A unified loyalty engine covering points, free products, discounts, gift cards, and coupon codes — all on `loyalty.program`.

**Load programs for POS:**
```ts
await callKw(cookie, {
  model: "loyalty.program",
  method: "search_read",
  args: [[["pos_ok", "=", true]]],
  kwargs: {
    fields: [
      "id", "name", "program_type",  // "loyalty", "gift_card", "promo_code"
      "trigger", "reward_ids", "rule_ids"
    ],
  },
});
```

**Apply points after order:**
```ts
// Odoo's create_from_ui handles point accrual if you pass coupon_data
// in the order payload — it's a field on pos.order
```

**Why it matters:** Loyalty is a retention tool. Odoo already built the engine. Not surfacing it means the owner either doesn't use it or uses a separate tool.

**Phase:** 4B

---

### GAP 3 — Split Payment (Multiple Methods Per Order)

**Odoo model:** `pos.order` → `statement_ids` (already supports multiple)

**What's missing:** The UI. `statement_ids` accepts an array — Phase 1 only showed one payment method. Split payment means:

```ts
// Customer pays ₹500 cash + ₹320 UPI on a ₹820 bill
statement_ids: [
  [0, 0, { amount: 500, payment_method_id: cashMethodId }],
  [0, 0, { amount: 320, payment_method_id: upiMethodId }],
]
```

**Why it matters:** Every restaurant and retail shop gets split payment requests daily. Missing this forces workarounds.

**Phase:** Phase 1 hardening now (P1)

---

### GAP 4 — Cash In / Cash Out During Session

**Odoo model:** `pos.session` → `cash_box.in` / `cash.box.out` wizards

**What it does:** During an open session, manager adds float or removes cash for petty expenses. Recorded against the session so closing reconciliation stays accurate.

```ts
// Cash In (adding cash to drawer mid-session)
await callKw(cookie, {
  model: "cash.box.in",
  method: "create",
  args: [{
    name: "Cash float top-up",
    amount: 500,
  }],
  kwargs: {},
});

// Then apply to session
await callKw(cookie, {
  model: "cash.box.in",
  method: "run",
  args: [[newId], { pos_session_id: sessionId }],
  kwargs: {},
});
```

**Why it matters:** Without this, any mid-session cash movement is invisible. Closing variance becomes unexplainable.

**Phase:** Phase 1 hardening now (P1)

---

### GAP 5 — Fiscal Position (Inter-State Tax Switching)

**Odoo model:** `account.fiscal.position`

**What it does:** When an order is for an out-of-state customer, Odoo must switch from CGST+SGST to IGST. This is a legal GST requirement, not optional.

```ts
// Load fiscal positions configured for POS
await callKw(cookie, {
  model: "account.fiscal.position",
  method: "search_read",
  args: [[["auto_apply", "=", true]]],
  kwargs: {
    fields: ["id", "name", "tax_ids", "state_ids"],
  },
});

// Apply to order when inter-state customer is detected
// Pass fiscal_position_id in the order payload to create_from_ui
```

**Why it matters:** B2B POS orders for businesses in other states must use IGST. Getting this wrong creates GST mismatches that require amendment filings.

**Phase:** 4B

---

### GAP 6 — Product Variants (Attributes)

**Odoo model:** `product.template` → `attribute_line_ids` → `product.product` (variants)

**What it does:** "Biryani" is a template. "Chicken Biryani — Half" and "Chicken Biryani — Full" are product variants. The customer picks attributes at billing time.

```ts
// Load templates with variants
await callKw(cookie, {
  model: "product.template",
  method: "search_read",
  args: [[["available_in_pos", "=", true]]],
  kwargs: {
    fields: [
      "id", "name", "attribute_line_ids",
      "product_variant_ids", "product_variant_count"
    ],
  },
});

// Load attributes for templates that have variants
await callKw(cookie, {
  model: "product.template.attribute.line",
  method: "read",
  args: [attributeLineIds],
  kwargs: {
    fields: ["attribute_id", "value_ids", "product_template_value_ids"],
  },
});
```

**UI:** When cashier taps "Biryani", show a variant picker modal (Size: Half / Full, Spice: Mild / Hot) → resolve to a specific `product.product` ID before adding to cart.

**Why it matters:** Any shop with size/variant pricing (tea: small/medium/large) cannot function without this.

**Phase:** 4A

---

### GAP 7 — Combo / Bundle Products (Odoo 17 Native)

**Odoo model:** `product.template` → `combo_ids` → `product.combo`

**What it changes:** Odoo 17 ships a native combo system. A "Meal Deal" combo has fixed components, each with optional choices. This is different from pricelist bundle rules.

```ts
// Load combo items for a product
await callKw(cookie, {
  model: "product.combo",
  method: "search_read",
  args: [[["id", "in", comboIds]]],
  kwargs: {
    fields: ["id", "name", "combo_line_ids", "base_price"],
  },
});

// pos.order.line carries the selected combo choices
// Pass combo_parent_uuid and combo_id on the line
```

**Why it matters:** QSR meal deals, thali combos, family packs. The free-form bundle builder from the strategy doc can be replaced by this native system — less engineering, more reliable.

**Phase:** 4B

---

### GAP 8 — Table / Floor Management (Restaurant Mode)

**Odoo model:** `restaurant.floor`, `restaurant.table`

**What it does:** Visual floor plan. Tables have states (free, occupied, reserved). Orders are tied to tables. Multiple orders per table (bar tabs). Transfer order between tables.

```ts
// Load floors and tables
await callKw(cookie, {
  model: "restaurant.floor",
  method: "search_read",
  args: [[["pos_config_ids", "in", [configId]]]],
  kwargs: {
    fields: ["id", "name", "table_ids", "background_color"],
  },
});

await callKw(cookie, {
  model: "restaurant.table",
  method: "search_read",
  args: [[["floor_id", "in", floorIds]]],
  kwargs: {
    fields: [
      "id", "name", "seats", "state",  // state: free | occupied | reserved
      "floor_id", "shape", "position_h", "position_v",
      "width", "height"
    ],
  },
});

// Get current order on a table
await callKw(cookie, {
  model: "pos.order",
  method: "search_read",
  args: [[
    ["table_id", "=", tableId],
    ["state", "=", "draft"],
    ["session_id", "=", sessionId],
  ]],
  kwargs: { fields: ["id", "name", "lines", "amount_total"] },
});
```

**Why it matters:** Any sit-down restaurant cannot run without floor plan. This is a full sub-feature — floor layout UI, table state management, order hold and resume.

**Phase:** 4C (restaurant-specific, not needed for retail)

---

### GAP 9 — Special Instructions / Notes on Order Line

**Odoo model:** `pos.order.line` → field `note`

**What it does:** "No onions", "Extra spicy", "Allergen: nuts". Printed on KOT. Stored on the order line.

```ts
// In buildOdooOrder — add note to each line
lines: cart.map(item => [0, 0, {
  product_id: item.product_id,
  qty: item.qty,
  price_unit: item.price_unit,
  tax_ids: item.taxes_id.map(id => [4, id, 0]),
  note: item.note ?? "",   // ← one field, already exists on the model
}])
```

**UI:** Long-press or swipe on a cart item → note input modal → 2 lines max.

**Why it matters:** Every restaurant needs this. It is literally one field on `pos.order.line`. The only missing piece is the UI.

**Phase:** Phase 1 hardening now (P1)

---

### GAP 10 — Barcode Scanner Integration

**Odoo field:** `product.product.barcode`

**What's missing:** The event listener. Barcode scanners emit keystrokes ending in `Enter`. You need to intercept this at the POS level.

```ts
// lib/barcode/scanner.ts

export function initBarcodeScanner(
  onScan: (barcode: string) => void
) {
  let buffer = "";
  let lastKeyTime = Date.now();

  const handleKey = (e: KeyboardEvent) => {
    const now = Date.now();

    // Scanner sends keys very fast (< 30ms between chars)
    // Human typing is slower — ignore human keystrokes
    if (now - lastKeyTime > 100) buffer = "";

    lastKeyTime = now;

    if (e.key === "Enter" && buffer.length > 3) {
      onScan(buffer);
      buffer = "";
      e.preventDefault();
    } else if (e.key.length === 1) {
      buffer += e.key;
    }
  };

  window.addEventListener("keydown", handleKey);
  return () => window.removeEventListener("keydown", handleKey);
}

// In POS page
useEffect(() => {
  return initBarcodeScanner(async (barcode) => {
    const product = products.find(p => p.barcode === barcode);
    if (product) addItem(product);
    else toast.error(`Barcode not found: ${barcode}`);
  });
}, [products]);
```

**Why it matters:** Any retail shop with a scanner is unusable without this. High volume grocery stores scan every item.

**Phase:** Phase 1 hardening now (P1)

---

### GAP 11 — Cash Rounding

**Odoo model:** `account.cash.rounding`

**What it does:** Final bill amount rounded to nearest ₹1 or ₹5 (cash transactions only). Odoo has a full rounding model — you pass `rounding_method` in the order payload.

```ts
// Get cash rounding config from pos.config
// Field: cash_rounding, rounding_method

// Apply in cart totals display
export function applyCashRounding(total: number, increment: number): number {
  return Math.round(total / increment) * increment;
}
// ₹ 318.50 → ₹ 320.00 (nearest ₹5)

// Pass in order payload
{
  amount_total: roundedTotal,
  amount_paid: roundedTotal,
  // Odoo creates a rounding line automatically if pos.config has cash_rounding set
}
```

**Why it matters:** Indian retail standard — ₹1 rounding for cash. Without it, cashiers deal with ₹0.50 change problems.

**Phase:** 4A

---

### GAP 12 — Customer Account (Pay Later / Credit)

**Odoo model:** `pos.payment.method` with `type = "pay_later"` + `res.partner` credit limit

**What it does:** Regular customers run a tab. The order is completed but payment is deferred. Odoo creates an outstanding receivable on the partner account.

```ts
// "Pay Later" is a payment method type in Odoo
// Filter it from pos.payment.method where type === "pay_later"

// In order payload — use the pay_later method ID
statement_ids: [[0, 0, {
  amount: total,
  payment_method_id: payLaterMethodId,  // this creates a receivable
}]]

// Check customer outstanding balance
await callKw(cookie, {
  model: "res.partner",
  method: "read",
  args: [[partnerId]],
  kwargs: {
    fields: ["credit", "credit_limit"],  // credit = outstanding amount
  },
});
```

**Why it matters:** Kiranas, canteens, and B2B shops run customer credit daily. This is a daily workflow, not an edge case.

**Phase:** 4B

---

### GAP 13 — Tip Handling

**Odoo model:** `pos.payment` → tip stored as overpayment, or via `account.journal` tip account

**What it does:** Customer pays ₹500 on a ₹470 bill. ₹30 goes to tip — a separate accounting entry, not just change.

```ts
// In order payload — amount_paid > amount_total
{
  amount_total: 470,
  amount_paid: 500,
  amount_return: 0,   // ← not returned, it's a tip
  tip_amount: 30,     // pos.order field in Odoo 17
  statement_ids: [[0, 0, {
    amount: 500,
    payment_method_id: cashMethodId,
  }]],
}
```

**Why it matters:** Hotels, cafés, fine dining. Tip is a separate accounting head — cannot just treat it as return.

**Phase:** 4B (restaurant-specific)

---

### GAP 14 — Preparation Status / Kitchen Display

**Odoo model:** `pos.order` → field `last_order_preparation_change` + `pos.preparation.display`

**What it does:** Odoo 17 ships a native kitchen display system. Orders appear on a screen in the kitchen. Staff mark items as preparing → done. POS cashier sees status update.

```ts
// Get preparation display config
await callKw(cookie, {
  model: "pos.preparation.display",
  method: "search_read",
  args: [[["pos_config_ids", "in", [configId]]]],
  kwargs: {
    fields: ["id", "name", "stage_ids"],
  },
});

// Order lines carry preparation state — expose via SSE to kitchen screen
```

**Why it matters:** Without this, kitchen staff use paper tickets and verbal communication. Any multi-station kitchen needs this.

**Phase:** 4C (restaurant-specific)

---

### GAP 15 — Self-Order / Kiosk Mode

**Odoo model:** Odoo 17 ships `pos.self.order.config` — a customer-facing self-order page

**What it does:** Customer scans QR at table → views menu → places order directly → order appears in POS. No cashier involvement.

**Approach in your stack:** This is a separate Next.js page (`/menu/:tableId`) similar to the customer QR screen (Phase 3 Feature 5) but with full ordering capability.

```ts
// /menu/:tableId page
// Customer browses products, adds to cart
// On confirm → POST /api/pos/orders with table_id
// Order appears in POS kitchen display
```

**Why it matters:** High-volume casual dining. Reduces cashier load significantly. Also works as a QR menu for hotels.

**Phase:** 4C

---

### GAP 16 — HR Employee / Cashier Login (Multiple Cashiers, One Session)

**Odoo model:** `hr.employee` → field `pos_security_pin`

**What it does:** One session, multiple cashiers. Each cashier logs in with a PIN at shift start. Orders track which employee created them. Manager can see per-cashier performance.

```ts
// Load POS employees
await callKw(cookie, {
  model: "hr.employee",
  method: "search_read",
  args: [[["company_id", "=", companyId]]],
  kwargs: {
    fields: ["id", "name", "pos_security_pin", "job_title"],
  },
});

// Validate PIN at login screen
const employee = employees.find(
  e => e.pos_security_pin === enteredPin
);

// Pass employee_id on pos.order
{
  ...orderData,
  employee_id: currentEmployee.id,
}
```

**Why it matters:** Any shop with shift rotation needs per-cashier accountability. Also enables the theft detection feature from the strategy doc.

**Phase:** 4A

**Status in cpos (end-to-end):** **Implemented** — `GET` / `POST /api/pos/cashiers` loads `hr.employee` (when `module_pos_hr` and employees are linked on the open session’s `pos.config`) or `res.users` with `pos_security_pin`, verifies the PIN (hashed or plain, depending on Odoo), the `/app/login` gate arms the session, and `order-builder` sends `employee_id` / `user_id` on `pos.order` (`ManagerPinModal` for other gated actions). *Per-install re-verify:* employees assigned to the register, `basic_employee_ids` / `advanced_employee_ids` or user PINs, and matching Odoo version.

---

## Summary — Phase 4 vs this repo (reconciled)

> The **Post-audit — implemented in cpos** table at the top of this file is the source of truth. The matrix below maps each roadmap gap to **E2E in cpos** = shipped in the Next.js POS + BFF and calling Odoo JSON-RPC. **Residual** means your database still needs the right modules, open session, payment methods, and env (not an automatic “app gap”).

| Gap | E2E in cpos | Residual (verify per install) |
|-----|-------------|------------------------------|
| Refunds / returns | **Yes** | `POST /api/orders/refund`, Orders page; `pos.order` must be refundable in Odoo |
| Split payment | **Yes** | `SplitPayment` + `statement_ids` in order payload |
| Order line notes | **Yes** | `customer_note` on lines, `CartPanel` UI |
| Barcode | **Yes** | Scanner path in `Header` + `product.product.barcode` in catalog |
| Cash in / out | **Yes** | `POST /api/session` with `cash_in_out`, shift / manager flow |
| Cashier: HR + user PIN | **Yes** | `api/pos/cashiers` + `login` + `order-builder` |
| Cash rounding | **Yes** | `api/pos/cash-rounding` + `ODOO_CASH_ROUNDING_PRODUCT_ID` + Odoo `account.cash.rounding` |
| Fiscal position (IGST) | **Yes** | `fiscal.ts` + `order-builder` (see post-audit) |
| On-account / pay later | **Yes** | `NEXT_PUBLIC_POS_ON_ACCOUNT_NAMES` + customer summary (see post-audit) |
| Tips | **Yes** | Overpayment on cash, `tip_amount` / `is_tipped` (see post-audit) |
| UPI, GSTR-1 entry, live margin, CLV | **Yes** (operational) | UPI: full bank settlement still in Odoo/ops; GSTR-1: opens back office; margin/CLV: read-only in UI |
| **Product variants (picker)** | **Yes (MVP)** | Group by `product_tmpl_id`; one card, modal lists variants. Advanced template matrix UI not built |
| **Loyalty / gift cards** | **No** | `loyalty.program` not in checkout path |
| **Combos (Odoo 17 native)** | **No** | |
| **Table / floor, kitchen, self-order** | **No** (Phase 4C) | GAP 12–15 in this file |

---

## Phase 4 build sequence — original plan vs this repo

The numbered work below was the **intended** build order and effort. **As of the post-audit block**, most **4A** items and several **4B** items are **already implemented in this monorepo**. Rows marked **Not done** are the actual remaining backlog (variants, loyalty, combos, 4C restaurant). *(Original 30 min / 1 day estimates are historical only.)*

### Phase 4A — Core daily operations

| # | Item | Status in this repo |
|---|------|---------------------|
| 1 | Barcode | **Done** — `Header` + catalog |
| 2 | Line notes | **Done** — `CartPanel` + payload |
| 3 | Split payment | **Done** — `SplitPayment` + `placeOrder` + `order-builder` |
| 4 | Cash in / out | **Done** — `api/session` + shift UI |
| 5 | Refunds | **Done** — `api/orders/refund` + Orders UI |
| 6 | Cashier PIN (HR + user) | **Done** — `api/pos/cashiers` + `app/login` + `order-builder` |
| 7 | Cash rounding | **Done** — `lib/cart-cash-rounding` + `placeOrder` (cash) |

### Phase 4B — Business model completeness

| # | Item | Status in this repo |
|---|------|---------------------|
| 8 | Product variants | **MVP done** — template grouping + `VariantPickerModal`; full attribute matrix = future |
| 9 | Fiscal position | **Done** — post-audit + `fiscal.ts` |
| 10 | Loyalty | **Not done** |
| 11 | On-account | **Done** — post-audit |
| 12 | Tips | **Done** — post-audit + cash numpad |

### Phase 4C — Restaurant

| # | Item | Status in this repo |
|---|------|---------------------|
| 13 | Table / floor | **Not done** |
| 14 | Kitchen display | **Not done** |
| 15 | Self-order / kiosk | **Not done** |

---

## Final coverage (revised)

```
Phase 1  →  Core billing loop
Phase 2  →  Sessions, roles, reports, IRN (IRN **offline queue** may still be open — see blueprint)
Phase 3  →  Integrations, AI, WhatsApp (as enabled)
Phase 4A  →  **Covered in cpos** for core store operations (see matrix above) — re-verify on each customer Odoo
Phase 4B  →  **Partial** — fiscal, on-account, tips, rounding, margin, GSTR-1 link, UPI: **done**; **variants, loyalty, combos:** not done
Phase 4C  →  **Not in this app** — use native Odoo restaurant or a future build (see GAP 12–15)
```

**Scope honesty:** The stack is a **BFF + POS UI**; Odoo is still the system of record. Filing, deep accounting, and some native modules (full restaurant, full loyalty) may **intentionally** stay in **Odoo back office**. The previous claim that after Phase 4C *“nothing is left in the Odoo backend that a cashier or manager needs to touch”* is **aspirational** and is **retracted**; use the post-audit table and the **Summary — Phase 4 vs this repo** matrix for sales and compliance language.

---

*Contrivya | POS Gap Audit | April 2026*
