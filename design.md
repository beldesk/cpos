# POS System — Complete UI/UX Design Specification
**Stack:** React · Next.js 14 (App Router) · Tailwind CSS v3 · Framer Motion · PWA (next-pwa)
**Backend:** Odoo 17 · PostgreSQL · Redis · Node BFF (JSON-RPC)
**Version:** 3.0 · April 2026

---

## Table of Contents

1. [Design Philosophy](#1-design-philosophy)
2. [System Architecture](#2-system-architecture)
3. [Monorepo Structure](#3-monorepo-structure)
4. [PWA Architecture](#4-pwa-architecture)
5. [Device & Breakpoint Strategy](#5-device--breakpoint-strategy)
6. [Design Tokens](#6-design-tokens)
7. [Typography System](#7-typography-system)
8. [UX Flows & User Journeys](#8-ux-flows--user-journeys)
9. [Screen-by-Screen Specifications](#9-screen-by-screen-specifications)
10. [Component Library](#10-component-library)
11. [Motion & Micro-interactions](#11-motion--micro-interactions)
12. [Touch & Input UX](#12-touch--input-ux)
13. [Offline UX](#13-offline-ux)
14. [Backend Integration Layer](#14-backend-integration-layer)
15. [Order Engine](#15-order-engine)
16. [Security & Auth](#16-security--auth)
17. [Observability & Health](#17-observability--health)
18. [Accessibility](#18-accessibility)
19. [Performance Budget](#19-performance-budget)
20. [Dark / Light Mode](#20-dark--light-mode)
21. [File & Folder Structure](#21-file--folder-structure)
22. [Infrastructure & Deployment](#22-infrastructure--deployment)
23. [Implementation Checklist](#23-implementation-checklist)

---

## 1. Design Philosophy

### Concept: "Glass Register"
Modern, frosted-glass surfaces on a deep slate background. Clean enough for a luxury boutique, fast enough for a food truck. The UI disappears — the operator's hands and the customer are what matter.

### Four Design Pillars

| Pillar         | Meaning                                                                 |
|----------------|-------------------------------------------------------------------------|
| **Speed**      | Every action <= 2 taps. No dead ends. Undo is always available.        |
| **Clarity**    | Numbers are always legible. Status is never ambiguous.                  |
| **Resilience** | Works offline. Survives a page refresh. Never loses an order.           |
| **Delight**    | Subtle haptics, smooth transitions, satisfying confirmation moments.    |

### Who Uses This?
- **Cashier** (primary): Fast, repetitive, standing, 1-hand on screen, loud environment
- **Manager**: Reviews reports, modifies orders, applies discounts
- **Customer**: Sees the facing display during checkout — clean total only

---

## 2. System Architecture

```
[Browser UI — Next.js PWA]
       ↓ HTTPS / WSS
[Next.js App Router + API Routes (BFF)]
       ↓ JSON-RPC 2.0
[Odoo 17 — Workers Mode (4 workers)]
       ↓
[PostgreSQL 15]
       ↓
[Redis 7 — Session Cache + Pub/Sub + Rate Limiting + Idempotency]
```

### Request Flow

```
Browser → Next.js API Route (BFF) → Redis (session lookup) → Odoo JSON-RPC → PostgreSQL
                                  ↗
                    Redis (product cache, TTL 60s)
```

### Realtime Sync (Multi-Terminal)

```
Terminal A posts order
  → BFF → Odoo
  → Redis PUBLISH "pos_channel"
    → WebSocket server subscribes
      → broadcast to all connected terminals
```


---

## 3. Monorepo Structure

```
pos-system/
├── apps/
│   ├── web/                    # Next.js frontend (PWA)
│   └── api/                    # Optional: dedicated BFF if separated
├── packages/
│   ├── ui/                     # Shared design system components
│   ├── lib/                    # API clients, Odoo JSON-RPC, Redis utils
│   ├── store/                  # Zustand stores (cart, orders, UI)
│   └── types/                  # Shared TypeScript type definitions
├── infra/
│   ├── nginx/                  # Nginx TLS + proxy config
│   ├── docker/                 # Compose files per environment
│   └── scripts/                # DB backup, migration, seed scripts
└── .env                        # Root env (gitignored)
```

---

## 4. PWA Architecture

### `next.config.js` — PWA Setup

```js
const withPWA = require('next-pwa')({
  dest: 'public',
  register: true,
  skipWaiting: true,
  disable: process.env.NODE_ENV === 'development',
  runtimeCaching: [
    {
      urlPattern: /^https:\/\/fonts\.(googleapis|gstatic)\.com\/.*/i,
      handler: 'CacheFirst',
      options: {
        cacheName: 'google-fonts',
        expiration: { maxEntries: 4, maxAgeSeconds: 365 * 24 * 60 * 60 }
      }
    },
    {
      urlPattern: /\/api\/products/,
      handler: 'StaleWhileRevalidate',
      options: {
        cacheName: 'products-cache',
        expiration: { maxEntries: 200, maxAgeSeconds: 60 * 60 * 24 }
      }
    },
    {
      urlPattern: /\/api\/categories/,
      handler: 'CacheFirst',
      options: {
        cacheName: 'categories-cache',
        expiration: { maxEntries: 50, maxAgeSeconds: 60 * 60 * 24 * 7 }
      }
    },
    {
      urlPattern: /\/api\/orders/,
      handler: 'NetworkFirst',
      options: { cacheName: 'orders-cache', networkTimeoutSeconds: 10 }
    }
  ]
});
```

### `public/manifest.json`

```json
{
  "name": "POS System",
  "short_name": "POS",
  "description": "Modern Point of Sale System",
  "start_url": "/",
  "display": "standalone",
  "display_override": ["window-controls-overlay", "standalone", "browser"],
  "background_color": "#0A0C10",
  "theme_color": "#0A0C10",
  "orientation": "any",
  "categories": ["business", "productivity"],
  "icons": [
    { "src": "/icons/icon-72.png",   "sizes": "72x72",   "type": "image/png", "purpose": "any maskable" },
    { "src": "/icons/icon-96.png",   "sizes": "96x96",   "type": "image/png", "purpose": "any maskable" },
    { "src": "/icons/icon-128.png",  "sizes": "128x128", "type": "image/png", "purpose": "any maskable" },
    { "src": "/icons/icon-144.png",  "sizes": "144x144", "type": "image/png", "purpose": "any maskable" },
    { "src": "/icons/icon-192.png",  "sizes": "192x192", "type": "image/png", "purpose": "any maskable" },
    { "src": "/icons/icon-512.png",  "sizes": "512x512", "type": "image/png", "purpose": "any maskable" }
  ],
  "shortcuts": [
    { "name": "New Order",  "url": "/",            "icons": [{"src": "/icons/shortcut-new.png",    "sizes": "96x96"}] },
    { "name": "Orders",     "url": "/orders",      "icons": [{"src": "/icons/shortcut-orders.png", "sizes": "96x96"}] },
    { "name": "Dashboard",  "url": "/dashboard",   "icons": [{"src": "/icons/shortcut-dash.png",   "sizes": "96x96"}] }
  ],
  "screenshots": [
    { "src": "/screenshots/pos-desktop.png", "sizes": "1280x720", "type": "image/png", "form_factor": "wide"   },
    { "src": "/screenshots/pos-mobile.png",  "sizes": "390x844",  "type": "image/png", "form_factor": "narrow" }
  ]
}
```

### `app/layout.tsx` — PWA Meta Tags

```tsx
export const metadata = {
  manifest: '/manifest.json',
  appleWebApp: {
    capable: true,
    statusBarStyle: 'black-translucent',
    title: 'POS',
    startupImage: [
      { url: '/splash/splash-2048x2732.png', media: '(device-width: 1024px) and (device-height: 1366px)' },
      { url: '/splash/splash-1668x2388.png', media: '(device-width: 834px)  and (device-height: 1194px)' },
      { url: '/splash/splash-1170x2532.png', media: '(device-width: 390px)  and (device-height: 844px)'  },
    ]
  },
  other: {
    'mobile-web-app-capable':  'yes',
    'msapplication-TileColor': '#0A0C10',
    'msapplication-tap-highlight': 'no',
  }
};
```

### Service Worker Caching Strategy

```
Route Pattern          | Strategy               | Notes
-----------------------|------------------------|----------------------------------
/api/products          | StaleWhileRevalidate   | Show cached, fetch in background
/api/categories        | CacheFirst (7 days)    | Rarely changes
/api/orders  (GET)     | NetworkFirst (10s TO)  | Prefer live data
/api/orders  (POST)    | Background Sync Queue  | Retry when back online
Static assets          | CacheFirst             | JS, CSS, fonts, images
```

### Offline Order Queue (Dexie + IndexedDB)

```ts
// lib/offline-queue.ts
import Dexie from 'dexie';

export const db = new Dexie('POS_DB');

db.version(1).stores({
  orders:   'id, status, createdAt',   // pending | synced | failed
  products: 'id'
});

// Sync worker with exponential backoff: 5s → 15s → 60s → 5min
// Background Sync API: self.registration.sync.register('order-sync')
// TopBar shows badge: "3 orders pending sync"
```

---

## 5. Device & Breakpoint Strategy

### Breakpoint Definitions

```ts
// tailwind.config.ts
screens: {
  'xs':  '375px',   // iPhone SE, small Android
  'sm':  '640px',   // Large phone / phablet
  'md':  '768px',   // iPad mini portrait
  'lg':  '1024px',  // iPad Pro portrait / iPad Air landscape
  'xl':  '1280px',  // Desktop / iPad Pro landscape
  '2xl': '1536px',  // Wide desktop
}
```

### Device Layout Matrix

| Device                | Layout                                       | Input           | Orientation   |
|-----------------------|----------------------------------------------|-----------------|---------------|
| Phone (<=640px)       | Full-width grid + bottom sheet order panel   | Touch           | Portrait lock |
| Tablet portrait (768) | Split 60/40 — product grid / order panel     | Touch           | Portrait      |
| Tablet landscape (1024)| Split 62/38 + left category nav rail        | Touch + Stylus  | Landscape     |
| Desktop (1280+)       | 3-col: nav + products + order panel          | Mouse + KB      | Landscape     |
| POS terminal (touch)  | Tablet landscape mode, larger targets        | Touch           | Landscape lock|
| Customer display      | Full-screen total view only                  | None (read)     | Landscape     |

### Layout Per Device

#### Mobile (xs–sm) — Portrait

```
+---------------------+
|  TopBar  (56px)     |
+---------------------+
|  Search + Cats      |  <- Sticky, horizontal scroll chips
+---------------------+
|                     |
|   Product Grid      |  <- 2-column, scrollable
|   (full width)      |
|                     |
+---------------------+
| [3 items  Rs.450]   |  <- Sticky bottom bar (72px), tap to expand
+---------------------+
```

#### Mobile — Order Drawer (expanded, bottom sheet)

```
+---------------------+
|   ----              |  <- Drag handle
|  X  Order #2047     |
+---------------------+
|  Line items         |  <- Scrollable
+---------------------+
|  Subtotal  Rs.416   |
|  Tax        Rs.34   |
|  TOTAL     Rs.450   |
+---------------------+
|  [HOLD]   [CHARGE]  |  <- Full-width stacked buttons
+---------------------+
```

#### Tablet Landscape / Desktop

```
+------+----------------------------------------+---------------+
|      |  Category Tabs                         |               |
| Nav  +----------------------------------------+  Order Panel  |
| Rail |  Product Grid (3-4 columns)            |  (sticky)     |
|      |                                        |  Line items   |
| 64px |                ~60%                    |   ~38%        |
+------+----------------------------------------+---------------+
```

### Customer-Facing Display Requirements

- Customer display must show only customer-safe content: total, paid amount, change, and payment state.
- Hide cashier controls entirely (search, void, hold, discount, manager actions, internal IDs).
- Use a large numeric scale: total and change values should render at 48px minimum on tablet layouts.
- Keep color-safe semantics: never rely on color alone for payment state; pair color with text labels (PAID, PENDING, FAILED).
- Add idle protection to reduce burn-in on static displays: dim and shift non-critical UI elements after 60s inactivity.
- Keep orientation locked to landscape for customer display mode.

---

## 6. Design Tokens

### Color System

```css
/* app/globals.css */
:root {
  /* Surfaces */
  --surface-0:   #0A0C10;
  --surface-1:   #13171E;
  --surface-2:   #1C2130;
  --surface-3:   #242B3A;
  --surface-4:   #2D3547;

  /* Glass Effect */
  --glass-bg:     rgba(28, 33, 48, 0.72);
  --glass-border: rgba(255, 255, 255, 0.08);
  --glass-blur:   16px;

  /* Brand — Emerald */
  --brand-400:  #34D399;
  --brand-500:  #10B981;
  --brand-600:  #059669;
  --brand-glow: rgba(16, 185, 129, 0.20);

  /* Semantic */
  --success:     #22C55E;
  --success-bg:  rgba(34, 197, 94, 0.12);
  --warning:     #F59E0B;
  --warning-bg:  rgba(245, 158, 11, 0.12);
  --danger:      #EF4444;
  --danger-bg:   rgba(239, 68, 68, 0.12);
  --info:        #3B82F6;
  --info-bg:     rgba(59, 130, 246, 0.12);

  /* Text */
  --text-1:  #F1F5F9;
  --text-2:  #94A3B8;
  --text-3:  #475569;

  /* Borders */
  --border-1: rgba(255,255,255,0.06);
  --border-2: rgba(255,255,255,0.10);
  --border-3: rgba(255,255,255,0.18);

  /* Shadows */
  --shadow-sm:    0 1px 3px rgba(0,0,0,0.4);
  --shadow-md:    0 4px 16px rgba(0,0,0,0.5);
  --shadow-lg:    0 12px 40px rgba(0,0,0,0.6);
  --shadow-brand: 0 0 24px rgba(16,185,129,0.30);

  /* Spacing */
  --space-1: 4px;  --space-2: 8px;   --space-3: 12px;
  --space-4: 16px; --space-5: 20px;  --space-6: 24px;
  --space-8: 32px; --space-10: 40px; --space-12: 48px;

  /* Radii */
  --radius-sm: 6px;  --radius-md: 10px; --radius-lg: 16px;
  --radius-xl: 24px; --radius-2xl: 32px; --radius-full: 9999px;

  /* Easing */
  --ease-snappy: cubic-bezier(0.25, 0.46, 0.45, 0.94);
  --ease-bounce: cubic-bezier(0.34, 1.56, 0.64, 1);
  --ease-smooth: cubic-bezier(0.4, 0, 0.2, 1);
}

/* Light mode overrides */
[data-theme="light"] {
  --surface-0:    #F0F4F8;
  --surface-1:    #FFFFFF;
  --surface-2:    #F8FAFC;
  --surface-3:    #EEF2FF;
  --glass-bg:     rgba(255, 255, 255, 0.75);
  --glass-border: rgba(0, 0, 0, 0.08);
  --text-1:  #0F172A;
  --text-2:  #475569;
  --text-3:  #94A3B8;
  --border-1: rgba(0,0,0,0.06);
  --border-2: rgba(0,0,0,0.10);
}
```

### Currency Display Rules

- Internal values remain integer cents throughout cart, tax, and order payload construction.
- UI output must always render INR with two decimals using locale formatting (example: Rs. 450.00).
- Compact currency is allowed only in constrained badges/chips or tiny metadata rows where space is limited.
- Compact format must still preserve decimals when ambiguity can impact payment trust.
- The same formatter must be reused across product cards, cart totals, checkout, orders list, receipts, and success states.

---

## 7. Typography System

### Font Stack

```tsx
// app/layout.tsx — next/font/google
import { Outfit, Sora, IBM_Plex_Mono } from 'next/font/google';

// Headings, display numbers, totals
const outfit = Outfit({
  subsets: ['latin'],
  variable: '--font-display',
  weight: ['400','500','600','700','800']
});

// UI labels, buttons, body text
const sora = Sora({
  subsets: ['latin'],
  variable: '--font-ui',
  weight: ['300','400','500','600']
});

// Prices, SKUs, IDs, order numbers
const ibmMono = IBM_Plex_Mono({
  subsets: ['latin'],
  variable: '--font-mono',
  weight: ['400','500','600']
});
```

### Type Scale

| Token            | Font      | Size  | Weight | Usage                         |
|------------------|-----------|-------|--------|-------------------------------|
| `total-display`  | Outfit    | 56px  | 800    | Checkout grand total          |
| `heading-xl`     | Outfit    | 32px  | 700    | Page titles                   |
| `heading-lg`     | Outfit    | 24px  | 600    | Section headers               |
| `heading-md`     | Outfit    | 18px  | 600    | Card titles, modal headers    |
| `label-lg`       | Sora      | 15px  | 600    | Button text, tab labels       |
| `label-md`       | Sora      | 13px  | 500    | Field labels, badges          |
| `body`           | Sora      | 14px  | 400    | Descriptions, notes           |
| `caption`        | Sora      | 12px  | 400    | Timestamps, helper text       |
| `price-xl`       | IBM Mono  | 36px  | 700    | Order panel total             |
| `price-lg`       | IBM Mono  | 22px  | 600    | Product card price            |
| `code`           | IBM Mono  | 13px  | 400    | SKUs, order IDs               |

---

## 8. UX Flows & User Journeys

### 8.1 Primary Flow: New Order to Payment

```
[LAUNCH APP]
     |
     v
[POS Main Screen]
  - Products loaded from Redis cache via BFF (instant — TTL 60s)
  - Last category + scroll position remembered
     |
     v  Tap product card
[Add to Cart]
  - Haptic feedback (vibrate 10ms)
  - Card scales 0.94 -> 1.04 -> 1.0 with brand flash
  - Order panel animates new item in (slide + fade)
  - Running total updates with count-up animation
  - Cart state stored in Zustand (persists across refresh)
     |
     |-- Long-press -> [Quick Edit: qty, modifier, note]
     |
     v  Tap [CHARGE]
[Checkout Screen]   <- Full-screen modal, slides up
  - Order summary (left/top)
  - Payment method tiles (right/bottom)
     |
     |-- Card   -> "Tap / Insert Card" with pulse animation
     |-- Cash   -> Numpad; real-time change calculation
     |-- UPI/QR -> QR code + polling for confirmation
     |-- Split  -> Multi-tender entry
     |
     v  Payment confirmed
[Idempotency check — Redis key order:{uid}, TTL 1hr]
     |
     v  BFF → Odoo JSON-RPC (create order)
[Success Screen]   <- Green flash, checkmark draw animation (600ms)
  - "Receipt?" -> Print / WhatsApp / SMS / Email / Skip
     |
     v  Auto-reset after 3s or manual tap
[POS Main Screen — fresh empty cart]
```

### 8.2 Hold & Recall Flow

```
[Cart has items]
     |
     v  Tap [HOLD]
[Name Order modal]  <- Optional label: "Table 4", "Raj"
     |
     v
[Cart saved to IndexedDB]
[Held Orders badge shows count: (2)]
[New empty cart ready instantly]
     |
     v  Tap Orders or held badge
[Orders Page / Drawer]
  - List: held orders with label + time elapsed
     |
     v  Tap held order -> [RECALL]
[Order restored into active cart]
```

### 8.3 Offline Flow

```
[Network drops]
     |
     v
[TopBar: amber dot "Offline" replaces green "LIVE"]
[Amber banner: "Working offline - orders will sync when reconnected"]
[Products: served from Redis-backed BFF cache — full browsing]
[New orders: saved to IndexedDB queue via Dexie]
[Cash payments: accepted and queued with exponential backoff retry]
[Card / UPI: disabled with tooltip "Requires internet"]
[If app/tab crashes during sync: stale "syncing" orders auto-recovered to retry state on next launch]
     |
     v  Network restored
[Auto Background Sync fires — syncOrders() worker]
[Queued orders POST'd to /api/orders → BFF → Odoo]
[Idempotency key prevents duplicates on retry]
[TopBar/Banner info state: "Recovered 2 interrupted syncs" (2s, non-blocking)]
[TopBar: "Synced 3 orders" green flash for 2s]
```

### 8.4 Manager Override Flow

```
[Cashier taps Discount or sensitive action]
     |
     v
[Manager PIN Modal]
  - 4-digit PIN, large numpad keys
  - "Manager approval required" label
     |
     |-- Valid   -> Action granted, audit logged with manager ID + timestamp → Odoo
     |-- Invalid -> Shake animation, "Incorrect PIN" toast
     |-- 3 fails -> Lock for 30s with timer countdown
```

### 8.5 Multi-Terminal Sync Flow

```
[Terminal A creates order]
     |
     v
[BFF posts to Odoo → success]
[Redis PUBLISH "pos_channel" { type: "order", data }]
     |
     v
[WebSocket server (subscribed to pos_channel)]
[broadcasts to all connected terminals]
     |
     v
[Terminal B, C receive push notification]
[UI updates: order counts, inventory badges refresh]
```

### 8.6 Error States

| Scenario               | UX Response                                        |
|------------------------|----------------------------------------------------|
| Product not found      | Toast: "Not found" + search suggestion             |
| Payment failed         | Modal: retry action + alternative method button    |
| Sync failed            | Persistent banner + manual retry button            |
| Receipt print failed   | Toast + "Send via WhatsApp" fallback               |
| Session expired        | Inline prompt: re-auth without losing cart         |
| Server error (5xx)     | Toast + auto-retry in 5s                           |
| Odoo down              | Offline mode activated, queue orders locally       |
| Duplicate order (409)  | Info toast: "Order already synced" + link to order history |
| Rate limit (429)       | Toast: "Too many requests" + 60s cooldown display  |
| Stock conflict         | Toast: "Item out of stock" + remove from cart CTA  |

---

## 9. Screen-by-Screen Specifications

### 9.1 POS Main Screen

```
+------------------------------------------------------------------+
| [=] POS  [* LIVE] T-04    [Search]      [Rohan]  12:47:30       |
+------------------------------------------+-----------------------+
| [All] [Coffee] [Food] [Drinks] [Snacks]  |                       |
+------------------------------------------+   ORDER PANEL         |
|                                          |                       |
|  +----------+ +----------+ +----------+ |  Order #2047  2m ago  |
|  |  [img]   | |  [img]   | |  [img]   | |  -------------------- |
|  | Espresso | |Croissant | | Iced Tea | |  Espresso  x[-2+]     |
|  | Rs.90    | | Rs.65    | | Rs.80    | |             Rs.180    |
|  +----------+ +----------+ +----------+ |  Croissant x[-1+]     |
|                                          |               Rs.65   |
|  +----------+ +----------+ +----------+ |  [+ Add note]         |
|  |  [img]   | |  [img]   | |  [img]   | |  -------------------- |
|  |  Cookie  | |  Latte   | |  Pizza   | |  Subtotal    Rs.425   |
|  | Rs.45    | | Rs.120   | | Rs.250   | |  Tax (5%)     Rs.21   |
|  +----------+ +----------+ +----------+ |  -------------------- |
|                                          |  TOTAL       Rs.446   |
|                                          |                       |
|                                          |  [VOID]   [HOLD]      |
|                                          |  [------ CHARGE ----] |
+------------------------------------------+-----------------------+
```

**TopBar details:**
- Height: 56px desktop / 52px mobile
- Left: Hamburger nav · Logo wordmark · Terminal ID chip (emerald dot + "T-04", IBM Mono)
- Center: Search icon — expands to full input bar on tap/focus (animated width)
- Right: Sync status indicator (WebSocket live / offline) · Staff avatar chip · Live clock (IBM Mono, 1s update)
- Offline: amber dot replaces green, sync pending count badge

**Category Rail:**
- Horizontal scroll, touch-draggable, no visible scrollbar
- 48px height, rounded-full chips with item count badges
- Active chip: brand underline 2px + text-1, smooth slide animation
- "All" chip always first and sticky-left
- Data sourced from Odoo: `domain=[["available_in_pos","=",true]]`

**Product Grid:**
- Mobile: 2 columns
- Tablet portrait: 3 columns
- Desktop: 3-4 columns (user-configurable in Settings)
- Skeleton cards shown on load (shimmer animation)
- Virtual scroll (react-window) for catalogs over 100 items
- Pull-to-refresh invalidates Redis product cache and re-fetches
- Prices use integer cents internally: `price = 9000` = Rs.90.00

---

### 9.2 Checkout Screen

Full-screen modal — zero distractions during payment.

```
+------------------------------------------------------------------+
|  [X] Checkout  Order #2047                            [Modify]   |
+-------------------------------+----------------------------------+
|  ORDER SUMMARY                |  PAYMENT METHOD                  |
|                               |                                  |
|  Espresso x2       Rs.180     |  +---------------+ +---------+  |
|  Croissant x1      Rs.65      |  |  CARD         | |  CASH   |  |
|  -------------------------    |  |  [credit card]| | [money] |  |
|  Subtotal          Rs.245     |  +---------------+ +---------+  |
|  Tax (5%)           Rs.12     |  +---------------+ +---------+  |
|  =======================      |  |  UPI / QR     | |  SPLIT  |  |
|  TOTAL             Rs.257     |  |  [qr icon]    | | [split] |  |
|                               |  +---------------+ +---------+  |
|  [+ Discount]                 |                                  |
|  [+ Note]                     |  <- Selected method detail here  |
+-------------------------------+----------------------------------+
```

**Cash sub-state:**
```
Amount Due:    Rs.257.00
Cash Tendered: [        ]   <- Numpad below
Change:        Rs.43.00     <- Real-time, animated green
[CONFIRM CASH PAYMENT]
```

**Card sub-state:**
```
[Animated card graphic with pulse ring]
"Tap, Insert, or Swipe Card on Terminal"
- or -
[Enter card details manually]
[Cancel]
```
Payment flow: Frontend → BFF → Payment Gateway → Webhook → BFF → Odoo reconciliation

**UPI/QR sub-state:**
```
[QR Code — 240x240px, high contrast, error-correction level H]
UPI ID: yourstore@upi
Amount: Rs.257.00
[Spinner] Waiting for confirmation...
[Refresh]  [Cancel]
```

Mobile checkout: stacks vertically. Summary collapses to a 56px bar; payment fills screen.

---

### 9.3 Payment Success Screen

Full-screen overlay, 600ms animated sequence:
- 0ms   — Emerald green floods the background
- 100ms — Circle scales in with spring bounce
- 200ms — Checkmark strokes in via SVG animation
- 350ms — Order number + total text fade up
- 500ms — Receipt option buttons slide up from bottom

```
        +--------------------------+
        |                          |
        |           (/)            |
        |     Payment Done!        |
        |                          |
        |   Order #2047  Rs.257    |
        |                          |
        |  [Print]  [WhatsApp]     |
        |  [Email]  [Skip ->]      |
        |                          |
        +--------------------------+
```

Auto-dismiss to new order after 4 seconds (with countdown ring).

---

### 9.4 Orders Page

```
+--------------------------------------------------+
| Orders                      [Filter] [+ New]     |
+--------------------------------------------------+
| [OPEN (3)]  [HELD (2)]  [COMPLETED]  [VOIDED]   |
+--------------------------------------------------+
| #2047  Table 4      3 items   Rs.446  [RECALL]   |
| #2046  Walk-in      1 item    Rs.90   [RECALL]   |
+--------------------------------------------------+
| Today's Completed                                |
| #2045  12:30pm   Rs.250  Card   [PAID]           |
| #2044  12:15pm   Rs.180  Cash   [PAID]           |
| #2043  12:01pm   Rs.320  UPI    [PAID]           |
+--------------------------------------------------+
```

- Row tap -> expands inline showing line items + payment details
- Swipe left (mobile) -> reveals [Void] / [Refund] actions
- Status pills: OPEN amber · HELD blue · PAID green · VOID red strikethrough
- Infinite scroll / pagination for history
- Data sourced from Odoo `pos.order` model

---

### 9.5 Dashboard / Back-Office

```
+----------------------------------------------------------------+
| Back Office                              [<- Back to Register] |
+----------------------------------------------------------------+
| Today v                                                        |
| +-----------+ +-----------+ +-----------+ +-----------+        |
| | Revenue   | | Orders    | | Avg Order | | Refunds   |        |
| | Rs.12,450 | |    87     | |  Rs.143   | |     2     |        |
| | ^ 12%     | | ^ 8%      | | ^ 3%      | |           |        |
| +-----------+ +-----------+ +-----------+ +-----------+        |
|                                                                |
| Revenue by Hour (line chart)  | Top Products                  |
|                               | 1. Espresso  Rs.3420  34 sold |
|                               | 2. Croissant Rs.1690  26 sold |
| Payment Mix (donut chart)     | 3. Iced Tea  Rs.1280  16 sold |
| Card 45% Cash 30% UPI 25%     |                               |
|                               | Staff Performance             |
|                               | Rohan: Rs.6200  44 orders     |
|                               | Priya: Rs.6250  43 orders     |
+-------------------------------+--------------------------------+
```

Charts: Recharts (lightweight, React-native). Responsive containers.

---

### 9.6 Inventory Screen

- Table columns: Product · SKU · Category · Stock · Reorder Level · Price · Active · Actions
- Inline cell editing on click (no separate edit page)
- Low stock: amber left border
- Out of stock: red left border + "OUT" badge
- Bulk actions toolbar on multi-select: change category, update price, toggle active
- Import/Export: CSV upload + download
- Stock writes go through BFF → Odoo to ensure real-time accuracy across terminals

---

### 9.7 Settings Screen

Sections:
- **Store Info** — name, address, GST number, logo upload
- **Terminal** — terminal ID, receipt header/footer text, printer IP
- **Tax** — rates, inclusive/exclusive, multiple tiers (GST 5%/12%/18%/28%)
- **Payment** — enable/disable methods, UPI ID, card terminal config
- **Staff** — add staff, assign PIN, set role permissions
- **Theme** — Dark / Light / System; accent color picker
- **Sync** — manual trigger, conflict resolution, last sync time
- **PWA** — install app button, update available prompt
- **Odoo Session** — current session ID, active cashier, session close action

---

## 10. Component Library

### 10.1 ProductCard

```tsx
interface ProductCardProps {
  id: string;
  name: string;
  price: number;        // Integer cents: 9000 = Rs.90.00
  image?: string;
  emoji?: string;       // Emoji fallback when no image
  category: string;
  stock: 'in' | 'low' | 'out';
  quantity?: number;    // If >0 in cart: show counter badge
  onAdd: () => void;
  onLongPress?: () => void; // Opens modifier / note sheet
}
```

States:
```
DEFAULT:
  background: var(--surface-1)
  border: 1px solid var(--border-1)
  border-radius: var(--radius-lg)
  shadow: var(--shadow-sm)

HOVER (desktop only):
  border-color: var(--brand-500)
  shadow: var(--shadow-brand)
  transform: translateY(-2px)
  transition: 200ms var(--ease-smooth)

PRESS:
  transform: scale(0.94)
  transition: 80ms ease

IN-CART (quantity > 0):
  border-color: var(--brand-500)
  top-right badge: circular, brand bg, IBM Mono quantity number

LOW-STOCK:
  amber dot indicator: top-left 8px dot

OUT-OF-STOCK:
  opacity: 0.4
  cursor: not-allowed
  filter: grayscale(80%)
  "OUT" badge: red, top-left
```

Anatomy:
```
+------------------+
| [dot]   [qty: 2] |   <- stock dot (top-left) / cart badge (top-right)
|                  |
|       [img]      |   <- 72px image or emoji, centered
|     Espresso     |   <- heading-md, 2-line clamp
|                  |
|     Rs.90.00     |   <- price-lg, brand color
+------------------+
```

---

### 10.2 Button System

```
VARIANT     USAGE                STYLE
----------- -------------------- ------------------------------------------
primary     Charge / Pay         Brand bg, dark text, h-14 full-width
secondary   Hold, secondary CTA  Ghost: brand border + brand text
danger      Void, delete         Ghost: danger border + danger text
ghost       Subtle actions       No border, text-2, surface-3 on hover
icon        TopBar, inline       Circle 40px, surface-2 bg
numpad      Payment numpad keys  surface-2 bg, h-20 full-width, Outfit 700
```

Sizes:
- `sm`  — h-8  px-3  text-13
- `md`  — h-10 px-4  text-14
- `lg`  — h-12 px-6  text-15
- `xl`  — h-14 px-8  text-16  (primary CTA)
- `numpad` — h-20 w-full text-24 (payment keys)

All buttons: `active:scale-95` + `navigator.vibrate(8)` on press.

---

### 10.3 Order Line Item

```
+-----------------------------------------------------------+
|  [img] Espresso        [-]  2  [+]          Rs.180.00    |
|        + Oat milk, Hot                       [x remove]  |
+-----------------------------------------------------------+
```

- Swipe left (mobile) -> red [Remove] reveal action
- Tap item name -> modifier / note sheet opens
- Qty [-] turns red when at 1 (next tap removes)
- Quantity number animates on change: slide from above (increment) or below (decrement)
- Line total = `qty * price_unit` in integer cents, displayed as formatted currency

---

### 10.4 Status Pills

| Status      | Text             | Background        |
|-------------|------------------|-------------------|
| `open`      | `--warning`      | `--warning-bg`    |
| `held`      | `--info`         | `--info-bg`       |
| `paid`      | `--success`      | `--success-bg`    |
| `void`      | `--danger`       | `--danger-bg`     |
| `refunded`  | `--text-2`       | `--surface-3`     |
| `partial`   | `--brand-400`    | `--brand-glow`    |
| `syncing`   | `--warning`      | `--warning-bg`    |
| `pending`   | `--info`         | `--info-bg`       |

All pills: `rounded-full`, `uppercase`, `tracking-wider`, sizes sm / md / lg.

---

### 10.5 Numpad

```
Layout (3x4 grid):
  [7]  [8]  [9]
  [4]  [5]  [6]
  [1]  [2]  [3]
  [00] [0]  [<-]

Key dimensions:
  Desktop: h-16 full-width column, 3-col grid
  Mobile:  h-20 full-width column, 3-col grid (bigger targets)

Font: Outfit 700, 24px
Backspace key: brand color icon
On press: surface-3 flash (80ms) + vibrate(8ms)
```

---

### 10.6 Expandable Search Bar

- Trigger: TopBar icon OR `/` keyboard shortcut
- Animation: width 40px -> 320px, opacity 0 -> 1, duration 200ms
- Fuzzy search: Fuse.js on name, SKU, category (<100ms debounce)
- Search targets product data from Redis-backed `/api/products` cache
- Dropdown: top 6 results with image thumbnail, name, price
- Enter key: adds top result to cart
- Arrow keys: navigate results; Escape: close

---

### 10.7 Toast Notifications

```
Position: bottom-center (mobile) / top-right (desktop)

Types:
  success  -> green left border, checkmark icon
  error    -> red left border, X icon
  warning  -> amber left border, warning icon
  info     -> blue left border, info icon
  loading  -> spinner, replaced by success/error on resolve
  sync     -> blue, shows "Syncing 3 orders..." with progress

Animation: slide-in 200ms, hold 3s, slide-out 150ms
Stack: max 3 toasts, oldest auto-dismissed first
```

---

### 10.8 Modal & Bottom Sheet

Desktop -> centered modal, backdrop with blur (backdrop-blur-md)
Mobile  -> bottom sheet with drag handle + snap points

```tsx
// Bottom sheet snap points:
//   0%  = closed
//  50%  = half-screen (order summary preview)
//  92%  = near-fullscreen (checkout)

// Drag handle: 40x4px pill, surface-3, centered top
// Background: glass-bg, backdrop-filter blur
// Animation: spring (stiffness 400, damping 40)
// Dismiss: drag below 25% snap or tap backdrop
```

---

### 10.9 Offline Status Banner

```
+-------------------------------------------------------+
| [!] No internet  Working offline  2 orders pending    |
+-------------------------------------------------------+
```
- Amber bg, dark text
- Slides down from TopBar (40px height)
- On reconnect: swaps to green "Back online. Syncing..." -> hides after 2s
- Sync pending count badge on TopBar sync icon (sourced from Dexie pending count)

---

### 10.10 PWA Install Prompt

Shown after first 2 completed orders, or via Settings -> Install App:

```
+-----------------------------------------+
|  [phone icon]  Add POS to Home Screen   |
|  Works offline  Faster  No browser bar  |
|  [Not now]            [Install App ->]  |
+-----------------------------------------+
```

Slides in from bottom. Respects `beforeinstallprompt` event.

---

## 11. Motion & Micro-interactions

### Animation Reference Table

| Trigger                    | Animation                                         | Duration  | Easing      |
|----------------------------|---------------------------------------------------|-----------|-------------|
| App load                   | Staggered: TopBar then grid, fade + y=8->0        | 400ms     | ease-smooth |
| Category switch            | Grid cross-fade, tab indicator slide              | 200ms     | ease-snappy |
| Product tap (add to cart)  | Scale 0.94 -> 1.04 -> 1.0, brand border flash    | 180ms     | ease-bounce |
| Cart item enter            | Slide from right + fade in                        | 160ms     | ease-snappy |
| Cart item remove           | Slide left + height collapse to 0                 | 140ms     | ease-smooth |
| Quantity change            | Number: y -6->0 (inc) or +6->0 (dec)             | 120ms     | ease-snappy |
| Order total update         | Number count-up (framer-motion)                   | 300ms     | ease-smooth |
| Checkout modal open        | Slide up y=60->0, scale 0.98->1                   | 280ms     | ease-bounce |
| Payment method select      | Card spring pop, border glow                      | 200ms     | ease-bounce |
| Payment success            | Green flood from center + checkmark SVG draw      | 600ms     | ease-smooth |
| Form / PIN error           | Shake: x 0,-8,8,-4,4,0                           | 400ms     | ease-snappy |
| Hold order                 | Cart slides out-right, new cart from left         | 220ms     | ease-snappy |
| Offline banner enter       | Slide down from top                               | 200ms     | ease-snappy |
| Bottom sheet drag          | Spring follow touch, snap on release              | spring    | spring      |
| Sync complete              | Green flash badge + "Synced N orders"             | 300ms     | ease-smooth |
| Multi-terminal update      | Subtle pulse on order count badge                 | 200ms     | ease-bounce |

### Haptic Feedback

```ts
// lib/haptics.ts
export const haptic = {
  light:   () => navigator.vibrate?.(8),
  medium:  () => navigator.vibrate?.(15),
  heavy:   () => navigator.vibrate?.(30),
  error:   () => navigator.vibrate?.([10, 50, 10]),
  success: () => navigator.vibrate?.([10, 30, 10, 30, 20]),
};

// Usage map:
// Add to cart   -> light
// Remove item   -> medium
// Payment done  -> success pattern
// Error / PIN   -> error pattern
// Hold / Void   -> heavy
// Sync complete -> success pattern
```

### Reduced Motion

```tsx
// Wrap all animations:
import { useReducedMotion } from 'framer-motion';
const reduced = useReducedMotion();
// If true: skip transforms, use opacity-only fades
```

---

## 12. Touch & Input UX

### Touch Target Standards

| Element                   | Min Size          | Recommended         |
|---------------------------|-------------------|---------------------|
| All interactive elements  | 44x44px           | 48x48px             |
| Primary CTA (Charge, Pay) | 56px height       | 64px height         |
| Numpad keys               | 64px height       | 80px height         |
| Icon buttons (TopBar)     | 40x40px           | 44x44px             |
| Qty +/- buttons           | 44x44px           | 48x48px             |

For qty controls, add at least 8px hit slop around the visual button when dense layouts force smaller icon glyphs.

### Gesture Map

| Gesture               | Action                               | Component            |
|-----------------------|--------------------------------------|----------------------|
| Tap                   | Primary action                       | All interactive      |
| Long press (500ms)    | Product modifiers / context menu     | ProductCard          |
| Double-tap            | Quick +1 quantity                    | ProductCard          |
| Swipe left            | Reveal remove/void action            | Line item, Order row |
| Swipe right           | Dismiss                              | Toast notification   |
| Drag down             | Dismiss bottom sheet                 | Checkout, Drawers    |
| Pull to refresh       | Invalidate Redis cache, re-sync      | Product grid         |
| Pinch to zoom         | Disabled globally                    | All                  |

### Keyboard Shortcuts (Desktop / External KB)

```
/       -> Focus search bar
N       -> New / clear order
H       -> Hold current order
V       -> Void current order
C       -> Open checkout
Esc     -> Close modal / clear search
Tab     -> Navigate product grid
Enter   -> Add focused product to cart
Ctrl+Z  -> Undo last action (5s window)
?       -> Show keyboard shortcut overlay
1-9     -> Numpad digits when numpad is focused
```

### Scanner-First Search Behavior

- Auto-focus search input on POS launch for dedicated scanner terminals (configurable in Settings).
- Barcode scanner input uses 0ms debounce and bypasses fuzzy search.
- If exact barcode match is found: immediately add item to cart and clear search field.
- If multiple barcode matches are returned: open a compact disambiguation list with first item preselected.
- If no barcode match: show inline "Barcode not found" state with quick action to continue manual search.
- While scanner input stream is active, suppress non-critical keyboard shortcuts until scan completion.
- Play short success haptic/sound on add and error haptic/sound on not found.

### Input Field States

```
DEFAULT:  border: var(--border-2), bg: var(--surface-2)
FOCUS:    border: var(--brand-500), shadow: 0 0 0 3px var(--brand-glow)
ERROR:    border: var(--danger),    shadow: 0 0 0 3px rgba(239,68,68,0.20)
DISABLED: opacity: 0.5, cursor: not-allowed
```

---

## 13. Offline UX

### Feature Availability Matrix

| Feature                  | Online | Offline                              |
|--------------------------|--------|--------------------------------------|
| Browse products          | Live   | Cache (StaleWhileRevalidate)         |
| Add items to cart        | Yes    | Yes (local Zustand state)            |
| Create / hold orders     | Yes    | Yes (Dexie IndexedDB)                |
| Cash payment             | Yes    | Yes (queued, syncs later)            |
| Card / UPI payment       | Yes    | No (shows informative disabled state)|
| View today's orders      | Live   | IndexedDB cache                      |
| Dashboard / reports      | Live   | Cached with "last updated" timestamp |
| Sync products            | Yes    | Queued for next connection           |
| Multi-terminal updates   | Live   | Paused (WebSocket disconnected)      |

### Offline Visual System

```
Indicator location: TopBar right area

Online:  [green dot] LIVE
Offline: [amber dot] OFFLINE  +  amber banner below TopBar
Degraded: [blue dot] DEGRADED  +  "Network is slow — retrying..." helper text
Syncing: [spinner]  SYNCING...
Synced:  [green flash] Synced 3 orders  (disappears after 2s)
```

### Slow Network (Online but Degraded) Behavior

- Enter DEGRADED state when key API latency remains above 2s for 3 consecutive requests.
- Keep cashier flow available; do not force offline mode while network is still reachable.
- Disable duplicate taps on payment submit and show inline progress with deterministic copy:
  - "Sending to server..."
  - "Still working, please wait"
- Show a non-blocking retry hint after 5s with explicit action: Retry now.
- Transition back to LIVE after 3 consecutive healthy requests.
- If timeout threshold is crossed repeatedly, offer one-tap fallback: Save offline and sync automatically.

### Sync Worker Logic

```ts
// lib/sync.ts
export async function syncOrders() {
  const pending = await db.orders.where('status').equals('pending').toArray();

  for (const order of pending) {
    try {
      await fetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(order.payload)
      });
      await db.orders.update(order.id, { status: 'synced' });
    } catch (e) {
      // Exponential backoff: 5s -> 15s -> 60s -> 5min
      console.error('Retry later', e);
    }
  }
}
```

Payment methods when offline:
- Cash: fully enabled
- Card: grayed tile + lock icon + tooltip "Card payments require internet"
- UPI: grayed tile + lock icon + tooltip "UPI requires internet"

---

## 14. Backend Integration Layer

### Odoo JSON-RPC Client

```ts
// packages/lib/odoo-client.ts
// POST /web/dataset/call_kw
// Payload: { jsonrpc: "2.0", method: "call", params: { model, method, args, kwargs } }

export async function callKw(model: string, method: string, args: any[], kwargs = {}) {
  const session = await getSession(currentUser);   // from Redis
  const res = await fetch(`${process.env.ODOO_URL}/web/dataset/call_kw`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Cookie: session },
    body: JSON.stringify({
      jsonrpc: '2.0', method: 'call',
      params: { model, method, args, kwargs }
    })
  });
  const data = await res.json();
  if (data.error) throw new Error(data.error.message);
  return data.result;
}
```

### Redis Session Manager

```ts
// packages/lib/session.ts
import Redis from 'ioredis';

const redis = new Redis(process.env.REDIS_URL);

export async function setSession(user: string, cookie: string) {
  await redis.set(`odoo_session:${user}`, cookie, 'EX', 3600);
}

export async function getSession(user: string) {
  return await redis.get(`odoo_session:${user}`);
}
```

### Product Service (Redis Cache)

```ts
// Cache key: products:pos   TTL: 60 seconds
// Domain: [["available_in_pos","=",true]]
// On cache miss: call Odoo, store in Redis, return
// Pull-to-refresh: DEL products:pos → force re-fetch
```

### Rate Limiting (Redis-based)

```ts
// Per IP: 100 requests/minute
const key   = `rate:${ip}`;
const count = await redis.incr(key);
if (count === 1) await redis.expire(key, 60);
if (count > 100) throw new Error('Rate limit exceeded');
// UI shows: toast "Too many requests" + 60s countdown
```

### Odoo Configuration

```ini
; odoo.conf
[options]
workers             = 4
proxy_mode          = True
limit_memory_soft   = 2147483648
limit_memory_hard   = 2684354560
max_cron_threads    = 1
```

---

## 15. Order Engine

### Cart Data Model

All prices in integer cents to prevent floating-point errors:

```ts
// price_unit = 9000  → Rs.90.00
// total      = 18000 → Rs.180.00
interface CartItem {
  id:          string;
  product_id:  number;
  qty:         number;
  price_unit:  number;   // integer cents
  total:       number;   // qty * price_unit
}
```

### Order Builder

```ts
// packages/lib/order-builder.ts
import { v4 as uuid } from 'uuid';

export function buildOrder(cart: CartItem[], sessionId: number, paymentMethodId: number) {
  const uid   = uuid();
  const lines = cart.map(item => [0, 0, {
    product_id: item.product_id,
    qty:        item.qty,
    price_unit: item.price_unit
  }]);
  const total = cart.reduce((sum, i) => sum + i.qty * i.price_unit, 0);

  return {
    data: {
      uid,
      name:           `Order-${Date.now()}`,
      amount_total:   total,
      amount_paid:    total,
      amount_tax:     0,       // computed by tax engine
      lines,
      statement_ids:  [[0, 0, { amount: total, payment_method_id: paymentMethodId }]],
      pos_session_id: sessionId
    }
  };
}
```

### Tax Engine (Odoo-Compatible)

```ts
// lib/tax.ts
// DISPLAY-ONLY helper for cart UX.
// Final payable/tax authority stays with Odoo create_from_ui.
// Never persist frontend tax computation as accounting truth.
export function computeTaxes(lines: CartItem[], taxesMap: Record<number, Tax[]>) {
  let totalTax = 0;
  const computed = lines.map(l => {
    const taxes = taxesMap[l.product_id] || [];
    let taxAmount = 0;
    for (const t of taxes) {
      if (t.amount_type === 'percent') {
        taxAmount += (l.price_unit * l.qty) * (t.amount / 100);
      }
    }
    totalTax += taxAmount;
    return { ...l, taxAmount };
  });
  return { computed, totalTax };
}
```

Hardening rule: build order payload with correct `tax_ids` on lines, set `amount_tax` as non-authoritative at client side, and let Odoo return final totals.

### Idempotency Guard

```ts
// Prevent duplicate orders on retry / offline sync
// Redis key: order:{uid}
// Store uid -> odoo_order_id mapping; do not depend only on short TTL.
export async function ensureIdempotent(uid: string) {
  const exists = await redis.get(`order:${uid}`);
  if (exists) throw new Error('Duplicate order');
  await redis.set(`order:${uid}`, '1', 'EX', 3600);
}
// UI: show lightweight info state — "Order already synced" + view in order history
```

### Inventory Locking (Oversell Prevention)

```ts
// Advisory only (optional UX hint).
// Authoritative stock/session/tax validation must remain in Odoo create_from_ui.
// Never reject final billing exclusively from frontend lock/pre-check.
```

### Payment Webhook Reconciliation

```ts
// Flow: Gateway → POST /api/webhooks/payment → BFF
// 1. Verify gateway signature
// 2. Match order via uid
// 3. Update Odoo pos.order status to "paid"
// 4. Trigger receipt generation
export async function handleWebhook(event: WebhookEvent) {
  const { orderId, status, signature } = event;
  verifySignature(signature);
  if (status === 'paid') {
    await callKw('pos.order', 'action_pos_order_paid', [[orderId]], {});
  }
}
```

---

## 16. Security & Auth

### Authentication Flow

```
1. POST /api/auth/login  → Odoo /web/session/authenticate
2. Extract Set-Cookie header
3. Store in Redis: odoo_session:{user}  TTL 1hr
4. Return httpOnly cookie to browser
5. All subsequent BFF requests: lookup Redis → attach to Odoo call
```

### Security Hardening

- **Helmet.js**: security headers (X-Frame-Options, CSP, HSTS)
- **Disable X-Powered-By**: no tech fingerprinting
- **Input sanitization**: all user inputs sanitized before Odoo calls
- **Audit logs**: every manager action logged with user ID + timestamp
- **Rate limiting**: 100 req/min per IP via Redis (see §14)
- **TLS**: Nginx terminates SSL, enforces HTTPS-only
- **Secrets**: all credentials in env vars, never in frontend bundles

---

## 17. Observability & Health

### Health Endpoints

```
GET /health  → liveness: app is running
GET /ready   → readiness: Odoo reachable + Redis connected + DB OK
```

Both return `{ status: "ok"|"degraded", checks: { odoo, redis, db } }`.

Readiness/health should report a degraded reason code for slow upstream dependencies, for example:
- `gateway_slow`
- `odoo_latency_high`
- `redis_latency_high`

### Logging (pino)

```ts
// Structured JSON logs — compatible with Loki, CloudWatch, Datadog
logger.info({ route: '/api/orders', latency: 120, orderId: 'xxx' });
logger.error({ error: err.message, stack: err.stack });
```

### Metrics & Tracing

- **Prometheus**: request counts, latency histograms, error rates
- **OpenTelemetry**: distributed traces — BFF → Odoo → Redis spans
- **Grafana**: dashboards for latency, throughput, sync queue depth

---

## 18. Accessibility

### WCAG 2.1 AA Requirements

- **Color contrast:** Normal text min 4.5:1, large text min 3:1
- **Touch targets:** Minimum 44x44px across all interactive elements
- **Focus rings:** `outline: 2px solid var(--brand-500); outline-offset: 3px` on all interactive elements
- **Keyboard:** All flows completable without mouse or touch
- **Screen readers:** All icons have `aria-label`, modals trap focus with `focus-trap-react`
- **Status announcements:** `aria-live="polite"` container for toasts + order total changes
- **Semantic HTML:** `<button>` not `<div onClick>`, `<ul><li>` for lists, `<nav>` / `<main>` / `<aside>`

### Customer Display Accessibility

- Customer-facing screen must maintain minimum 7:1 contrast for totals and payment outcomes.
- Primary amount text must be readable from 1.5 to 2 meters distance on common POS tablets.
- Avoid motion-heavy backgrounds; prefer calm transitions and high-legibility numeric focus.
- Announce payment outcomes with redundant cues: text + icon + color.
- Ensure idle screen uses subtle movement and periodic layout shift to minimize burn-in risk.
- Never expose internal error details, stack traces, or manager-only controls on customer screen.

### ARIA Roles

```tsx
<main aria-label="POS Register">
<aside aria-label="Current Order" role="complementary">
<section aria-label="Products" role="grid">
<div role="status" aria-live="polite" aria-atomic="true">  {/* toasts */}
<dialog aria-modal="true" aria-labelledby="modal-title">   {/* modals */}
```

### Reduced Motion

All animations behind `prefers-reduced-motion: reduce` check. If reduced: opacity transitions only, no transforms or movement.

---

## 19. Performance Budget

| Metric                 | Target     | Measurement Tool       |
|------------------------|------------|------------------------|
| First Contentful Paint | < 1.2s     | Lighthouse             |
| Largest Contentful Paint | < 2.0s   | Lighthouse             |
| Time to Interactive    | < 2.5s     | Lighthouse             |
| Cumulative Layout Shift| < 0.1      | Lighthouse             |
| Initial JS bundle (gz) | < 180kb    | next build output      |
| Cart update latency    | < 16ms     | React DevTools Profiler|
| Add-to-cart tap->visual| < 50ms     | Manual testing         |
| PWA Lighthouse score   | >= 95      | Lighthouse             |
| Product load (cached)  | < 200ms    | Chrome DevTools        |
| Order submit (online)  | < 800ms    | k6 load test           |

### Key Optimizations

```tsx
// 1. Code-split heavy screens
const Dashboard = dynamic(() => import('./Dashboard'), { ssr: false });
const CheckoutModal = dynamic(() => import('./CheckoutModal'));

// 2. Optimize images
<Image src={product.image} width={80} height={80} loading="lazy" />

// 3. Virtual list for large catalogs (>100 items)
import { FixedSizeGrid } from 'react-window';

// 4. Memoize product cards
const ProductCard = React.memo(ProductCardComponent,
  (prev, next) => prev.id === next.id && prev.quantity === next.quantity
);

// 5. Granular Zustand selectors (avoid full-store re-renders)
const total = usePOSStore(state => state.currentOrder.total);

// 6. Fonts preloaded via next/font (zero layout shift)
// 7. Skeleton cards shown immediately while products load
// 8. Redis product cache (TTL 60s) eliminates cold Odoo queries
```

### Load Testing (k6)

```js
// infra/scripts/load-test.js
import http from 'k6/http';
export default function () {
  http.get('http://localhost:3000/api/products');
}
// Run: k6 run --vus 50 --duration 30s load-test.js
// Target: p95 latency < 500ms at 50 concurrent users
```

---

## 20. Dark / Light Mode

```tsx
// app/providers/ThemeProvider.tsx
type Theme = 'dark' | 'light' | 'system';

// Stored in: localStorage key 'pos-theme'
// Applied as: data-theme="dark" | data-theme="light" on <html>
// System mode: window.matchMedia('(prefers-color-scheme: dark)') listener
// Transition: background-color 200ms, color 200ms on :root
```

Toggle in Settings:
- Dark (default for POS — best contrast in bright retail environments)
- Light (for back-office, low-light rooms)
- System (follows OS preference)

All CSS variables are defined for both modes (Section 6). No flash on initial load: script in `<head>` reads localStorage and sets `data-theme` before paint.

---

## 21. File & Folder Structure

```
pos-system/
├── apps/
│   └── web/                             # Next.js PWA
│       ├── app/
│       │   ├── layout.tsx               <- Root layout, PWA meta, font vars, providers
│       │   ├── globals.css              <- Design tokens, CSS reset
│       │   ├── (pos)/
│       │   │   ├── layout.tsx           <- POS shell: TopBar, NavRail, offline banner
│       │   │   ├── page.tsx             <- Main register: product grid + order panel
│       │   │   ├── checkout/
│       │   │   │   └── page.tsx         <- Payment flow (full-screen)
│       │   │   └── orders/
│       │   │       └── page.tsx         <- Open / Held / History
│       │   ├── (back-office)/
│       │   │   ├── layout.tsx
│       │   │   ├── dashboard/page.tsx
│       │   │   ├── inventory/page.tsx
│       │   │   ├── reports/page.tsx
│       │   │   └── settings/page.tsx
│       │   └── api/                     <- BFF: all Odoo + Redis calls here
│       │       ├── auth/route.ts        <- Login → Odoo authenticate
│       │       ├── products/route.ts    <- Redis cache → Odoo product fetch
│       │       ├── orders/route.ts      <- Idempotency → Odoo order create
│       │       ├── orders/[id]/route.ts <- Order detail, update, void
│       │       ├── webhooks/
│       │       │   └── payment/route.ts <- Payment gateway webhook handler
│       │       └── health/route.ts      <- /health + /ready endpoints
│       │
│       ├── components/
│       │   ├── pos/
│       │   │   ├── TopBar.tsx
│       │   │   ├── NavRail.tsx
│       │   │   ├── CategoryTabs.tsx
│       │   │   ├── ProductGrid.tsx
│       │   │   ├── ProductCard.tsx
│       │   │   ├── OrderPanel.tsx
│       │   │   ├── OrderLineItem.tsx
│       │   │   ├── CheckoutModal.tsx
│       │   │   ├── payment/
│       │   │   │   ├── CardPayment.tsx
│       │   │   │   ├── CashPayment.tsx
│       │   │   │   ├── UPIPayment.tsx
│       │   │   │   └── SplitPayment.tsx
│       │   │   ├── SuccessScreen.tsx
│       │   │   ├── HoldOrderModal.tsx
│       │   │   └── SearchBar.tsx
│       │   ├── ui/
│       │   │   ├── Button.tsx
│       │   │   ├── Badge.tsx
│       │   │   ├── StatusPill.tsx
│       │   │   ├── Modal.tsx
│       │   │   ├── BottomSheet.tsx
│       │   │   ├── Toast.tsx
│       │   │   ├── Numpad.tsx
│       │   │   ├── Input.tsx
│       │   │   ├── Spinner.tsx
│       │   │   ├── Skeleton.tsx
│       │   │   ├── OfflineBanner.tsx
│       │   │   └── PWAInstallPrompt.tsx
│       │   └── back-office/
│       │       ├── MetricCard.tsx
│       │       ├── RevenueChart.tsx
│       │       ├── TopProductsChart.tsx
│       │       ├── TransactionTable.tsx
│       │       └── InventoryTable.tsx
│       │
│       ├── store/
│       │   ├── pos.ts        <- Zustand: active cart, current order, session
│       │   ├── orders.ts     <- Zustand: all orders, held orders
│       │   └── ui.ts         <- Zustand: modal state, theme, online status
│       │
│       ├── hooks/
│       │   ├── useLongPress.ts
│       │   ├── useSwipe.ts
│       │   ├── useOnline.ts
│       │   ├── useWebSocket.ts      <- Multi-terminal realtime sync
│       │   ├── useKeyboardShortcuts.ts
│       │   ├── useHaptic.ts
│       │   └── usePWAInstall.ts
│       │
│       └── public/
│           ├── manifest.json
│           ├── sw.js
│           ├── icons/
│           └── splash/
│
├── packages/
│   ├── lib/
│   │   ├── odoo-client.ts     <- JSON-RPC client (server-side only)
│   │   ├── session.ts         <- Redis session manager
│   │   ├── offline-queue.ts   <- Dexie.js IndexedDB schema + queue ops
│   │   ├── sync.ts            <- syncOrders() + exponential backoff
│   │   ├── order-builder.ts   <- buildOrder() + cart → Odoo payload
│   │   ├── tax.ts             <- computeTaxes() Odoo-compatible engine
│   │   ├── idempotency.ts     <- ensureIdempotent() Redis guard
│   │   ├── rate-limit.ts      <- Redis sliding window rate limiter
│   │   ├── inventory-lock.ts  <- Redis NX lock for oversell prevention
│   │   ├── haptics.ts
│   │   ├── printer.ts         <- ESC/POS receipt printer
│   │   └── search.ts          <- Fuse.js config
│   ├── store/                 <- Shared Zustand stores
│   └── types/                 <- Shared TypeScript types
│
└── infra/
    ├── nginx/
    │   ├── nginx.conf         <- HTTP→HTTPS redirect + proxy
    │   └── nginx-tls.conf     <- TLS termination config
    ├── docker/
    │   ├── docker-compose.yml        <- Local dev
    │   └── docker-compose.prod.yml   <- Production
    └── scripts/
        ├── backup.sh          <- Daily pg_dump → S3
        ├── restore.sh         <- DR restore procedure
        └── load-test.js       <- k6 script
```

---

## 22. Infrastructure & Deployment

### Docker Compose

```yaml
version: '3.9'
services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: posdb
      POSTGRES_USER: odoo
      POSTGRES_PASSWORD: odoo
    volumes:
      - pgdata:/var/lib/postgresql/data

  odoo:
    image: odoo:17
    depends_on: [postgres]
    ports: ["8069:8069"]
    environment:
      HOST: postgres
      USER: odoo
      PASSWORD: odoo
    volumes:
      - ./odoo.conf:/etc/odoo/odoo.conf

  redis:
    image: redis:7
    ports: ["6379:6379"]

  nextjs:
    build: ./apps/web
    ports: ["3000:3000"]
    env_file: .env
    depends_on: [odoo, redis]

volumes:
  pgdata:
```

### Nginx — TLS Production Config

```nginx
server {
  listen 80;
  return 301 https://$host$request_uri;
}

server {
  listen 443 ssl;
  ssl_certificate     /etc/ssl/cert.pem;
  ssl_certificate_key /etc/ssl/key.pem;

  # Next.js frontend
  location / {
    proxy_pass http://nextjs:3000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
  }

  # Odoo long-polling (WebSocket)
  location /longpolling {
    proxy_pass http://odoo:8072;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
  }

  # Odoo direct access (back-office only, restrict in production)
  location /odoo {
    proxy_pass http://odoo:8069;
    proxy_set_header X-Forwarded-Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
  }
}
```

### CI/CD Pipeline

```
Steps:
1. Lint (ESLint + TypeScript)
2. Typecheck (tsc --noEmit)
3. Tests (unit + integration)
4. Build (next build)
5. Docker image build + push
6. Deploy (docker-compose pull && up -d)
```

### Backup Strategy

- **Daily**: `pg_dump posdb | gzip` → S3 (30-day retention)
- **WAL archiving**: continuous, point-in-time recovery
- **Redis**: RDB snapshots every 5 minutes

### Disaster Recovery

```
1. Restore PostgreSQL from latest S3 dump
2. docker-compose up -d (services auto-restart)
3. Re-sync pending orders from Dexie IndexedDB on each terminal
4. Verify /ready endpoint returns healthy
```

---

## 23. Implementation Checklist

### Architecture & Backend
- [ ] Monorepo structure scaffolded (apps/, packages/, infra/)
- [ ] `.env` configured (ODOO_URL, ODOO_DB, REDIS_URL — server-side only)
- [ ] Odoo 17 running with `workers=4`, `proxy_mode=True`
- [ ] Redis 7 running and reachable
- [ ] Odoo JSON-RPC client (`packages/lib/odoo-client.ts`)
- [ ] Redis session manager (`setSession` / `getSession`)
- [ ] Product cache (Redis key `products:pos`, TTL 60s)
- [ ] Rate limiter (Redis sliding window, 100 req/min/IP)
- [ ] `/health` and `/ready` endpoints implemented

### Order Engine
- [ ] Cart uses integer cents (no floating-point math)
- [ ] `buildOrder()` produces Odoo-compatible payload
- [ ] Tax engine handles `price_include` / `price_exclude`
- [ ] Idempotency guard (`order:{uid}` Redis key, TTL 1hr)
- [ ] Inventory lock (`lock:product:{id}` Redis NX, 5s)
- [ ] Payment webhook handler with signature verification
- [ ] Webhook reconciles payment → Odoo `pos.order`

### PWA
- [ ] `next-pwa` installed and configured with runtime caching
- [ ] `manifest.json` with all icon sizes and shortcuts
- [ ] iOS splash screens generated (`npx pwa-asset-generator`)
- [ ] Apple meta tags (`apple-mobile-web-app-capable` etc.)
- [ ] Offline fallback page at `/offline`
- [ ] Dexie.js IndexedDB schema (orders: id, status, createdAt)
- [ ] Background Sync API registration (`order-sync`)
- [ ] `syncOrders()` worker with exponential backoff
- [ ] Install prompt component with `beforeinstallprompt`
- [ ] PWA Lighthouse score >= 95

### Realtime & Offline
- [ ] WebSocket server subscribed to Redis `pos_channel`
- [ ] `useWebSocket` hook broadcasts to all terminals on order create
- [ ] Offline banner shows pending sync count from Dexie
- [ ] Card/UPI disabled with informative tooltip when offline
- [ ] Pull-to-refresh invalidates Redis product cache

### Responsive / All Devices
- [ ] Tested: iPhone SE, iPhone 15 Pro, iPad mini, iPad Pro, Galaxy Tab S, desktop 1280, desktop 1920
- [ ] Mobile: bottom sheet order panel, 2-col product grid
- [ ] Tablet portrait: 60/40 split layout
- [ ] Tablet landscape / desktop: 3-column with nav rail
- [ ] Both portrait and landscape work correctly
- [ ] No horizontal scroll on any breakpoint

### UX Quality
- [ ] All critical actions reachable in <= 2 taps
- [ ] Offline state clearly communicated at all times
- [ ] Empty states for all lists and views
- [ ] Loading skeletons for all async-loaded data
- [ ] Error states have recovery actions
- [ ] Undo available for destructive actions (5s window)
- [ ] Keyboard shortcuts functional on desktop
- [ ] Haptic feedback on all interactions (where supported)
- [ ] Hold & recall flow complete
- [ ] Manager PIN override flow complete (logged to Odoo)

### Accessibility
- [ ] All touch targets >= 44x44px (verified)
- [ ] All interactive elements keyboard-accessible
- [ ] All images have alt text
- [ ] All icons have aria-label
- [ ] Modal focus trapping implemented
- [ ] aria-live regions for dynamic content
- [ ] Tested with VoiceOver (iOS) and TalkBack (Android)
- [ ] Colour contrast WCAG AA verified (all text)
- [ ] Reduced motion respected

### Performance
- [ ] LCP < 2s on simulated 4G mobile (Lighthouse)
- [ ] CLS < 0.1 (no layout shifts)
- [ ] Product grid virtualised for catalogs > 100 items
- [ ] All images use next/image
- [ ] Heavy routes dynamically imported
- [ ] Fonts preloaded via next/font
- [ ] Zustand selectors granular (no unnecessary re-renders)
- [ ] k6 load test passes: p95 < 500ms at 50 VUs

### Security
- [ ] Helmet.js configured
- [ ] All secrets in server-side env vars only
- [ ] Input sanitization on all BFF inputs
- [ ] Audit log for all manager actions
- [ ] TLS enforced in production (Nginx)
- [ ] Rate limiting active

### Infrastructure
- [ ] Docker Compose runs all 4 services (postgres, odoo, redis, nextjs)
- [ ] Nginx TLS config with longpolling proxy
- [ ] CI/CD pipeline: lint → typecheck → test → build → deploy
- [ ] Daily DB dump to S3 configured
- [ ] WAL archiving enabled
- [ ] Disaster recovery runbook tested

---

*Document v3.0 — POS System UI/UX + Architecture Spec — April 2026*
*Covers: Design System · PWA · All Devices · UX Flows · Components · Accessibility · Performance · Odoo Integration · Redis · Auth · Order Engine · Observability · Deployment*
