# Odoo POS — Phase 3 Blueprint
### External Integrations Layer — Beyond Native Odoo

> **Prerequisite:** Phase 1 and Phase 2 are stable. Sessions open/close cleanly.
> Orders confirm without errors. IRN status shows on receipts. At least 30 days of real order history in Odoo.
>
> **Rule for this phase:** Odoo is still the source of truth for all data. Every external service reads from or writes back to Odoo. Nothing lives outside Odoo permanently.

---

## What Phase 3 Builds

| Feature | External Service | Odoo Write-Back |
|---|---|---|
| WhatsApp Menu Update via AI | WATI / Twilio + Claude API | `product.product` price + create |
| AI Decisions Dashboard | Claude API | None — read only |
| Supplier Pulse Panel | WhatsApp (reorder trigger) | `purchase.order` create |
| Multi-Location Stock Transfer | Internal | `stock.picking` create |
| Customer-Facing QR Screen | WebSocket (Next.js) | None — read only |
| Post-KOT Amendment + Delta Ticket | Thermal printer webhook | `pos.order.line` update |
| Cashier Prediction Engine | In-process ML | None — read only |
| Expiry-Driven Auto-Discounting | Odoo scheduler | `product.pricelist.item` write |
| Public REST API | Next.js gateway | Odoo JSON-RPC passthrough |

---

## Feature 1 — WhatsApp Menu Update via AI Agent

### Architecture

```
Owner sends WhatsApp message
  → WATI webhook → POST /api/whatsapp/menu
      → Claude API parses intent
      → Next.js calls Odoo JSON-RPC
      → Odoo updates product
  → WATI sends confirmation back to owner
```

---

### 1A — WATI Webhook Setup

Register your webhook URL in WATI dashboard:
```
Webhook URL: https://yourpos.com/api/whatsapp/menu
Events: message_received
```

Incoming payload from WATI:
```json
{
  "waId": "919876543210",
  "text": "Change dal makhani price to 320",
  "type": "text",
  "timestamp": "1714041600"
}
```

---

### 1B — Intent Parser (Claude API)

```ts
// lib/whatsapp/intent-parser.ts

interface MenuIntent {
  action: "update_price" | "create_product" | "disable_product" | "unknown";
  product_name?: string;
  new_price?: number;
  category?: string;
  is_veg?: boolean;
}

export async function parseMenuIntent(message: string): Promise<MenuIntent> {
  const response = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": process.env.ANTHROPIC_API_KEY!,
      "anthropic-version": "2023-06-01",
    },
    body: JSON.stringify({
      model: "claude-sonnet-4-20250514",
      max_tokens: 300,
      system: `You are a menu update parser for an Indian restaurant POS system.
Extract structured intent from owner WhatsApp messages.
Respond ONLY with valid JSON. No explanation. No markdown.

JSON schema:
{
  "action": "update_price" | "create_product" | "disable_product" | "unknown",
  "product_name": string,
  "new_price": number | null,
  "category": string | null,
  "is_veg": boolean | null
}

Examples:
"Change dal makhani to 320" → {"action":"update_price","product_name":"Dal Makhani","new_price":320,"category":null,"is_veg":null}
"Add Paneer Tikka at 280 in Starters, veg" → {"action":"create_product","product_name":"Paneer Tikka","new_price":280,"category":"Starters","is_veg":true}
"Remove Chicken Biryani from menu" → {"action":"disable_product","product_name":"Chicken Biryani","new_price":null,"category":null,"is_veg":null}`,
      messages: [{ role: "user", content: message }],
    }),
  });

  const data = await response.json();
  const text = data.content[0].text.trim();

  try {
    return JSON.parse(text);
  } catch {
    return { action: "unknown" };
  }
}
```

---

### 1C — Execute Intent Against Odoo

```ts
// lib/whatsapp/menu-executor.ts

export async function executeMenuIntent(
  cookie: string,
  intent: MenuIntent
): Promise<string> {

  if (intent.action === "update_price" && intent.product_name && intent.new_price) {
    // Find product by name (fuzzy)
    const products = await callKw(cookie, {
      model: "product.product",
      method: "search_read",
      args: [[
        ["name", "ilike", intent.product_name],
        ["available_in_pos", "=", true],
      ]],
      kwargs: { fields: ["id", "name", "list_price"], limit: 1 },
    });

    if (!products.length) {
      return `❌ Could not find "${intent.product_name}" in your menu.`;
    }

    await callKw(cookie, {
      model: "product.product",
      method: "write",
      args: [[products[0].id], { list_price: intent.new_price }],
      kwargs: {},
    });

    return `✅ ${products[0].name} price updated to ₹${intent.new_price}. Live on POS now.`;
  }

  if (intent.action === "create_product" && intent.product_name && intent.new_price) {
    // Find category
    let categId: number | false = false;
    if (intent.category) {
      const cats = await callKw(cookie, {
        model: "pos.category",
        method: "search_read",
        args: [[["name", "ilike", intent.category]]],
        kwargs: { fields: ["id"], limit: 1 },
      });
      categId = cats[0]?.id ?? false;
    }

    // Get default GST tax (18% most common for restaurant)
    const taxes = await callKw(cookie, {
      model: "account.tax",
      method: "search_read",
      args: [[
        ["name", "ilike", "GST 18"],
        ["type_tax_use", "=", "sale"],
      ]],
      kwargs: { fields: ["id"], limit: 1 },
    });

    const newId = await callKw(cookie, {
      model: "product.product",
      method: "create",
      args: [{
        name: intent.product_name,
        list_price: intent.new_price,
        available_in_pos: true,
        sale_ok: true,
        type: "consu",
        pos_categ_id: categId,
        taxes_id: taxes.length ? [[4, taxes[0].id, 0]] : [],
      }],
      kwargs: {},
    });

    return `✅ "${intent.product_name}" added at ₹${intent.new_price}${intent.category ? ` in ${intent.category}` : ""}. Live on POS now.`;
  }

  if (intent.action === "disable_product" && intent.product_name) {
    const products = await callKw(cookie, {
      model: "product.product",
      method: "search_read",
      args: [[["name", "ilike", intent.product_name]]],
      kwargs: { fields: ["id", "name"], limit: 1 },
    });

    if (products.length) {
      await callKw(cookie, {
        model: "product.product",
        method: "write",
        args: [[products[0].id], { available_in_pos: false }],
        kwargs: {},
      });
      return `✅ "${products[0].name}" removed from POS menu.`;
    }
    return `❌ Could not find "${intent.product_name}".`;
  }

  return `❓ I didn't understand that. Try:\n"Change [item] to ₹[price]"\n"Add [item] at ₹[price] in [category]"\n"Remove [item] from menu"`;
}
```

---

### 1D — Webhook Route

```ts
// app/api/whatsapp/menu/route.ts
import { NextRequest, NextResponse } from "next/server";

export async function POST(req: NextRequest) {
  // Verify WATI webhook secret
  const secret = req.headers.get("x-wati-secret");
  if (secret !== process.env.WATI_WEBHOOK_SECRET) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const body = await req.json();
  const { waId, text } = body;

  // Only respond to whitelisted owner numbers
  const allowedNumbers = process.env.OWNER_WHATSAPP_NUMBERS!.split(",");
  if (!allowedNumbers.includes(waId)) {
    return NextResponse.json({ ok: true }); // Silently ignore
  }

  const { cookie } = await odooLogin();
  const intent = await parseMenuIntent(text);
  const reply = await executeMenuIntent(cookie, intent);

  // Send reply via WATI
  await fetch(`https://live-server-XXXX.wati.io/api/v1/sendSessionMessage/${waId}`, {
    method: "POST",
    headers: {
      "Authorization": `Bearer ${process.env.WATI_API_TOKEN}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ messageText: reply }),
  });

  // Broadcast product update to all open POS terminals
  // (see Feature 4 — WebSocket)

  return NextResponse.json({ ok: true });
}
```

> After a product update, call `broadcastToTerminals({ type: "products_updated" })` so all open POS windows reload products without a page refresh.

---

## Feature 2 — AI Decisions Dashboard

### Not reports. Not charts. Specific actions the owner should take today.

```
Odoo data (inventory + sales + session history)
  → Context builder (Next.js)
      → Claude API
          → Structured decisions JSON
              → Decisions UI
```

---

### 2A — Context Builder (What You Send to Claude)

```ts
// lib/decisions/context-builder.ts

export async function buildDecisionsContext(
  cookie: string,
  sessionId: number
): Promise<string> {

  // Last 7 days of orders
  const weekAgo = new Date(Date.now() - 7 * 86400000).toISOString();

  const [recentOrders, expiringStock, slowMovers, topSellers] =
    await Promise.all([

      // Daily revenue last 7 days
      callKw(cookie, {
        model: "pos.order",
        method: "search_read",
        args: [[["date_order", ">=", weekAgo], ["state", "=", "done"]]],
        kwargs: {
          fields: ["date_order", "amount_total", "lines"],
        },
      }),

      // Stock expiring in next 5 days (needs lot/serial tracking enabled)
      callKw(cookie, {
        model: "stock.lot",
        method: "search_read",
        args: [[
          ["expiration_date", "<=",
            new Date(Date.now() + 5 * 86400000).toISOString()],
          ["product_qty", ">", 0],
        ]],
        kwargs: {
          fields: ["name", "product_id", "expiration_date", "product_qty"],
        },
      }),

      // Products with zero sales this week (but sold last week)
      callKw(cookie, {
        model: "pos.order.line",
        method: "read_group",
        args: [[["order_id.date_order", ">=", weekAgo]]],
        kwargs: {
          fields: ["product_id", "qty:sum"],
          groupby: ["product_id"],
          orderby: "qty asc",
          limit: 10,
        },
      }),

      // Top 5 sellers this week
      callKw(cookie, {
        model: "pos.order.line",
        method: "read_group",
        args: [[["order_id.date_order", ">=", weekAgo]]],
        kwargs: {
          fields: ["product_id", "qty:sum", "price_subtotal:sum"],
          groupby: ["product_id"],
          orderby: "qty desc",
          limit: 5,
        },
      }),
    ]);

  return `
TODAY: ${new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}

RECENT SALES (last 7 days):
${recentOrders.map(o =>
    `${o.date_order.split("T")[0]}: ₹${o.amount_total}`
  ).join("\n")}

SLOW MOVERS THIS WEEK (lowest qty sold):
${slowMovers.map(l =>
    `${l.product_id[1]}: ${l.qty} units`
  ).join("\n")}

TOP SELLERS THIS WEEK:
${topSellers.map(l =>
    `${l.product_id[1]}: ${l.qty} units / ₹${l.price_subtotal}`
  ).join("\n")}

EXPIRING STOCK (next 5 days):
${expiringStock.length
    ? expiringStock.map(lot =>
        `${lot.product_id[1]}: ${lot.product_qty} units expires ${lot.expiration_date?.split("T")[0]}`
      ).join("\n")
    : "None"
  }
`.trim();
}
```

---

### 2B — Claude API Call for Decisions

```ts
// lib/decisions/generate.ts

interface Decision {
  priority: "high" | "medium" | "low";
  category: "discount" | "reorder" | "waste" | "upsell" | "pricing";
  action: string;      // The specific thing to do
  reason: string;      // Why (data-backed)
  item?: string;       // Which product
}

export async function generateDecisions(
  context: string
): Promise<Decision[]> {

  const response = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": process.env.ANTHROPIC_API_KEY!,
      "anthropic-version": "2023-06-01",
    },
    body: JSON.stringify({
      model: "claude-sonnet-4-20250514",
      max_tokens: 1000,
      system: `You are a business advisor for an Indian restaurant/retail owner.
Given sales and inventory data, generate 3 to 5 specific, actionable decisions the owner should act on TODAY.

Rules:
- Be specific. "Run 15% off on Dal Makhani this weekend" not "Consider discounting slow items"
- Every decision must cite a number from the data
- Output ONLY valid JSON array. No markdown. No explanation.

JSON schema per item:
{
  "priority": "high" | "medium" | "low",
  "category": "discount" | "reorder" | "waste" | "upsell" | "pricing",
  "action": "The exact thing to do (one sentence)",
  "reason": "Why, citing specific data (one sentence)",
  "item": "Product name if applicable"
}`,
      messages: [{ role: "user", content: context }],
    }),
  });

  const data = await response.json();
  const text = data.content[0].text.trim();

  try {
    return JSON.parse(text);
  } catch {
    return [];
  }
}
```

---

### 2C — Decisions API Route

```ts
// app/api/pos/decisions/route.ts

export async function GET() {
  const { cookie } = await odooLogin();
  const sessionId = Number(process.env.ODOO_DEFAULT_SESSION);  // or from auth

  const context = await buildDecisionsContext(cookie, sessionId);
  const decisions = await generateDecisions(context);

  return NextResponse.json(decisions);
}
```

---

### 2D — Decisions UI

```tsx
// components/DecisionsDashboard.tsx
const priorityColor = {
  high: "border-red-400 bg-red-50",
  medium: "border-amber-400 bg-amber-50",
  low: "border-blue-400 bg-blue-50",
};

const categoryEmoji = {
  discount: "🏷️",
  reorder: "📦",
  waste: "⚠️",
  upsell: "⬆️",
  pricing: "💰",
};

export function DecisionsDashboard({ decisions }: { decisions: Decision[] }) {
  return (
    <div className="space-y-3 p-4">
      <h2 className="text-lg font-semibold">
        What to act on today
      </h2>
      {decisions.map((d, i) => (
        <div
          key={i}
          className={`border-l-4 rounded p-3 ${priorityColor[d.priority]}`}
        >
          <div className="flex items-start gap-2">
            <span className="text-xl">{categoryEmoji[d.category]}</span>
            <div>
              <p className="font-medium text-sm">{d.action}</p>
              <p className="text-xs text-gray-500 mt-1">{d.reason}</p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
```

**Render example output:**
```
🏷️  Run 20% discount on Paneer Butter Masala this weekend
    Sales dropped 34% vs last week and you have 6kg paneer expiring Friday.

⚠️  Sell or discount Chicken Seekh Kebab immediately
    4kg expires in 2 days. At current sell rate you'll waste 3kg.

📦  Reorder Basmati Rice — stock will hit zero in 3 days
    Selling 12kg/day, current stock 35kg.
```

---

## Feature 3 — Supplier Pulse Panel

### Surface purchase intelligence inside POS — not buried in Odoo menus

---

### 3A — Load Supplier Data (Native Odoo Models)

```ts
// lib/supplier/pulse.ts

export async function getSupplierPulse(cookie: string) {
  // Products at or below reorder point
  const reorderAlerts = await callKw(cookie, {
    model: "stock.warehouse.orderpoint",
    method: "search_read",
    args: [[["qty_on_hand", "<=", ["product_min_qty"]]]],
    kwargs: {
      fields: [
        "product_id", "qty_on_hand", "product_min_qty",
        "product_max_qty", "route_id"
      ],
    },
  });

  if (!reorderAlerts.length) return [];

  const productIds = reorderAlerts.map(r => r.product_id[0]);

  // Supplier info for these products
  const supplierInfo = await callKw(cookie, {
    model: "product.supplierinfo",
    method: "search_read",
    args: [[["product_id", "in", productIds]]],
    kwargs: {
      fields: [
        "product_id", "partner_id", "price",
        "delay", "min_qty"
      ],
      order: "sequence asc",
    },
  });

  // Last 3 purchase orders per supplier+product
  const lastOrders = await callKw(cookie, {
    model: "purchase.order.line",
    method: "search_read",
    args: [[
      ["product_id", "in", productIds],
      ["order_id.state", "in", ["purchase", "done"]],
    ]],
    kwargs: {
      fields: [
        "product_id", "price_unit", "product_qty",
        "order_id", "date_approve"
      ],
      order: "date_approve desc",
      limit: productIds.length * 3,
    },
  });

  return buildSupplierCards(reorderAlerts, supplierInfo, lastOrders);
}

function buildSupplierCards(alerts, supplierInfo, lastOrders) {
  return alerts.map(alert => {
    const pid = alert.product_id[0];
    const supplier = supplierInfo.find(s => s.product_id[0] === pid);
    const history = lastOrders.filter(o => o.product_id[0] === pid).slice(0, 3);

    const avgPrice = history.length
      ? history.reduce((s, o) => s + o.price_unit, 0) / history.length
      : null;

    const priceDrift = supplier && avgPrice
      ? ((supplier.price - avgPrice) / avgPrice) * 100
      : null;

    return {
      product_id: pid,
      product_name: alert.product_id[1],
      on_hand: alert.qty_on_hand,
      reorder_point: alert.product_min_qty,
      reorder_qty: alert.product_max_qty - alert.qty_on_hand,
      supplier_name: supplier?.partner_id[1] ?? "No supplier",
      supplier_id: supplier?.partner_id[0] ?? null,
      supplier_phone: null,  // fetch separately if needed
      last_price: supplier?.price ?? null,
      avg_price_last3: avgPrice,
      price_drift_pct: priceDrift,   // > 5 = alert
      lead_days: supplier?.delay ?? null,
      last_order_date: history[0]?.date_approve ?? null,
    };
  });
}
```

---

### 3B — One-Tap WhatsApp Reorder

```ts
// lib/supplier/reorder.ts

export async function sendReorderWhatsApp(
  supplierPhone: string,
  productName: string,
  qty: number,
  shopName: string
) {
  const message =
    `Hi, this is ${shopName}. Please send ${qty} units of ${productName} at earliest. Confirm availability and price. Thank you.`;

  // WATI send template message
  await fetch(`https://live-server-XXXX.wati.io/api/v1/sendTemplateMessage`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.WATI_API_TOKEN}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      template_name: "reorder_request",  // pre-approved WATI template
      broadcast_name: `reorder_${Date.now()}`,
      receivers: [{ whatsappNumber: supplierPhone, customParams: [
        { name: "shop_name", value: shopName },
        { name: "product_name", value: productName },
        { name: "qty", value: String(qty) },
      ]}],
    }),
  });
}

// Also create draft purchase order in Odoo
export async function createDraftPO(
  cookie: string,
  supplierId: number,
  productId: number,
  qty: number,
  price: number
) {
  return callKw(cookie, {
    model: "purchase.order",
    method: "create",
    args: [{
      partner_id: supplierId,
      order_line: [[0, 0, {
        product_id: productId,
        product_qty: qty,
        price_unit: price,
        date_planned: new Date(Date.now() + 2 * 86400000).toISOString(),
      }]],
    }],
    kwargs: {},
  });
}
```

---

### 3C — Supplier Pulse UI Card

```
┌──────────────────────────────────────────┐
│  📦 Basmati Rice                         │
│  On hand: 35 kg   Reorder at: 30 kg     │
├──────────────────────────────────────────┤
│  Supplier: Sharma Traders                │
│  Last order: Apr 18   Price: ₹85/kg      │
│  Avg (last 3): ₹81/kg  ⚠️ +4.9% drift   │
│  Lead time: 2 days                       │
├──────────────────────────────────────────┤
│  [WhatsApp Reorder 50kg]  [Create PO]   │
└──────────────────────────────────────────┘
```

---

## Feature 4 — Multi-Location Stock Transfer

### When Location A has excess and Location B needs stock

---

### 4A — Check Stock Across Locations

```ts
export async function getMultiLocationStock(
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
      fields: [
        "product_id", "location_id",
        "quantity", "reserved_quantity"
      ],
    },
  });

  // Build: { productId: { locationId: available_qty } }
  const stockMap: Record<number, Record<number, number>> = {};

  for (const q of quants) {
    const pid = q.product_id[0];
    const lid = q.location_id[0];
    if (!stockMap[pid]) stockMap[pid] = {};
    stockMap[pid][lid] = (q.quantity - q.reserved_quantity);
  }

  return stockMap;
}
```

---

### 4B — Create Internal Transfer (stock.picking)

```ts
export async function createStockTransfer(
  cookie: string,
  params: {
    productId: number;
    qty: number;
    fromLocationId: number;
    toLocationId: number;
  }
) {
  // Get internal transfer picking type
  const [pickingType] = await callKw(cookie, {
    model: "stock.picking.type",
    method: "search_read",
    args: [[["code", "=", "internal"]]],
    kwargs: { fields: ["id"], limit: 1 },
  });

  // Create transfer
  const pickingId = await callKw(cookie, {
    model: "stock.picking",
    method: "create",
    args: [{
      picking_type_id: pickingType.id,
      location_id: params.fromLocationId,
      location_dest_id: params.toLocationId,
      move_ids: [[0, 0, {
        name: "POS Transfer",
        product_id: params.productId,
        product_uom_qty: params.qty,
        location_id: params.fromLocationId,
        location_dest_id: params.toLocationId,
      }]],
    }],
    kwargs: {},
  });

  // Confirm the transfer (moves it from draft to ready)
  await callKw(cookie, {
    model: "stock.picking",
    method: "action_confirm",
    args: [[pickingId]],
    kwargs: {},
  });

  // Auto-validate if quantities are available
  await callKw(cookie, {
    model: "stock.picking",
    method: "button_validate",
    args: [[pickingId]],
    kwargs: {},
  });

  return pickingId;
}
```

---

### 4C — Transfer Suggestion UI

Show this when a product is low at current location but available elsewhere:

```
⚠️  Paneer at Main Counter: 2 kg remaining
    Kitchen Store has 8 kg available

    [Transfer 5 kg →]
```

On tap → `createStockTransfer()` → stock moves in Odoo immediately.

---

## Feature 5 — Customer-Facing QR Screen

### Customer's phone becomes the second display — eliminates ₹8,000-15,000 hardware cost

---

### 5A — WebSocket Server (Next.js)

```ts
// app/api/pos/session/[sessionId]/stream/route.ts
// Use Next.js Server-Sent Events (SSE) — simpler than WebSocket for this use case

export async function GET(
  req: Request,
  { params }: { params: { sessionId: string } }
) {
  const encoder = new TextEncoder();

  const stream = new ReadableStream({
    start(controller) {
      // Store controller by sessionId so cart updates can push to it
      sessionControllers.set(params.sessionId, controller);

      req.signal.addEventListener("abort", () => {
        sessionControllers.delete(params.sessionId);
        controller.close();
      });
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "Connection": "keep-alive",
    },
  });
}

// Called from cart update actions
export function pushCartUpdate(sessionId: string, cart: CartItem[]) {
  const controller = sessionControllers.get(sessionId);
  if (!controller) return;

  const data = JSON.stringify({
    type: "cart_update",
    items: cart.map(i => ({
      name: i.name,
      qty: i.qty,
      price: i.price_unit,
      total: i.qty * i.price_unit,
    })),
    total: cart.reduce((s, i) => s + i.qty * i.price_unit, 0),
  });

  controller.enqueue(
    new TextEncoder().encode(`data: ${data}\n\n`)
  );
}
```

---

### 5B — QR Code Generation

Generate a session URL for the customer screen:

```ts
// lib/customer-screen/qr.ts
import QRCode from "qrcode";

export async function generateSessionQR(sessionId: string): Promise<string> {
  const url = `${process.env.NEXT_PUBLIC_APP_URL}/customer/${sessionId}`;
  return QRCode.toDataURL(url);
}
```

Show the QR on the cashier screen when a new bill starts:
```tsx
<img src={qrDataUrl} alt="Customer scan" className="w-24 h-24" />
<p className="text-xs text-gray-400">Customer: scan to view bill</p>
```

---

### 5C — Customer-Facing Page

```tsx
// app/customer/[sessionId]/page.tsx
"use client";

export default function CustomerScreen({
  params,
}: {
  params: { sessionId: string };
}) {
  const [cart, setCart] = useState<CartDisplay | null>(null);
  const [paid, setPaid] = useState(false);

  useEffect(() => {
    const es = new EventSource(`/api/pos/session/${params.sessionId}/stream`);

    es.onmessage = (e) => {
      const data = JSON.parse(e.data);

      if (data.type === "cart_update") setCart(data);
      if (data.type === "payment_confirmed") setPaid(true);
    };

    return () => es.close();
  }, [params.sessionId]);

  if (paid) return <ThankYouScreen />;

  return (
    <div className="min-h-screen bg-white p-4">
      <ShopHeader />
      {cart ? (
        <>
          <CartItemList items={cart.items} />
          <div className="border-t pt-3 text-right">
            <span className="text-2xl font-bold">₹{cart.total.toFixed(2)}</span>
          </div>
          <UPIQRDisplay total={cart.total} upiId={process.env.NEXT_PUBLIC_UPI_ID} />
        </>
      ) : (
        <p className="text-center text-gray-400 mt-20">Waiting for items...</p>
      )}
    </div>
  );
}
```

---

## Feature 6 — Post-KOT Amendment with Delta Ticket

### Cashier changes quantity after KOT is sent — kitchen gets only the change, not a reprint

---

### 6A — Odoo Side: Update Order Line

```ts
export async function amendOrderLine(
  cookie: string,
  orderId: number,
  lineId: number,
  newQty: number,
  originalQty: number
) {
  // Update the line in Odoo
  await callKw(cookie, {
    model: "pos.order.line",
    method: "write",
    args: [[lineId], { qty: newQty }],
    kwargs: {},
  });

  // Log the amendment (custom field — only one Odoo addition in Phase 3)
  // Use the note/description field instead of a custom model for now
  await callKw(cookie, {
    model: "pos.order",
    method: "write",
    args: [[orderId], {
      internal_note: `AMENDED: Line ${lineId} qty ${originalQty}→${newQty} at ${new Date().toISOString()}`,
    }],
    kwargs: {},
  });

  return { lineId, originalQty, newQty, delta: newQty - originalQty };
}
```

---

### 6B — Delta Ticket Printer

```ts
// lib/printer/delta-kot.ts

interface DeltaKOT {
  tableLabel: string;
  productName: string;
  originalQty: number;
  newQty: number;
  cashierName: string;
  timestamp: string;
}

export function buildDeltaKOTEscPos(delta: DeltaKOT): string {
  // ESC/POS commands for thermal printer
  const ESC = "\x1B";
  const BOLD_ON = `${ESC}E\x01`;
  const BOLD_OFF = `${ESC}E\x00`;
  const ALIGN_CENTER = `${ESC}a\x01`;
  const ALIGN_LEFT = `${ESC}a\x00`;
  const CUT = `${ESC}m`;
  const DOUBLE_HEIGHT = `${ESC}!\x10`;
  const NORMAL = `${ESC}!\x00`;

  const change = delta.newQty > delta.originalQty
    ? `ADD ${delta.newQty - delta.originalQty}`
    : `REMOVE ${delta.originalQty - delta.newQty}`;

  return [
    ALIGN_CENTER,
    BOLD_ON,
    "*** AMENDMENT ***\n",
    BOLD_OFF,
    `${delta.tableLabel}\n`,
    `${new Date(delta.timestamp).toLocaleTimeString("en-IN")}\n`,
    "--------------------------------\n",
    ALIGN_LEFT,
    DOUBLE_HEIGHT,
    `${delta.productName}\n`,
    NORMAL,
    `${delta.originalQty} → ${delta.newQty}  [${change}]\n`,
    "--------------------------------\n",
    `Cashier: ${delta.cashierName}\n`,
    "\n\n",
    CUT,
  ].join("");
}

export async function printDeltaKOT(
  printerIp: string,
  delta: DeltaKOT
) {
  const escposData = buildDeltaKOTEscPos(delta);

  // Send to network thermal printer
  await fetch(`http://${printerIp}:9100`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: Buffer.from(escposData, "binary"),
  });
}
```

---

## Feature 7 — Cashier Prediction Engine

### Predict next item from this shop's own co-purchase history

---

### 7A — Build Co-Purchase Matrix (Weekly Job)

```ts
// lib/predictions/build-matrix.ts

export async function buildCoPurchaseMatrix(cookie: string) {
  // Get last 90 days of orders with their lines
  const ninetyDaysAgo = new Date(Date.now() - 90 * 86400000).toISOString();

  const lines = await callKw(cookie, {
    model: "pos.order.line",
    method: "search_read",
    args: [[["order_id.date_order", ">=", ninetyDaysAgo]]],
    kwargs: {
      fields: ["order_id", "product_id"],
    },
  });

  // Group by order
  const byOrder: Record<number, number[]> = {};
  for (const line of lines) {
    const oid = Array.isArray(line.order_id) ? line.order_id[0] : line.order_id;
    if (!byOrder[oid]) byOrder[oid] = [];
    byOrder[oid].push(line.product_id[0]);
  }

  // Build co-occurrence count
  const matrix: Record<number, Record<number, number>> = {};

  for (const productIds of Object.values(byOrder)) {
    for (const a of productIds) {
      for (const b of productIds) {
        if (a === b) continue;
        if (!matrix[a]) matrix[a] = {};
        matrix[a][b] = (matrix[a][b] ?? 0) + 1;
      }
    }
  }

  // Store matrix in Redis with 7-day TTL
  await redis.set(
    "pos:copurchase_matrix",
    JSON.stringify(matrix),
    "EX",
    604800  // 7 days
  );

  return matrix;
}
```

---

### 7B — Get Predictions for Current Cart

```ts
// lib/predictions/predict.ts

export async function predictNextItems(
  cartProductIds: number[],
  topN: number = 3
): Promise<number[]> {

  const matrixRaw = await redis.get("pos:copurchase_matrix");
  if (!matrixRaw) return [];

  const matrix: Record<number, Record<number, number>> = JSON.parse(matrixRaw);

  // Score each candidate product
  const scores: Record<number, number> = {};

  for (const cartItem of cartProductIds) {
    const coItems = matrix[cartItem] ?? {};
    for (const [productId, count] of Object.entries(coItems)) {
      const pid = Number(productId);
      if (cartProductIds.includes(pid)) continue;  // Already in cart
      scores[pid] = (scores[pid] ?? 0) + count;
    }
  }

  // Sort by score, return top N product IDs
  return Object.entries(scores)
    .sort(([, a], [, b]) => b - a)
    .slice(0, topN)
    .map(([id]) => Number(id));
}
```

---

### 7C — Prediction UI on Cart

```tsx
// Show suggestions below cart
const suggestions = await predictNextItems(cartItems.map(i => i.product_id));
const suggestedProducts = products.filter(p => suggestions.includes(p.id));

{suggestedProducts.length > 0 && (
  <div className="mt-3 border-t pt-2">
    <p className="text-xs text-gray-400 mb-1">Often ordered together</p>
    <div className="flex gap-2">
      {suggestedProducts.map(p => (
        <button
          key={p.id}
          onClick={() => addItem(p)}
          className="text-xs bg-gray-100 rounded px-2 py-1 hover:bg-gray-200"
        >
          + {p.name}
        </button>
      ))}
    </div>
  </div>
)}
```

---

## Feature 8 — Expiry-Driven Auto-Discounting

### Items approaching expiry get automatic discounts — zero manual work

---

### 8A — Expiry Discount Scheduler (Next.js Cron)

```ts
// app/api/cron/expiry-discounts/route.ts
// Call this via Vercel Cron or a daily cron job

export async function GET(req: Request) {
  // Verify cron secret
  if (req.headers.get("Authorization") !== `Bearer ${process.env.CRON_SECRET}`) {
    return new Response("Unauthorized", { status: 401 });
  }

  const { cookie } = await odooLogin();
  await applyExpiryDiscounts(cookie);

  return NextResponse.json({ ok: true });
}

async function applyExpiryDiscounts(cookie: string) {
  const today = new Date();

  // Get lots expiring in next 4 days
  const expiringLots = await callKw(cookie, {
    model: "stock.lot",
    method: "search_read",
    args: [[
      ["expiration_date", "<=",
        new Date(today.getTime() + 4 * 86400000).toISOString()],
      ["expiration_date", ">", today.toISOString()],
      ["product_qty", ">", 0],
    ]],
    kwargs: {
      fields: ["product_id", "expiration_date", "product_qty"],
    },
  });

  for (const lot of expiringLots) {
    const expiryDate = new Date(lot.expiration_date);
    const daysLeft = Math.ceil(
      (expiryDate.getTime() - today.getTime()) / 86400000
    );

    // Discount rules: 3 days = 10%, 1 day = 25%
    const discountPct = daysLeft <= 1 ? 25 : 10;

    // Set pricelist rule for this product
    await setExpiryDiscount(cookie, lot.product_id[0], discountPct, expiryDate);
  }
}

async function setExpiryDiscount(
  cookie: string,
  productId: number,
  discountPct: number,
  validUntil: Date
) {
  // Check if discount rule already exists
  const existing = await callKw(cookie, {
    model: "product.pricelist.item",
    method: "search_read",
    args: [[
      ["product_id", "=", productId],
      ["compute_price", "=", "percentage"],
    ]],
    kwargs: { fields: ["id", "percent_price"], limit: 1 },
  });

  const ruleData = {
    compute_price: "percentage",
    percent_price: 100 - discountPct,   // Odoo stores as "% of price" not discount %
    product_id: productId,
    date_end: validUntil.toISOString().split("T")[0],
    applied_on: "0_product_variant",
  };

  if (existing.length) {
    await callKw(cookie, {
      model: "product.pricelist.item",
      method: "write",
      args: [[existing[0].id], ruleData],
      kwargs: {},
    });
  } else {
    await callKw(cookie, {
      model: "product.pricelist.item",
      method: "create",
      args: [{ ...ruleData, pricelist_id: Number(process.env.ODOO_DEFAULT_PRICELIST_ID) }],
      kwargs: {},
    });
  }
}
```

---

## Feature 9 — Public REST API Gateway

### Wrap Odoo JSON-RPC in documented REST — for accountants, delivery aggregators, loyalty vendors

---

### 9A — API Gateway Structure

```
/api/v1/
  GET   /products          ← product.product search_read
  GET   /products/:id      ← product.product read
  GET   /orders            ← pos.order search_read (paginated)
  GET   /orders/:id        ← pos.order read
  POST  /orders            ← pos.order create_from_ui
  GET   /customers         ← res.partner search_read
  GET   /sessions          ← pos.session search_read
  GET   /reports/gst       ← GST summary for date range
```

---

### 9B — Auth Middleware (OAuth2 Token)

```ts
// middleware/api-auth.ts
import { NextRequest, NextResponse } from "next/server";

export async function validateAPIToken(req: NextRequest): Promise<boolean> {
  const auth = req.headers.get("Authorization");
  if (!auth?.startsWith("Bearer ")) return false;

  const token = auth.slice(7);

  // Check token in Redis
  const userId = await redis.get(`api_token:${token}`);
  return !!userId;
}

// Token issuance (admin endpoint, not public)
export async function issueAPIToken(userId: string): Promise<string> {
  const token = crypto.randomUUID();
  await redis.set(`api_token:${token}`, userId, "EX", 86400 * 30); // 30 days
  return token;
}
```

---

### 9C — Rate Limiting Per Token

```ts
// middleware/rate-limit.ts

export async function checkRateLimit(token: string): Promise<boolean> {
  const key = `rate:api:${token}`;
  const count = await redis.incr(key);
  if (count === 1) await redis.expire(key, 60);
  return count <= 100;   // 100 req/min per token
}
```

---

### 9D — Example: Public Products Endpoint

```ts
// app/api/v1/products/route.ts

export async function GET(req: NextRequest) {
  if (!await validateAPIToken(req)) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const token = req.headers.get("Authorization")!.slice(7);
  if (!await checkRateLimit(token)) {
    return NextResponse.json({ error: "Rate limit exceeded" }, { status: 429 });
  }

  const { searchParams } = new URL(req.url);
  const category = searchParams.get("category");
  const limit = Math.min(Number(searchParams.get("limit") ?? 50), 200);
  const offset = Number(searchParams.get("offset") ?? 0);

  const { cookie } = await odooLogin();

  const domain: unknown[] = [["available_in_pos", "=", true]];
  if (category) domain.push(["pos_categ_id.name", "=", category]);

  const products = await callKw(cookie, {
    model: "product.product",
    method: "search_read",
    args: [domain],
    kwargs: {
      fields: ["id", "name", "list_price", "pos_categ_id", "barcode"],
      limit,
      offset,
    },
  });

  return NextResponse.json({
    data: products,
    meta: { limit, offset, count: products.length },
  });
}
```

---

## New API Routes in Phase 3

```
POST  /api/whatsapp/menu               ← WATI webhook handler
GET   /api/pos/decisions               ← AI decisions (Claude API)
GET   /api/pos/supplier-pulse          ← reorder alerts + supplier info
POST  /api/pos/supplier/reorder        ← WhatsApp + draft PO
GET   /api/pos/stock/multi-location    ← cross-location stock levels
POST  /api/pos/stock/transfer          ← create internal transfer
GET   /api/pos/session/:id/stream      ← SSE for customer screen
GET   /customer/:sessionId             ← customer-facing page
POST  /api/pos/orders/:id/amend        ← post-KOT amendment
POST  /api/cron/expiry-discounts       ← scheduled discount apply
POST  /api/cron/rebuild-matrix         ← weekly co-purchase rebuild
GET   /api/v1/products                 ← public API
GET   /api/v1/orders                   ← public API
POST  /api/v1/orders                   ← public API
```

---

## Environment Variables Added in Phase 3

```bash
# WhatsApp
WATI_API_TOKEN=your_wati_token
WATI_WEBHOOK_SECRET=your_secret
OWNER_WHATSAPP_NUMBERS=919876543210,919876543211

# AI
ANTHROPIC_API_KEY=sk-ant-...

# Scheduler
CRON_SECRET=your_cron_secret

# Pricelist
ODOO_DEFAULT_PRICELIST_ID=1

# Customer Screen
NEXT_PUBLIC_APP_URL=https://yourpos.com
NEXT_PUBLIC_UPI_ID=yourshop@upi
```

---

## Phase 3 Done = This Works

```
✅ Owner WhatsApps "Change Biryani to ₹280" → POS updates in under 10 seconds
✅ Decisions screen shows 3-5 specific actions every morning, data-backed
✅ Supplier cards appear automatically when stock hits reorder point
✅ One tap sends WhatsApp to supplier and creates draft PO in Odoo
✅ Cross-location stock visible — one-tap transfer confirmed in Odoo
✅ Customer scans QR → sees live bill on their phone → pays via UPI
✅ Cashier amends KOT qty → kitchen gets only the delta ticket
✅ "Often ordered together" suggestions appear below cart, trained on own data
✅ Items expiring in 3 days automatically discounted — no manual action
✅ Third-party apps (loyalty, aggregators) can pull products and orders via REST API
```

---

## Things to NOT Build in Phase 3

| Temptation | Reality |
|---|---|
| Train a custom ML model for predictions | Co-occurrence matrix on Odoo data is sufficient for 95% of shops |
| Build your own IRN generator | `l10n_in_edi` is certified — building your own creates compliance risk |
| Replace Odoo accounting with a custom ledger | The accounting moat is the product — never undermine it |
| Store orders outside Odoo for speed | Odoo is the source of truth — caching is fine, replacing is not |
| Build a mobile app | PWA with offline support from Phase 1 is enough for 90% of users |

---

*Contrivya | Phase 3 Integration Blueprint | April 2026*
