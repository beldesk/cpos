# Odoo POS — Phase 1 Frontend Blueprint
### Next.js wrapper using **only what Odoo already gives you**

> **Rule for this phase:** If Odoo doesn't have the field/model/method natively, it doesn't exist yet.
> No custom modules. No Python. No extra infrastructure. Just JSON-RPC to Odoo POS.

---

## What Odoo POS Already Owns (Your Free Backend)

Before writing a single line of Next.js, understand what Odoo's POS module ships with out of the box:

| Odoo Already Has | Model | You Get For Free |
|---|---|---|
| POS Configuration | `pos.config` | Terminal settings, tax regime, rounding |
| Session Management | `pos.session` | Open/close session, cash register state |
| Products for POS | `product.product` | Price, tax, image, barcode |
| POS Categories | `pos.category` | Category tree for your product grid |
| Tax Engine | `account.tax` | GST CGST/SGST/IGST, price-include/exclude |
| Payment Methods | `pos.payment.method` | Cash, UPI, card — already configured |
| Order Creation | `pos.order` | Full order with lines, taxes, payments |
| Customer Lookup | `res.partner` | Phone, name, loyalty points |
| Receipt Data | `pos.order` | All receipt fields already in the order |
| Pricelists | `product.pricelist` | Customer-specific or time-based pricing |

**You are not building a backend. You are building a face for a backend that already exists.**

---

## Phase 1 Scope — What You Build

```
✅  Auth → Session open → Products load → Category filter
✅  Cart → Add / remove / quantity change
✅  Customer attach to order
✅  Tax display (from Odoo, not calculated by you)
✅  Payment (Cash + UPI) → Order confirm
✅  Receipt render
✅  Basic offline queue (Dexie)

❌  Custom modules
❌  Supabase / read replicas
❌  AI features
❌  WhatsApp
❌  Multi-terminal sync
```

---

## Phase 1 Hardening Contracts (Mandatory)

These contracts are mandatory for production-safe billing and override any conflicting examples:

1. **Single write path**
   - Every POS order write must go only through `pos.order.create_from_ui`.
   - No alternate create/write paths for final billing state.

2. **Idempotent order identity**
   - Generate one immutable `order_uid` once per order.
   - Reuse the same `order_uid` in cart lifecycle, Dexie record ID, `/api/pos/orders` payload, and dedupe key.
   - If retry receives duplicate response, treat as already-synced order, never as a fresh bill.

3. **Submit-time session gate**
   - Before calling `create_from_ui`, validate that `pos_session_id` is still `opened`.
   - If not opened, return `SESSION_CLOSED`, keep the cart untouched, and do not drop cashier state.

4. **Money unit contract**
   - Internal math stays in minor units (paise/cents) from cart through payload build.
   - Convert only at the Odoo RPC boundary, never in UI math.

5. **Tax ownership contract**
   - Frontend can display tax labels and rough estimate.
   - Final payable and final tax are always Odoo-authoritative from `create_from_ui`.
   - Do not persist frontend tax totals as accounting truth.

6. **Split payment is core (not optional)**
   - `statement_ids` must support multiple tenders in Phase 1 itself.
   - Billing can complete only when sum(statement amounts) equals final payable.

7. **Offline queue state machine**
   - Use `pending -> syncing -> synced | failed | dead_letter`.
   - One poisoned order must not block other pending orders.
   - Recover stale `syncing` rows on app restart.

---

## The Only 7 Odoo Endpoints You Need in Phase 1

Every single thing below is a native Odoo JSON-RPC call. No custom code on Odoo side.

---

### Endpoint 0 — Authenticate

```
POST /web/session/authenticate
```

```json
{
  "jsonrpc": "2.0",
  "method": "call",
  "params": {
    "db": "posdb",
    "login": "cashier@yourshop.com",
    "password": "password"
  }
}
```

**What you get back:** `uid` (user ID) + `session_id` cookie.

Store the cookie in your BFF (Next.js API route). Never send it to the browser. Every subsequent call sends this cookie as `Cookie` header.

```ts
// lib/odoo/auth.ts
export async function odooLogin() {
  const res = await fetch(`${process.env.ODOO_URL}/web/session/authenticate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      jsonrpc: "2.0",
      method: "call",
      params: {
        db: process.env.ODOO_DB,
        login: process.env.ODOO_USER,
        password: process.env.ODOO_PASS,
      },
    }),
  });

  const setCookie = res.headers.get("set-cookie");
  const data = await res.json();

  return { uid: data.result.uid, cookie: setCookie };
}
```

---

### Endpoint 1 — Get POS Config

```
Model:  pos.config
Method: search_read
Domain: [["id", "=", YOUR_POS_ID]]
Fields: [
  "id", "name", "pricelist_id", "currency_id",
  "iface_tax_included", "default_pricelist_id",
  "payment_method_ids", "company_id"
]
```

**Why you need this:**
- `iface_tax_included` tells you whether prices shown include tax (price_include) or not
- `payment_method_ids` gives you the list of allowed payment methods for this terminal
- `company_id` → `currency_id` for rounding and display

```ts
// lib/odoo/pos.ts
export async function getPOSConfig(cookie: string) {
  return callKw(cookie, {
    model: "pos.config",
    method: "search_read",
    args: [[["id", "=", Number(process.env.ODOO_POS_ID)]]],
    kwargs: {
      fields: [
        "id", "name", "currency_id", "iface_tax_included",
        "payment_method_ids", "company_id", "pricelist_id"
      ],
      limit: 1,
    },
  });
}
```

---

### Endpoint 2 — Open POS Session (or Get Active One)

```
Model:  pos.session
Method: search_read
Domain: [["config_id", "=", POS_ID], ["state", "=", "opened"]]
Fields: ["id", "name", "state", "cash_register_balance_start"]
```

> **Important:** In Odoo, you cannot bill without an open `pos.session`. One session per shift.
> Check if a session is open. If not, call `open_ui` on `pos.config`. In Phase 1, open sessions manually in Odoo backend — detect from Next.js.

```ts
export async function getActiveSession(cookie: string, configId: number) {
  const result = await callKw(cookie, {
    model: "pos.session",
    method: "search_read",
    args: [[["config_id", "=", configId], ["state", "=", "opened"]]],
    kwargs: {
      fields: ["id", "name", "state", "cash_register_balance_start"],
      limit: 1,
    },
  });

  if (!result.length) throw new Error("No open POS session. Open one in Odoo.");
  return result[0]; // { id: 5, name: "POS/00005", state: "opened" }
}
```

---

### Endpoint 3 — Load Products

```
Model:  product.product
Method: search_read
Domain: [
  ["available_in_pos", "=", true],
  ["sale_ok", "=", true]
]
Fields: [
  "id", "name", "list_price", "standard_price",
  "taxes_id", "pos_categ_id", "barcode",
  "image_128", "uom_id", "description_sale"
]
```

**Key fields explained:**
- `list_price` — the selling price (before or including tax, depends on `iface_tax_included`)
- `taxes_id` — array of `account.tax` IDs assigned to this product — **Odoo owns tax computation, not you**
- `pos_categ_id` — POS category (not `categ_id` which is the internal accounting category)
- `image_128` — base64 image, 128×128 — use this, not `image_1920`

```ts
export async function loadProducts(cookie: string) {
  return callKw(cookie, {
    model: "product.product",
    method: "search_read",
    args: [[["available_in_pos", "=", true], ["sale_ok", "=", true]]],
    kwargs: {
      fields: [
        "id", "name", "list_price", "taxes_id",
        "pos_categ_id", "barcode", "image_128", "uom_id"
      ],
      // Don't load all at once in production — use offset+limit pagination
      limit: 200,
      offset: 0,
    },
  });
}
```

> **Caching note:** Cache this in memory (React state or Zustand) after first load. Products don't change per bill. Invalidate on session open or manual refresh.

---

### Endpoint 4 — Load POS Categories

```
Model:  pos.category
Method: search_read
Domain: []   ← all categories, Odoo handles the tree
Fields: ["id", "name", "parent_id", "image_128", "sequence"]
```

```ts
export async function loadCategories(cookie: string) {
  return callKw(cookie, {
    model: "pos.category",
    method: "search_read",
    args: [[]],
    kwargs: {
      fields: ["id", "name", "parent_id", "image_128", "sequence"],
      order: "sequence asc",
    },
  });
}
```

Map products to categories client-side:
```ts
const byCategory = (catId: number | null) =>
  products.filter(p => p.pos_categ_id?.[0] === catId);
```

---

### Endpoint 5 — Load Taxes (Once at Session Start)

```
Model:  account.tax
Method: search_read
Domain: [["type_tax_use", "in", ["sale", "all"]]]
Fields: [
  "id", "name", "amount", "amount_type",
  "price_include", "include_base_amount",
  "children_tax_ids"
]
```

**Why load taxes separately:** Odoo tax groups (GST) use `children_tax_ids` — a CGST+SGST group tax points to two child taxes. You need the full map to display the breakdown on receipt.

```ts
export async function loadTaxes(cookie: string) {
  return callKw(cookie, {
    model: "account.tax",
    method: "search_read",
    args: [[["type_tax_use", "in", ["sale", "all"]]]],
    kwargs: {
      fields: [
        "id", "name", "amount", "amount_type",
        "price_include", "children_tax_ids"
      ],
    },
  });
}
```

Build a map: `taxId → taxObject` — used during cart display and receipt rendering.

---

### Endpoint 6 — Customer Search

```
Model:  res.partner
Method: search_read
Domain: [
  ["customer_rank", ">", 0],
  "|",
  ["name", "ilike", SEARCH_TERM],
  ["phone", "ilike", SEARCH_TERM]
]
Fields: ["id", "name", "phone", "email", "street"]
```

```ts
export async function searchCustomer(cookie: string, term: string) {
  return callKw(cookie, {
    model: "res.partner",
    method: "search_read",
    args: [[
      ["customer_rank", ">", 0],
      "|",
      ["name", "ilike", term],
      ["phone", "ilike", term],
    ]],
    kwargs: {
      fields: ["id", "name", "phone", "email"],
      limit: 10,
    },
  });
}
```

---

### Endpoint 7 — Create Order (`create_from_ui`) ← The Most Important One

This is Odoo's native POS order creation method. It handles:
- Inventory deduction
- Tax journal entries
- Payment reconciliation
- Session cash register update
- Invoice creation (if required)

**You call one method. Odoo does everything else.**

```
Model:  pos.order
Method: create_from_ui
Args:   [orders_array]
```

```ts
import { v4 as uuid } from "uuid";

export function buildOdooOrder(params: {
  cart: CartItem[];
  sessionId: number;
  paymentMethodId: number;
  partnerId?: number;
}) {
  const { cart, sessionId, paymentMethodId, partnerId } = params;

  // Use integer math to avoid floating point errors
  const total = cart.reduce(
    (sum, item) => sum + Math.round(item.price_unit * 100) * item.qty,
    0
  ) / 100;

  const lines = cart.map(item => [
    0, 0,
    {
      product_id: item.product_id,
      qty: item.qty,
      price_unit: item.price_unit,
      tax_ids: item.taxes_id.map(id => [4, id, 0]), // Odoo m2m command
      discount: item.discount ?? 0,
    }
  ]);

  return {
    id: uuid(),       // client-side uid for idempotency
    data: {
      uid: uuid(),    // use ONE uid per order; reuse same uid for retries/offline sync
      name: `Order ${Date.now()}`,
      pos_session_id: sessionId,
      partner_id: partnerId ?? false,
      amount_total: total,
      amount_paid: total,
      amount_tax: 0,   // Odoo recomputes this server-side — just send 0
      amount_return: 0,
      lines,
      statement_ids: [[
        0, 0,
        {
          amount: total,
          payment_method_id: paymentMethodId,
        }
      ]], // can contain multiple entries for split payment
      to_invoice: false,  // set true if GST invoice needed
    }
  };
}

export async function submitOrder(cookie: string, order: object) {
  return callKw(cookie, {
    model: "pos.order",
    method: "create_from_ui",
    args: [[order]],
    kwargs: {},
  });
}
```

> **Critical:** `amount_tax` in your payload can be `0` — Odoo recomputes taxes from the line `tax_ids`. Never calculate tax yourself and pass it as final. Let Odoo own the number.

---

## The `callKw` Base Function

Every endpoint above uses this. Put it in `lib/odoo/client.ts`:

```ts
// lib/odoo/client.ts

interface CallKwParams {
  model: string;
  method: string;
  args: unknown[];
  kwargs: Record<string, unknown>;
}

export async function callKw(cookie: string, params: CallKwParams) {
  const res = await fetch(
    `${process.env.ODOO_URL}/web/dataset/call_kw`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Cookie: cookie,
      },
      body: JSON.stringify({
        jsonrpc: "2.0",
        method: "call",
        id: 1,
        params: {
          model: params.model,
          method: params.method,
          args: params.args,
          kwargs: params.kwargs,
        },
      }),
    }
  );

  const json = await res.json();

  if (json.error) {
    throw new Error(json.error.data?.message ?? "Odoo error");
  }

  return json.result;
}
```

---

## Session Flow at App Startup

This is the exact order your Next.js app must call on startup — no shortcuts:

```
1. odooLogin()              → get cookie
2. getPOSConfig()           → get config (tax mode, payment methods)
3. getActiveSession()       → get session_id (fail loudly if none)
4. loadProducts()           → cache in Zustand
5. loadCategories()         → cache in Zustand
6. loadTaxes()              → build taxId → tax map
```

Wrap all 6 in a single server action or API route `/api/pos/init`:

```ts
// app/api/pos/init/route.ts
import { NextResponse } from "next/server";
import { odooLogin, getPOSConfig, getActiveSession,
         loadProducts, loadCategories, loadTaxes } from "@/lib/odoo";

export async function GET() {
  try {
    const { cookie } = await odooLogin();
    const [config] = await getPOSConfig(cookie);
    const session = await getActiveSession(cookie, config.id);
    const [products, categories, taxes] = await Promise.all([
      loadProducts(cookie),
      loadCategories(cookie),
      loadTaxes(cookie),
    ]);

    return NextResponse.json({
      config, session, products, categories, taxes
    });
  } catch (err) {
    return NextResponse.json(
      { error: (err as Error).message },
      { status: 503 }
    );
  }
}
```

---

## Cart State (Zustand)

Only state that lives in your frontend — nothing Odoo needs to know about until order submit:

```ts
// packages/store/cartStore.ts
import { create } from "zustand";

interface CartItem {
  product_id: number;
  name: string;
  qty: number;
  price_unit: number;
  taxes_id: number[];
  discount: number;
}

interface CartStore {
  items: CartItem[];
  partner_id: number | null;
  addItem: (product: CartItem) => void;
  removeItem: (productId: number) => void;
  updateQty: (productId: number, qty: number) => void;
  setCustomer: (id: number | null) => void;
  clear: () => void;
}

export const useCartStore = create<CartStore>((set) => ({
  items: [],
  partner_id: null,

  addItem: (product) =>
    set((state) => {
      const existing = state.items.find(i => i.product_id === product.product_id);
      if (existing) {
        return {
          items: state.items.map(i =>
            i.product_id === product.product_id
              ? { ...i, qty: i.qty + 1 }
              : i
          )
        };
      }
      return { items: [...state.items, { ...product, qty: 1 }] };
    }),

  removeItem: (productId) =>
    set((state) => ({
      items: state.items.filter(i => i.product_id !== productId)
    })),

  updateQty: (productId, qty) =>
    set((state) => ({
      items: qty <= 0
        ? state.items.filter(i => i.product_id !== productId)
        : state.items.map(i =>
            i.product_id === productId ? { ...i, qty } : i
          )
    })),

  setCustomer: (id) => set({ partner_id: id }),
  clear: () => set({ items: [], partner_id: null }),
}));
```

---

## Tax Display (Use Odoo's Data, Not Your Math)

Display taxes from the loaded tax map. Never compute GST yourself:

```ts
// lib/tax-display.ts
export function getTaxLabel(taxIds: number[], taxMap: Record<number, Tax>) {
  return taxIds
    .flatMap(id => {
      const tax = taxMap[id];
      if (!tax) return [];
      // If group tax, return children
      if (tax.children_tax_ids?.length) {
        return tax.children_tax_ids.map(cid => taxMap[cid]).filter(Boolean);
      }
      return [tax];
    })
    .map(t => `${t.name} ${t.amount}%`)
    .join(" + ");
}

// Usage: getTaxLabel([7], taxMap) → "CGST 9% + SGST 9%"
```

---

## Offline Queue (Dexie — Phase 1 Minimum)

```ts
// lib/offline/db.ts
import Dexie from "dexie";

export const db = new Dexie("POS_OFFLINE");
db.version(1).stores({
  orders: "id, status, createdAt",
});
```

`status` values used by sync worker: `pending | syncing | synced | failed | dead_letter`

```ts
// lib/offline/queue.ts
import { db } from "./db";

export async function queueOrder(orderPayload: object, uid: string) {
  await db.orders.add({
    id: uid,
    payload: orderPayload,
    status: "pending",
    createdAt: Date.now(),
  });
}

export async function flushQueue() {
  const pending = await db.orders
    .where("status").anyOf(["pending", "failed"])
    .toArray();

  for (const order of pending) {
    try {
      await db.orders.update(order.id, { status: "syncing" });
      const res = await fetch("/api/pos/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(order.payload),
      });

      if (res.ok) {
        await db.orders.update(order.id, { status: "synced" });
      } else {
        await db.orders.update(order.id, { status: "failed" });
      }
    } catch {
      await db.orders.update(order.id, { status: "failed" });
    }
  }
}
```

Trigger `flushQueue()` on:
- `window.addEventListener("online", flushQueue)`
- Every 30 seconds via `setInterval`

---

## UI Component Map (Phase 1 Only)

```
POSPage                         ← server component, calls /api/pos/init
  ├── SessionGuard              ← shows error if no open session
  ├── CategoryBar               ← maps pos.category[], horizontal scroll
  ├── ProductGrid               ← filtered by selected category
  │     └── ProductCard         ← name, price, image_128
  ├── CartPanel                 ← reads useCartStore
  │     ├── CartItem            ← name, qty stepper, line total
  │     ├── CustomerSearch      ← calls /api/pos/customers?q=
  │     └── CartTotals          ← subtotal + tax labels from taxMap
  └── PaymentModal
        ├── PaymentMethodList   ← from pos.config.payment_method_ids
        ├── AmountInput         ← cash tendered
        └── ConfirmButton       ← calls /api/pos/orders → submitOrder()
```

---

## The Only Next.js API Routes You Need

```
GET  /api/pos/init              ← auth + config + session + products + categories + taxes
GET  /api/pos/customers?q=      ← res.partner search
POST /api/pos/orders            ← buildOdooOrder() + submitOrder()
```

That's it. Three routes. Odoo handles everything else.

---

## Order Submit Flow (End to End)

```
User taps "Charge"
  → CartPanel collects: items, partner_id, paymentMethodId
  → POST /api/pos/orders
      → Server: buildOdooOrder(cart, sessionId, paymentMethodId, partnerId)
      → Server: submitOrder(cookie, order)
          → Odoo: pos.order.create_from_ui([order])
          → Odoo: deducts inventory
          → Odoo: creates journal entries (tax, payment)
          → Odoo: returns { id: 123, name: "POS/00012" }
      → Server returns order name + receipt data
  → Client: show receipt
  → Client: useCartStore.clear()
```

If `fetch` fails (offline):
```
  → queueOrder(orderPayload, uid)
  → Show "Saved offline — will sync when back online"
  → flushQueue() runs automatically when online
```

---

## What Odoo Validates Server-Side (Don't Duplicate This Logic)

| Check | Odoo Does It | You Do It |
|---|---|---|
| Stock availability | ✅ in `create_from_ui` | ❌ |
| Tax computation | ✅ from `tax_ids` on lines | ❌ |
| Payment reconciliation | ✅ via `statement_ids` | ❌ |
| Session validity | ✅ rejects if session closed | ❌ |
| Rounding (cash) | ✅ from currency config | ❌ |
| GST invoice number | ✅ if `to_invoice: true` | ❌ |

**If Odoo rejects your order, surface the error. Don't try to pre-validate.**

---

## Environment Variables (Phase 1)

```bash
# .env.local
ODOO_URL=http://localhost:8069
ODOO_DB=posdb
ODOO_USER=cashier@yourshop.com
ODOO_PASS=cashier_password
ODOO_POS_ID=1                    # your pos.config ID from Odoo
NODE_ENV=development
```

Never add `NEXT_PUBLIC_` prefix to any of these. They stay server-side.

---

## Things to NOT Build in Phase 1

| Temptation | Why to Skip |
|---|---|
| Computing taxes in frontend | Odoo recomputes — you'll create mismatches |
| Opening/closing sessions from UI | Do it in Odoo backend until Phase 2 |
| Custom GST reports | Odoo's built-in GSTR-1 export already exists |
| User role management | Use Odoo's built-in POS access rights |
| Product creation from POS | Odoo backend handles this |
| Inventory display | Not needed at POS counter in Phase 1 |
| Multi-pricelist logic | Use Odoo's `pricelist_id` on the config |

---

## Phase 1 Done = This Works

```
✅ Cashier logs in (via your UI — auth handled server-side)
✅ Products load by category in < 2 seconds
✅ Items added to cart with correct tax labels
✅ Customer attached by phone number search
✅ Cash or UPI payment selected
✅ Order confirmed → Odoo creates the accounting entry
✅ Receipt shows order name (POS/00012) and totals
✅ If offline → order queued → auto-syncs when back online
```

When all 8 work reliably on real Odoo data with real products — Phase 1 is done.

---

*Contrivya | Phase 1 Frontend Blueprint | April 2026*
