# ui-design.md – Look & Feel

Goal: looks like a modern SaaS product (think Linear / Stripe / Notion), not a university form. No build step: Tailwind CDN + Alpine.js + Lucide + Chart.js.

## 1. CDN includes (in `base.html`)

```html
<script src="https://cdn.tailwindcss.com"></script>
<script defer src="https://cdn.jsdelivr.net/npm/alpinejs@3.14.1/dist/cdn.min.js"></script>
<script src="https://unpkg.com/lucide@latest"></script>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3"></script>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/css/custom.css">
```
Tailwind config inline: `fontFamily.sans = ['Plus Jakarta Sans']`, extend colors with `brand`.

## 2. Design tokens

| Token | Value |
|---|---|
| Brand gradient | `from-indigo-500 via-violet-500 to-fuchsia-500` |
| Background (dark default) | `#0B0B14` with soft radial glows (indigo top-left, fuchsia bottom-right) |
| Surface (cards) | `bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl` (glassmorphism) |
| Text | `slate-100` primary, `slate-400` secondary |
| Success / Warning / Danger | emerald-400 / amber-400 / rose-400 |
| Radius | `rounded-2xl` cards, `rounded-xl` buttons/inputs |
| Shadow | `shadow-[0_0_40px_-10px_rgba(99,102,241,0.5)]` glow on primary elements |
| Font | Plus Jakarta Sans; mono for booking codes/prices |

Include a **dark/light toggle** (Alpine + `localStorage`, `class="dark"` on `<html>`). Dark is default. Define light-mode surfaces too (`bg-white border-slate-200`).

## 3. Layout

- **Public pages:** floating glass navbar (logo, links, Login / Get started button).
- **App pages:** left sidebar (collapsible on mobile) + top bar with search, notification bell (unread badge), avatar menu. Admin gets extra sidebar section.
- Max content width 1280px, generous spacing (`p-6`/`gap-6`).
- Mobile first: sidebar becomes a bottom sheet / hamburger; cards stack.

## 4. Page-by-page

**Landing**
- Hero: big gradient headline "Book your perfect workspace in seconds", sub-text, two CTAs, floating glass cards (animated with CSS `float` keyframes) showing a mini booking card + price chip.
- Stats strip (e.g. 40+ desks, 5 rooms, 24/7).
- Feature grid (6 cards with Lucide icons).
- Workspace types showcase (Desk / Room / Office / Hall cards with gradient images).
- Pricing plans (Basic / Premium highlighted "Most popular" / Business) with glow border on Premium.
- Footer.

**Explore**
- Filter chips (All, Desk, Meeting Room, Private Office, Hall), capacity slider, search box (Alpine filtering client-side).
- Card grid: gradient cover (generated per type, no external images needed) + big icon, name, floor badge, capacity, price/hour, "Book now" button. Hover: lift + glow.
- Skeleton loaders while fetching.

**Workspace detail + booking widget**
- Left: info, amenities chips, location breadcrumb (Building › Floor 2 › Room A).
- Right (sticky): booking card, with date picker, start/end time, add-on toggle chips (Projector, Refreshments…), **live price breakdown** that updates via `fetch('/api/bookings/preview')` (debounced). Shows discount row in green with plan badge ("Premium −10%").
- Availability bar: a horizontal 8:00–20:00 timeline showing booked slots in rose, free in emerald.
- Conflict → inline red message, never `alert()`.

**Checkout**
- Stepper (Details → Payment → Done).
- Provider selector (2 cards: Provider A / Provider B), "Simulate outcome" segmented control (Success / Failed / Pending), Pay button with spinner.
- Result screen: animated check (SVG stroke animation) or red cross; confetti on success (tiny canvas-confetti CDN is optional).

**My bookings**
- Tabs: Upcoming / Past / Cancelled. Rows as cards with status pill (CONFIRMED green, PENDING amber, CANCELLED rose), code in mono, buttons: Invoice, Cancel (confirm modal built with Alpine).

**Membership**
- 3 plan cards, current plan marked; upgrade button; usage progress bar.

**Notifications**
- Timeline list with icon by kind, unread dot, "Mark all read". Bell dropdown shows latest 5.

**Admin dashboard**
- 4 stat cards (users, today's bookings, active members, monthly revenue) with small trend badges.
- Line chart: bookings last 14 days. Doughnut: bookings by workspace type. Bar: revenue per plan/week. Table: latest bookings.
- Chart.js with gradient fills, rounded bars, transparent grid.

**Admin workspaces**
- Expandable **tree view** (Building → Floors → Spaces) with chevrons, per-group totals (capacity/units from Composite), add/edit/delete modals.

**Pattern demo (the showpiece)**
- Hero line: "One booking. Six patterns."
- "Run demo" button → vertical animated timeline; each step card slides in (150 ms stagger) with a colored pattern badge (Composite, Factory, Decorator, Strategy, Adapter, Observer), the detail text from `/api/demo/run`, and a code-file chip like `app/patterns/strategy.py`.
- Final card: result summary (total, status, notifications created).

## 5. Reusable components (Jinja2 macros in `templates/components.html`)

`stat_card`, `status_pill`, `workspace_card`, `plan_card`, `empty_state`, `modal`, `toast`, `skeleton`, `pattern_badge`.

Toasts: Alpine store, top-right, auto-dismiss 3.5 s.

## 6. Motion & polish

- Page fade-in (`opacity-0 → 100`, 300 ms), card hover lift (`hover:-translate-y-1 transition`).
- Animated gradient border on Premium plan (CSS conic-gradient keyframes in `custom.css`).
- Buttons: gradient background, `active:scale-95`, loading spinner state.
- Respect `prefers-reduced-motion`.
- Empty states with an icon and a CTA, never blank pages.
- Accessible: visible focus rings, labels on inputs, contrast ≥ 4.5:1.

## 7. `custom.css` essentials

```css
body{background:#0B0B14;}
.bg-glow{position:fixed;inset:0;z-index:-1;pointer-events:none;
  background:radial-gradient(600px circle at 10% 0%,rgba(99,102,241,.25),transparent 60%),
             radial-gradient(500px circle at 90% 100%,rgba(217,70,239,.18),transparent 60%);}
.glass{background:rgba(255,255,255,.05);backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,.1);border-radius:1rem;}
.float{animation:float 6s ease-in-out infinite;}
@keyframes float{50%{transform:translateY(-12px)}}
.gradient-text{background:linear-gradient(90deg,#818cf8,#c084fc,#f0abfc);-webkit-background-clip:text;color:transparent;}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important;}}
```
