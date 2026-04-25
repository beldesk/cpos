# Odoo POS — Phase 2 Blueprint
### Everything deferred from Phase 1 — now built properly using native Odoo

> **Prerequisite:** Phase 1 is stable in production. Orders confirm, offline queue syncs, receipts render.
> Phase 2 unlocks the features that were deliberately skipped — each one still using only Odoo's native models and methods.

---

## What Phase 2 Unlocks

| Phase 1 Deferred | Phase 2 Builds It |
|---|---|
| Session open/close from UI | `pos.config → open_session_wizard`, `pos.session → action_pos_session_closing_control` |
| GST / GSTR-1 reports | `account.move` + `l10n_in` fields natively |
| User role management | `res.users`, `pos.config` access groups |
| Product creation from POS | `product.product → create()` |
| Inventory display at counter | `stock.quant` on-hand qty |
| Multi-pricelist | `product.pricelist → get_products_price()` |
| Shift close dashboard | `pos.session` totals + `pos.order` aggregation |
| IRN / e-Invoice | `account.edi.document` + `l10n_in_edi` |

---

## Feature 1 — Session Open / Close from UI

### Why it was skipped in Phase 1
Opening a session wrong (wrong cash count, wrong config) corrupts the accounting period. Phase 1 used the Odoo backend for this safely. Phase 2 builds the UI with the exact same validation Odoo enforces.

---

### 1A — Open Session

```
Model:  pos.config
Method: open_ui
Args:   []   ← called on the config record directly
```

```ts
// lib/odoo/session.ts

export async function openPOSSession(cookie: string, configId: number) {
  // This is equivalent to clicking "Open" in Odoo POS backend
  // Odoo creates pos.session, sets state = "opening_control"
  // Then sets state = "opened" after cash count
  const result = await callKw(cookie, {
    model: "pos.config",
    method: "open_ui",
    args: [[configId]],
    kwargs: {},
  });

  // result contains the new session ID
  return result;
}
```

**Opening control — cash float entry:**

Before calling `open_ui`, your UI must collect the opening cash float from the cashier. Pass it via `set_cashbox_pos`:

```ts
export async function setOpeningCash(
  cookie: string,
  sessionId: number,
  amount: number
) {
  // Sets the opening balance on the cash journal
  return callKw(cookie, {
    model: "pos.session",
    method: "set_cashbox_pos",
    args: [[sessionId], amount, "Opening"],
    kwargs: {},
  });
}
```

**UI flow:**
```
Cashier opens app
  → Check getActiveSession() → no open session
  → Show "Start Shift" screen
  → Cashier counts cash → enters float amount
  → Call openPOSSession(configId)
  → Call setOpeningCash(sessionId, float)
  → Redirect to POS billing screen
```

---

### 1B — Close Session

Closing a session in Odoo is a 3-step process. Your UI must follow this exactly:

```
Step 1: Get session totals (what Odoo expects)
Step 2: Cashier enters actual cash in drawer
Step 3: Confirm close → Odoo posts journal entries
```

**Step 1 — Get closing summary:**

```ts
export async function getSessionClosingSummary(
  cookie: string,
  sessionId: number
) {
  // Returns expected cash, card totals, payment breakdown
  return callKw(cookie, {
    model: "pos.session",
    method: "get_closing_control_data",
    args: [[sessionId]],
    kwargs: {},
  });
}
```

Response gives you:
```json
{
  "cash_in_count": 15200.00,
  "cash_out_count": 0,
  "cash_real_transaction": 15200.00,
  "default_cash_details": {
    "amount": 15200.00
  },
  "non_cash_payment_method_ids": [...]
}
```

**Step 2 — Cashier enters actual cash:**

Show this UI — difference between expected and actual:
```ts
const variance = actualCash - summary.default_cash_details.amount;
// Show: Expected ₹15,200 | Counted ₹15,150 | Variance -₹50
```

**Step 3 — Confirm close:**

```ts
export async function closePOSSession(
  cookie: string,
  sessionId: number,
  actualCash: number
) {
  // First record the closing cash count
  await callKw(cookie, {
    model: "pos.session",
    method: "set_cashbox_pos",
    args: [[sessionId], actualCash, "Closing"],
    kwargs: {},
  });

  // Then close — Odoo posts all journal entries
  return callKw(cookie, {
    model: "pos.session",
    method: "action_pos_session_closing_control",
    args: [[sessionId]],
    kwargs: {},
  });
}
```

> After `action_pos_session_closing_control` succeeds, `pos.session.state` becomes `"closed"`. Redirect cashier to session summary screen.

---

### Session State Machine

Odoo enforces this — your UI must mirror it:

```
new_session
    ↓  open_ui()
opening_control
    ↓  set_cashbox_pos() + confirm
opened                ← Phase 1 started here
    ↓  action_pos_session_closing_control()
closing_control
    ↓  confirm close
closed
```

---

## Feature 2 — GST / GSTR-1 Reports (Native Odoo)

### The correct approach
Odoo's `l10n_in` module (India localisation — installed by default on Indian instances) already computes GSTR-1, GSTR-3B, and HSN summary. You do not compute GST. You surface what Odoo has computed.

---

### 2A — Get Tax Summary for a Session

```
Model:  pos.order
Method: search_read
Domain: [["session_id", "=", SESSION_ID]]
Fields: [
  "id", "name", "amount_total", "amount_tax",
  "lines", "date_order", "partner_id"
]
```

Then per order, read `pos.order.line` for HSN/tax breakdown:

```ts
export async function getSessionOrderLines(
  cookie: string,
  sessionId: number
) {
  return callKw(cookie, {
    model: "pos.order.line",
    method: "search_read",
    args: [[["order_id.session_id", "=", sessionId]]],
    kwargs: {
      fields: [
        "id", "product_id", "qty", "price_unit",
        "price_subtotal", "price_subtotal_incl",
        "tax_ids", "order_id"
      ],
    },
  });
}
```

---

### 2B — GST Report Display (Your UI)

Group lines by `tax_ids` to produce the GST summary your cashier/owner sees:

```ts
// lib/reports/gst-summary.ts

interface TaxLine {
  taxable: number;
  cgst: number;
  sgst: number;
  igst: number;
  total: number;
}

export function buildGSTSummary(
  lines: POSOrderLine[],
  taxMap: Record<number, Tax>
): Record<string, TaxLine> {
  const summary: Record<string, TaxLine> = {};

  for (const line of lines) {
    for (const taxId of line.tax_ids) {
      const tax = taxMap[taxId];
      if (!tax) continue;

      const rate = `${tax.amount}%`;
      if (!summary[rate]) {
        summary[rate] = { taxable: 0, cgst: 0, sgst: 0, igst: 0, total: 0 };
      }

      const taxable = line.price_subtotal;
      const taxAmt = line.price_subtotal_incl - line.price_subtotal;

      summary[rate].taxable += taxable;

      // Odoo l10n_in names taxes as "CGST X%" / "SGST X%" / "IGST X%"
      if (tax.name.startsWith("CGST")) summary[rate].cgst += taxAmt;
      else if (tax.name.startsWith("SGST")) summary[rate].sgst += taxAmt;
      else if (tax.name.startsWith("IGST")) summary[rate].igst += taxAmt;

      summary[rate].total += taxAmt;
    }
  }

  return summary;
}
```

---

### 2C — GSTR-1 Export (Odoo Already Has This)

Do not build a GSTR-1 generator. Odoo's `l10n_in` module generates it. Surface the download link:

```ts
export async function triggerGSTR1Export(
  cookie: string,
  companyId: number,
  dateFrom: string,  // "2026-04-01"
  dateTo: string     // "2026-04-30"
) {
  // Odoo's built-in l10n_in wizard
  return callKw(cookie, {
    model: "l10n_in.gst.return.period",
    method: "create",
    args: [{
      company_id: companyId,
      periodicity: "monthly",
      year: "2026",
      month: "04",
    }],
    kwargs: {},
  });
}
```

> For the POS owner dashboard, the simplest approach: link to `/odoo/accounting/l10n-in-reports` for full GSTR filing. Your frontend handles session-level summaries. Odoo handles the government return.

---

## Feature 3 — User Role Management

### Odoo's POS Access Rights (Use These — Don't Reinvent)

Odoo ships with two POS roles out of the box:

| Role | Odoo Group | What They Can Do |
|---|---|---|
| Cashier | `point_of_sale.group_pos_user` | Billing only |
| POS Manager | `point_of_sale.group_pos_manager` | Billing + session + reports |
| Accountant | `account.group_account_user` | Reports + GSTR only |

---

### 3A — Load Current User's Roles

```ts
export async function getCurrentUserGroups(cookie: string) {
  return callKw(cookie, {
    model: "res.users",
    method: "read",
    args: [["self"]],   // "self" = current authenticated user
    kwargs: {
      fields: ["id", "name", "groups_id", "login"],
    },
  });
}
```

Then check groups:

```ts
const POS_MANAGER_GROUP = "point_of_sale.group_pos_manager";

export async function isPOSManager(cookie: string): Promise<boolean> {
  return callKw(cookie, {
    model: "res.users",
    method: "has_group",
    args: [POS_MANAGER_GROUP],
    kwargs: {},
  });
}
```

---

### 3B — Gate UI Features by Role

```ts
// hooks/useUserRole.ts
import { useQuery } from "@tanstack/react-query";

export function useIsPOSManager() {
  return useQuery({
    queryKey: ["user-role"],
    queryFn: () =>
      fetch("/api/pos/user/is-manager").then(r => r.json()),
    staleTime: Infinity,  // Role doesn't change mid-session
  });
}
```

```tsx
// In your UI
const { data: isManager } = useIsPOSManager();

{isManager && (
  <Button onClick={() => openCloseSessionModal()}>
    Close Shift
  </Button>
)}

{isManager && (
  <NavItem href="/reports">Reports</NavItem>
)}
```

**What cashiers cannot see (hide via role check):**
- Close session button
- Cash variance entry
- GST summary report
- Product cost / margin
- Void order (require manager PIN — see below)

---

### 3C — Manager PIN for Void / Discount Override

Odoo has `pos.config.restrict_price_control` — enable it and price changes require manager login. Surface this in your UI:

```ts
export async function verifyManagerPIN(
  cookie: string,
  pin: string
): Promise<boolean> {
  // Odoo stores POS PIN on res.users.pos_security_pin
  const users = await callKw(cookie, {
    model: "res.users",
    method: "search_read",
    args: [[
      ["groups_id.full_name", "ilike", "POS Manager"],
      ["pos_security_pin", "=", pin],
    ]],
    kwargs: { fields: ["id", "name"], limit: 1 },
  });

  return users.length > 0;
}
```

---

## Feature 4 — Product Creation from POS

### When a cashier needs to add a new item mid-shift

```
Model:  product.product
Method: create
```

**Minimum required fields for a POS-visible product:**

```ts
export async function createPOSProduct(
  cookie: string,
  product: {
    name: string;
    list_price: number;
    taxes_id: number[];        // array of account.tax IDs
    pos_categ_id: number;      // pos.category ID
    available_in_pos: boolean; // must be true
    uom_id: number;            // unit of measure — get from uom.uom
  }
) {
  const productId = await callKw(cookie, {
    model: "product.product",
    method: "create",
    args: [{
      name: product.name,
      list_price: product.list_price,
      taxes_id: product.taxes_id.map(id => [4, id, 0]),  // m2m link command
      pos_categ_id: product.pos_categ_id,
      available_in_pos: true,
      sale_ok: true,
      type: "consu",       // "consu" = consumable (no stock tracking) for Phase 2
      uom_id: product.uom_id,
      uom_po_id: product.uom_id,
    }],
    kwargs: {},
  });

  return productId;
}
```

> After creation, call `loadProducts()` again or push the new product directly into Zustand store — no full page reload needed.

**UI — Quick Add Product Modal (fields only a cashier needs):**

```
Product Name        [text input]
Selling Price       [number input]  ← ₹
Category            [dropdown ← pos.category list]
GST Rate            [dropdown ← 0%, 5%, 12%, 18%, 28%]
                         ↑ map to correct account.tax IDs
[Save & Add to Cart]
```

Do not expose `cost price`, `internal reference`, `accounting account` — those are for Odoo backend.

---

## Feature 5 — Inventory Display at Counter

### Show on-hand stock next to product (for cashier awareness)

```
Model:  stock.quant
Method: search_read
Domain: [
  ["product_id", "in", PRODUCT_IDS],
  ["location_id.usage", "=", "internal"]
]
Fields: ["product_id", "quantity", "reserved_quantity", "location_id"]
```

```ts
export async function getStockLevels(
  cookie: string,
  productIds: number[]
) {
  const quants = await callKw(cookie, {
    model: "stock.quant",
    method: "search_read",
    args: [[
      ["product_id", "in", productIds],
      ["location_id.usage", "=", "internal"],
    ]],
    kwargs: {
      fields: ["product_id", "quantity", "reserved_quantity"],
    },
  });

  // Build map: productId → available qty
  const stockMap: Record<number, number> = {};
  for (const q of quants) {
    const pid = q.product_id[0];
    const available = q.quantity - q.reserved_quantity;
    stockMap[pid] = (stockMap[pid] ?? 0) + available;
  }

  return stockMap;
}
```

**Display logic on `ProductCard`:**

```tsx
const stock = stockMap[product.id] ?? null;

<ProductCard>
  <ProductName>{product.name}</ProductName>
  <ProductPrice>₹{product.list_price}</ProductPrice>
  {stock !== null && (
    <StockBadge variant={stock < 5 ? "low" : "ok"}>
      {stock < 1 ? "Out of stock" : `${stock} left`}
    </StockBadge>
  )}
</ProductCard>
```

> Refresh stock map every 60 seconds via `setInterval` or on cart change — not per keystroke.

---

## Feature 6 — Multi-Pricelist

### When different customer types get different prices

Odoo pricelists live on `product.pricelist`. Your `pos.config` has a `pricelist_id` (default) and optionally `available_pricelist_ids` (all allowed).

---

### 6A — Load Available Pricelists

```ts
export async function loadPricelists(
  cookie: string,
  configId: number
) {
  const [config] = await callKw(cookie, {
    model: "pos.config",
    method: "read",
    args: [[configId]],
    kwargs: {
      fields: ["pricelist_id", "available_pricelist_ids"],
    },
  });

  const pricelists = await callKw(cookie, {
    model: "product.pricelist",
    method: "read",
    args: [config.available_pricelist_ids],
    kwargs: {
      fields: ["id", "name", "currency_id", "discount_policy"],
    },
  });

  return { default: config.pricelist_id, all: pricelists };
}
```

---

### 6B — Get Price for a Pricelist

```
Model:  product.pricelist
Method: get_products_price
Args:   [pricelist_id, products_data, date]
```

```ts
export async function getPricelistPrices(
  cookie: string,
  pricelistId: number,
  products: { id: number; uom_id: number }[]
) {
  // Returns { product_id: price } map
  return callKw(cookie, {
    model: "product.pricelist",
    method: "get_products_price",
    args: [
      [pricelistId],
      products.map(p => ({
        id: p.id,
        uom_id: p.uom_id,
        price: 0,   // placeholder
      })),
      new Date().toISOString().split("T")[0],  // today's date
    ],
    kwargs: {},
  });
}
```

**Store active pricelist in Zustand, recompute prices on change:**

```ts
// cartStore.ts — add pricelist
pricelistId: number | null;
setPricelist: (id: number) => void;
```

```tsx
// When customer is attached:
const partner = await getCustomer(partnerId);
// Partners can have a default pricelist on their record
if (partner.property_product_pricelist?.[0]) {
  setPricelist(partner.property_product_pricelist[0]);
}
```

---

## Feature 7 — Shift Close Dashboard

### What the manager sees when closing shift (built from Odoo data)

```ts
export async function getShiftSummary(
  cookie: string,
  sessionId: number
) {
  // Orders in this session
  const orders = await callKw(cookie, {
    model: "pos.order",
    method: "search_read",
    args: [[["session_id", "=", sessionId]]],
    kwargs: {
      fields: [
        "id", "name", "amount_total", "amount_tax",
        "amount_paid", "date_order", "state",
        "payment_ids"
      ],
    },
  });

  // Payment breakdown per method
  const payments = await callKw(cookie, {
    model: "pos.payment",
    method: "search_read",
    args: [[["session_id", "=", sessionId]]],
    kwargs: {
      fields: ["amount", "payment_method_id", "pos_order_id"],
    },
  });

  return buildShiftReport(orders, payments);
}

function buildShiftReport(orders: POSOrder[], payments: POSPayment[]) {
  const totalOrders = orders.length;
  const totalRevenue = orders.reduce((s, o) => s + o.amount_total, 0);
  const totalTax = orders.reduce((s, o) => s + o.amount_tax, 0);

  // Group by payment method
  const byMethod: Record<string, number> = {};
  for (const p of payments) {
    const method = p.payment_method_id[1]; // [id, name]
    byMethod[method] = (byMethod[method] ?? 0) + p.amount;
  }

  // Hourly breakdown
  const byHour: Record<number, number> = {};
  for (const o of orders) {
    const hour = new Date(o.date_order).getHours();
    byHour[hour] = (byHour[hour] ?? 0) + o.amount_total;
  }

  return {
    totalOrders,
    totalRevenue,
    totalTax,
    netRevenue: totalRevenue - totalTax,
    byPaymentMethod: byMethod,
    byHour,
    voidedOrders: orders.filter(o => o.state === "cancel").length,
  };
}
```

**Dashboard UI — shown at shift close:**

```
┌─────────────────────────────────────┐
│  Shift Summary — April 25, 2026     │
├─────────────────────────────────────┤
│  Total Orders       87              │
│  Gross Revenue      ₹42,350         │
│  GST Collected      ₹6,451          │
│  Net Revenue        ₹35,899         │
├─────────────────────────────────────┤
│  Cash               ₹18,200         │
│  UPI                ₹22,350         │
│  Card               ₹1,800          │
├─────────────────────────────────────┤
│  Peak Hour          1 PM (₹8,400)   │
│  Voided Orders      2               │
└─────────────────────────────────────┘
  [Enter Cash Count]  [Close Shift]
```

---

## Feature 8 — IRN / e-Invoice (GST Compliance)

### Odoo's `l10n_in_edi` handles IRN generation — you surface status

**How it works in Odoo:**
1. `pos.order` with `to_invoice: true` creates an `account.move` (invoice)
2. Odoo's EDI module sends the invoice to NIC portal
3. IRN + QR code come back and are stored on `account.move`

---

### 8A — Submit Order Requiring IRN

```ts
// In buildOdooOrder() — set to_invoice: true
const order = buildOdooOrder({
  ...params,
  to_invoice: true,    // ← this triggers invoice + IRN flow
});
```

---

### 8B — Check IRN Status

```ts
export async function getIRNStatus(
  cookie: string,
  orderId: number
) {
  // Get the invoice linked to this POS order
  const [order] = await callKw(cookie, {
    model: "pos.order",
    method: "read",
    args: [[orderId]],
    kwargs: { fields: ["account_move"] },
  });

  if (!order.account_move) return { status: "no_invoice" };

  // Get EDI document on the invoice
  const ediDocs = await callKw(cookie, {
    model: "account.edi.document",
    method: "search_read",
    args: [[["move_id", "=", order.account_move[0]]]],
    kwargs: {
      fields: ["state", "error", "edi_format_id"],
    },
  });

  return {
    invoiceId: order.account_move[0],
    ediStatus: ediDocs[0]?.state ?? "not_sent",  // "sent" | "to_send" | "cancelled"
    error: ediDocs[0]?.error ?? null,
  };
}
```

---

### 8C — IRN Status Display

```tsx
// Receipt screen — show IRN badge
const { ediStatus } = await getIRNStatus(orderId);

{ediStatus === "sent"    && <Badge color="green">✓ IRN Generated</Badge>}
{ediStatus === "to_send" && <Badge color="amber">⏳ IRN Pending</Badge>}
{ediStatus === "error"   && <Badge color="red">✗ IRN Failed — Retry</Badge>}
```

**Retry failed IRN:**

```ts
export async function retryIRN(cookie: string, invoiceId: number) {
  // Triggers Odoo to re-send to NIC portal
  return callKw(cookie, {
    model: "account.move",
    method: "action_process_edi_web_services",
    args: [[invoiceId]],
    kwargs: {},
  });
}
```

---

## New API Routes Added in Phase 2

```
POST  /api/pos/session/open         ← openPOSSession + setOpeningCash
POST  /api/pos/session/close        ← closePOSSession
GET   /api/pos/session/summary      ← getShiftSummary
GET   /api/pos/user/is-manager      ← isPOSManager
POST  /api/pos/user/verify-pin      ← verifyManagerPIN
GET   /api/pos/stock                ← getStockLevels
GET   /api/pos/pricelists           ← loadPricelists
GET   /api/pos/reports/gst          ← getSessionOrderLines → buildGSTSummary
POST  /api/pos/products             ← createPOSProduct
GET   /api/pos/irn/:orderId         ← getIRNStatus
POST  /api/pos/irn/:orderId/retry   ← retryIRN
```

---

## Updated UI Component Tree (Phase 1 + Phase 2)

```
POSPage
  ├── SessionGuard                  ← NEW: handles open/close flow
  │     ├── OpenShiftScreen         ← NEW: cash float entry
  │     └── CloseShiftScreen        ← NEW: cash count + shift summary
  ├── CategoryBar
  ├── ProductGrid
  │     └── ProductCard             ← UPDATED: stock badge added
  ├── CartPanel
  │     ├── CartItem
  │     ├── CustomerSearch          ← UPDATED: auto-applies pricelist
  │     ├── PricelistSelector       ← NEW: dropdown if multiple pricelists
  │     └── CartTotals
  ├── PaymentModal
  └── ManagerActions                ← NEW: gated by isPOSManager()
        ├── VoidOrderModal          ← NEW: requires manager PIN
        ├── QuickAddProductModal    ← NEW: createPOSProduct()
        └── ReportsDrawer           ← NEW: GST summary + shift report
```

---

## Phase 2 Done = This Works

```
✅ Cashier opens and closes shift from POS UI with cash float entry
✅ Closing screen shows revenue, tax, and payment method breakdown
✅ Manager PIN required for void and discount override
✅ Cashier/Manager role gates features without separate login
✅ Products created from POS appear instantly on product grid
✅ Stock levels show on product cards, refresh every 60 seconds
✅ Customer pricelist applied automatically on customer selection
✅ GST summary (CGST / SGST / IGST) viewable per session
✅ IRN status shown on receipt — retry available from UI
✅ Voided orders counted in shift summary
```

---

## Things to NOT Build in Phase 2

| Temptation | Why to Skip |
|---|---|
| Custom IRN queue with IndexedDB | `l10n_in_edi` already retries — just surface its state |
| Your own GSTR-1 JSON builder | Odoo generates it — link to Odoo's accounting module |
| User creation from POS | Users are an admin operation — Odoo backend only |
| Multi-location stock transfer | Phase 3 — needs `stock.picking` workflow |
| Reorder / purchase from POS | Phase 3 — Supplier Pulse Panel |
| Cashier gamification | Phase 3 — after core operations are stable |
| WhatsApp menu updates | Phase 3 — external integration layer |
| AI-driven decisions dashboard | Phase 3 — needs historical data baseline first |

---

*Contrivya | Phase 2 Frontend Blueprint | April 2026*
