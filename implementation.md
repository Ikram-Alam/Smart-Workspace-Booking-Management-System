# WorkSpace – Implementation Plan

> Smart Workspace Booking & Management System
> University project • Focus: **6 design patterns** (Factory, Adapter, Composite, Strategy, Observer, Decorator)
> Stack: **FastAPI + Jinja2 + Tailwind (CDN) + Alpine.js + SQLAlchemy** • Deploy: **Vercel** + **Neon Postgres**

**Read these companion files too:** `AGENTS.md` (rules), `patterns.md` (pattern code), `ui-design.md` (look & feel).

---

## 1. Scope (keep it small, make it pretty)

This is a design-patterns course project. The patterns must be clearly visible in real code, and the UI must look impressive. Everything else stays minimal.

**In scope**
- Two roles: `member` and `admin` (no separate staff role)
- Register / login (JWT in httpOnly cookie)
- Workspace tree: Building → Floor → Desk / Meeting Room / Private Office / Conference Hall
- Browse + book a workspace for a date/time range, with double-booking prevention
- Add-ons (projector, refreshments, whiteboard, video conferencing)
- Membership plans with discounts
- Simulated payment (success / failed / pending) + invoice page
- In-app notifications
- Admin dashboard with stats and charts
- A **"Pattern Demo" page** that shows all 6 patterns working in one booking (great for the viva)

**Out of scope:** real payment gateway, real email/SMS, reviews, staff dashboard, file uploads, multi-tenant.

---

## 2. Tech stack and why

| Layer | Choice | Reason |
|---|---|---|
| Backend | FastAPI | Required; easy Vercel deploy |
| Templates | Jinja2 (server-rendered) | One deployable app, no separate frontend build |
| Styling | Tailwind via CDN | No build step, fast to make a beautiful UI |
| Interactivity | Alpine.js + fetch() | Light, no bundler |
| Charts | Chart.js (CDN) | Admin analytics |
| Icons | Lucide (CDN) | Clean icons |
| ORM | SQLAlchemy 2.x | Standard |
| DB | **Neon Postgres** in production, **SQLite** locally | Vercel has no persistent disk, so SQLite will NOT persist there |
| Auth | JWT (python-jose) + passlib/bcrypt, stored in httpOnly cookie | Simple server-rendered auth |

> Why not React? A separate frontend doubles deployment and setup work. Jinja2 + Tailwind + Alpine can still look like a modern SaaS product.

---

## 3. Project structure

```
workspace/
├── api/
│   └── index.py              # Vercel entry: `from app.main import app`
├── app/
│   ├── main.py               # FastAPI app, router includes, template setup
│   ├── config.py             # settings (DATABASE_URL, SECRET_KEY)
│   ├── database.py           # engine, SessionLocal, Base, get_db
│   ├── models.py             # all SQLAlchemy models
│   ├── schemas.py            # Pydantic models
│   ├── auth.py               # hashing, JWT, get_current_user, require_admin
│   ├── seed.py               # demo data (building tree, plans, add-ons, users)
│   ├── patterns/             # <-- THE HEART OF THE PROJECT
│   │   ├── factory.py        # BookingFactory + booking classes
│   │   ├── adapter.py        # PaymentAdapter + 2 mock providers
│   │   ├── composite.py      # WorkspaceComponent, Leaf, Group
│   │   ├── strategy.py       # PricingStrategy classes
│   │   ├── observer.py       # EventBus + observers
│   │   └── decorator.py      # BookingCost decorators (add-ons)
│   ├── services/
│   │   ├── booking_service.py   # orchestrates ALL 6 patterns
│   │   └── analytics_service.py
│   ├── routers/
│   │   ├── pages.py          # HTML pages (Jinja2)
│   │   ├── auth_routes.py
│   │   ├── workspaces.py     # JSON API
│   │   ├── bookings.py       # JSON API
│   │   ├── admin.py
│   │   └── demo.py           # pattern demo endpoint
│   └── templates/
│       ├── base.html
│       ├── landing.html, login.html, register.html
│       ├── explore.html, workspace_detail.html, checkout.html
│       ├── my_bookings.html, membership.html, notifications.html, invoice.html
│       ├── admin/ (dashboard.html, workspaces.html, bookings.html, plans.html)
│       └── pattern_demo.html
├── public/                   # static assets (Vercel serves /public automatically)
│   └── css/custom.css
├── tests/
│   └── test_patterns.py      # one small test per pattern
├── requirements.txt
├── vercel.json
├── .env.example
└── README.md
```

---

## 4. Database (7 tables)

```
users:            id, name, email, password_hash, role('member'|'admin'), plan_id→membership_plans, created_at
membership_plans: id, name, monthly_price, discount_percent, strategy_key('basic'|'premium'|'business'|'student')
workspace_nodes:  id, name, node_type('building'|'floor'|'desk'|'meeting_room'|'private_office'|'conference_hall'),
                  parent_id→workspace_nodes (self-reference = Composite), capacity, price, price_unit('hour'|'day'),
                  description, image_url, is_active
addons:           id, name, price, key('projector'|'refreshments'|'whiteboard'|'video_conf')
bookings:         id, code, user_id, workspace_id, booking_type, start_time, end_time,
                  status('PENDING_APPROVAL'|'CONFIRMED'|'CANCELLED'),
                  subtotal, discount, total, created_at
booking_addons:   booking_id, addon_id
payments:         id, booking_id, provider, amount, status('SUCCESS'|'FAILED'|'PENDING'|'REFUNDED'), reference, created_at
notifications:    id, user_id, message, kind, is_read, created_at
```

`workspace_nodes.parent_id` is what makes the Composite pattern real: building and floors are groups, the rest are leaves.

**Double-booking rule (overlap check):**
```python
# a conflict exists if an existing non-cancelled booking satisfies:
existing.start_time < new_end and existing.end_time > new_start
```
For a group node (floor/building), a booking is not allowed; only leaves are bookable.

---

## 5. How the six patterns connect (single booking flow)

`services/booking_service.py → create_booking()` is the one function that uses all six:

```
1. COMPOSITE : resolve workspace via the tree (leaf bookable, floor/building not) and get its path "Building > Floor 2 > Room A"
2. FACTORY   : BookingFactory.create(type, ...) → DeskBooking | RoomBooking | OfficeBooking | HallBooking
               (each has its own rules: min duration, hourly vs daily, hall needs admin approval)
3. DECORATOR : wrap the base cost with chosen add-ons → Projector(Refreshments(base))
4. STRATEGY  : pick PricingStrategy from user's plan → discount on the subtotal
5. ADAPTER   : PaymentAdapter.process_payment(amount) → provider A or B (mock)
6. OBSERVER  : event_bus.publish("booking.confirmed", booking) → notify customer, admin, log
```

Full code skeletons are in `patterns.md`. **Do not simplify the patterns into "just functions"; keep the classes, as the course grades the patterns.**

---

## 6. Pages and routes

### Public
| Route | Page |
|---|---|
| `GET /` | Landing page (hero, features, pricing plans, CTA) |
| `GET /login`, `POST /login` | Login |
| `GET /register`, `POST /register` | Register |

### Member (login required)
| Route | Page |
|---|---|
| `GET /explore` | Workspace cards with filters (type, capacity, floor), search |
| `GET /workspaces/{id}` | Detail + booking widget (date, start, end, add-ons, live price preview) |
| `POST /api/bookings/preview` | Returns live price breakdown (uses Factory + Decorator + Strategy, **no save**) |
| `POST /api/bookings` | Create booking + payment |
| `GET /checkout/{booking_id}` | Payment step (choose provider A/B, simulate outcome) |
| `GET /my-bookings` | List + cancel |
| `GET /invoice/{booking_id}` | Printable invoice |
| `GET /membership` | Plans, upgrade |
| `GET /notifications` | List, mark read |

### Admin
| Route | Page |
|---|---|
| `GET /admin` | Dashboard: stat cards + charts |
| `GET /admin/workspaces` | CRUD of the tree (show it as an expandable tree = Composite) |
| `GET /admin/bookings` | All bookings, approve hall requests, cancel |
| `GET /admin/plans` | CRUD membership plans |

### Demo
| Route | Page |
|---|---|
| `GET /pattern-demo` | Step-by-step visual of one booking showing each of the 6 patterns firing |

### JSON API (used by Alpine fetch)
`GET /api/workspaces`, `GET /api/workspaces/{id}/availability?date=`, `POST /api/bookings/preview`, `POST /api/bookings`, `POST /api/bookings/{id}/cancel`, `POST /api/payments/{booking_id}`, `GET /api/notifications`, `POST /api/notifications/{id}/read`, `GET /api/admin/stats`, `GET /api/demo/run`.

---

## 7. Vercel deployment (important)

`vercel.json`
```json
{
  "functions": {
    "app/main.py": { "includeFiles": "app/templates/**" }
  }
}
```

Vercel detects the FastAPI app in `app/main.py` and routes requests to it. Do not add a catch-all rewrite to `/api/index`; Vercel passes the rewritten path to FastAPI, which then cannot match routes such as `/`.

`requirements.txt` (pin loosely)
```
fastapi
uvicorn
jinja2
sqlalchemy>=2
psycopg[binary]
psycopg2-binary
python-jose[cryptography]
passlib[bcrypt]
bcrypt==4.0.1
python-multipart
pydantic-settings
```

Rules for Vercel:
1. **Never rely on local files or SQLite in production.** Use `DATABASE_URL` pointing to Neon (free tier).
2. Create tables with `Base.metadata.create_all()` on startup and run `seed.py` once (e.g. a protected `/admin/seed` endpoint or run locally against the Neon URL).
3. Use `NullPool` for the SQLAlchemy engine in serverless: `create_engine(url, poolclass=NullPool)`.
4. Static files go in `public/` (Vercel serves them at `/css/custom.css`); do not mount `public/` with FastAPI. Everything else (Tailwind, Alpine, Chart.js, fonts) comes from CDNs.
5. Environment variables in Vercel dashboard: `DATABASE_URL`, `SECRET_KEY`.
6. The Observer's `EventBus` lives in memory per request, which is fine because every notification is persisted to the `notifications` table.
7. The Vercel Python/FastAPI setup changes over time; if the build fails, check the current Vercel docs for FastAPI before changing the code structure.

Local dev: `uvicorn app.main:app --reload` with `DATABASE_URL=sqlite:///./dev.db`.

---

## 8. Build phases (give these to the AI one at a time)

Each phase ends in something runnable. Test it before moving on.

### Phase 1 – Foundation
- Project skeleton, `config.py`, `database.py`, `models.py` (all 7 tables)
- `auth.py`: register, login, logout, cookie JWT, `get_current_user`, `require_admin`
- `base.html` layout (navbar, theme, fonts) + landing, login, register pages
- `seed.py`: 1 admin, 2 members, 3 plans, 1 building / 3 floors / ~12 workspaces, 4 add-ons
- ✅ Done when: can register, login, see role-aware navbar.

### Phase 2 – Composite + Factory + workspaces
- `patterns/composite.py`; build tree from `workspace_nodes`
- `/explore` and `/workspaces/{id}` pages
- `patterns/factory.py`; availability endpoint with overlap check
- Admin workspace tree page
- ✅ Done when: tree prints correctly (floor total capacity, total hourly revenue potential) and availability works.

### Phase 3 – Decorator + Strategy + pricing preview
- `patterns/decorator.py`, `patterns/strategy.py`
- `POST /api/bookings/preview` and the live price breakdown in the booking widget
- Membership page (assign plan to user)
- ✅ Done when: changing add-ons or plan changes the price live.

### Phase 4 – Adapter + Observer + checkout
- `patterns/adapter.py` (2 mock providers), `patterns/observer.py`
- `booking_service.create_booking()` orchestrating all six
- Checkout, payment results, invoice, notifications page (+ bell badge)
- Cancel booking → refund + notification
- ✅ Done when: one booking triggers all six patterns end to end.

### Phase 5 – Admin + demo + polish
- Admin dashboard stats + Chart.js charts, bookings management, hall approvals, plans CRUD
- `/pattern-demo` page
- `tests/test_patterns.py`
- UI polish pass (animations, empty states, loading, responsive)
- Deploy to Vercel, write README
- ✅ Done when: deployed URL works, demo page runs.

---

## 9. Pattern demo page (for viva)

`GET /api/demo/run` runs a fake booking ("Premium member, Meeting Room A, 2h, projector + refreshments") and returns a log of steps:

```json
[
 {"pattern":"Composite","detail":"Resolved: WorkSpace HQ > Floor 2 > Meeting Room A"},
 {"pattern":"Factory","detail":"Created RoomBooking (hourly, min 1h)"},
 {"pattern":"Decorator","detail":"4000 → +500 projector → +800 refreshments = 5300"},
 {"pattern":"Strategy","detail":"PremiumStrategy: -10% = -530 → 4770"},
 {"pattern":"Adapter","detail":"PaymentAdapter → ProviderA.make_transaction(4770 PKR) OK"},
 {"pattern":"Observer","detail":"Notified: customer, admin, audit log"}
]
```
`pattern_demo.html` shows this as an animated vertical timeline with a "Run demo" button. Each step card has the pattern name badge and a small "view source" link to the file.

---

## 10. Testing (small)

`tests/test_patterns.py`, one or two asserts per pattern:
- Factory returns the right class per type; hall booking starts as `PENDING_APPROVAL`
- Decorator: base 4000 + projector 500 + refreshments 800 = 5300
- Strategy: Premium 10% of 5300 = 530
- Composite: floor capacity equals the sum of children
- Adapter: both providers return the same normalized `PaymentResult`
- Observer: publishing an event calls all subscribed observers
- Overlap: overlapping booking rejected, back-to-back booking (12:00 end / 12:00 start) allowed

---

## 11. Definition of done

- [ ] All 6 patterns exist as separate files under `app/patterns/` and are used in `booking_service.py`
- [ ] Member can register, browse, book, pay, cancel
- [ ] Admin can manage workspaces/plans and see analytics
- [ ] `/pattern-demo` works
- [ ] UI follows `ui-design.md` and is responsive
- [ ] Deployed on Vercel with Neon DB
- [ ] README with screenshots, pattern table, and UML class diagram for each pattern (can be Mermaid)
