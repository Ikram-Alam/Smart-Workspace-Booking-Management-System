# AGENTS.md – Rules for the AI coding agent

You are building **WorkSpace**, a university design-patterns project. Read `implementation.md`, `patterns.md` and `ui-design.md` before writing code.

## How to work
1. Build **one phase at a time** from `implementation.md` section 8. Stop at the end of each phase, run the app, and tell me what to test.
2. Do not add features outside the scope in section 1.
3. Keep code simple and readable; this is a student project that I must explain in a viva. Comments should be short and explain *why*.
4. Prefer fewer files and plain functions outside `app/patterns/`.

## Non-negotiable
- The six patterns live in `app/patterns/` as real classes (see `patterns.md`) and are all used by `services/booking_service.py`. Never replace them with simple functions or if/else.
- Add a docstring at the top of each pattern file: pattern name, problem solved, where used.
- Production DB is Postgres (`DATABASE_URL`); SQLite only for local dev. Never write to the local filesystem at runtime (Vercel is read-only).
- Use `NullPool` for the SQLAlchemy engine.
- Use CDN assets only (Tailwind, Alpine, Lucide, Chart.js); no npm build.
- Passwords hashed with bcrypt; JWT in httpOnly cookie; admin routes protected with `require_admin`.
- Money is PKR, show with thousands separators.
- No `alert()`; use toasts and modals.
- Double-booking must be impossible (overlap query in a transaction); back-to-back bookings are allowed.

## UI
Follow `ui-design.md` exactly: dark glassmorphism theme, gradient brand, responsive, empty states, skeleton loaders, toasts. The UI must look premium on both desktop and mobile.

## Definition of done per phase
- App starts with `uvicorn app.main:app --reload`
- No unhandled exceptions in the happy path
- Relevant tests in `tests/test_patterns.py` pass (`pytest`)
- Short summary of files created/changed

## Demo accounts (seeded)
- admin@workspace.com / admin123
- sara@example.com / member123 (Premium)
- ali@example.com / member123 (Basic)
