# NeoYatra — Multi-Tenant School Transport Management System (v1.0.1)

[![NeoYatra CI](https://github.com/DivyanshuDubey10/School-Transport-Management-System/actions/workflows/ci.yml/badge.svg)](https://github.com/DivyanshuDubey10/School-Transport-Management-System/actions/workflows/ci.yml)

A full-stack multi-tenant web application built to manage school bus transport, student routes, daily attendance, pickup change requests, and live GPS bus tracking.

Built with **React 18 + TypeScript + Vite 8** for the frontend and **FastAPI + PostgreSQL + Alembic** for the backend.

---

## Core Capabilities

### 1. Multi-Tenant Authentication & Role Portals
- School-scoped login (`school_code`, defaulting to `DEFAULT` only in non-production; required when `ENVIRONMENT=production`):
  - **Admin Portal**: manage students, parents, buses, routes, pickup requests, dashboard KPIs, fleet map, and user password resets.
  - **Parent Portal**: view assigned child transport details, fee status, attendance history, live bus tracking map, and submit pickup change requests.
  - **Driver Portal**: view assigned bus students, mark daily Present/Absent attendance, start/stop trips, and broadcast live GPS telemetry.
- Security controls: `bcrypt` password hashing (12 rounds), HS256 JWT bearer tokens via `PyJWT`, bounded global/auth/telemetry rate limiting & account lockout, 1 MB request body size cap, strict HTTP security headers & CSP (`script-src 'self'`), parameterized SQL with `ILIKE` wildcard escaping, fail-closed tenant verification, and SHA-256 single-use password reset tokens.

### 2. Live Bus Tracking (Leaflet + OpenStreetMap)
- Uses OpenStreetMap + Leaflet (`LiveMap`) with HTML-escaped popups/markers.
- **Admin Fleet Map**: monitors all school buses, route waypoints, and GPS quality/staleness indicators (>45s UTC threshold).
- **Parent Tracking**: tracks an assigned child's bus once coordinates exist (displays waiting status until an active GPS fix arrives).
- **Driver Trip Mode**: broadcasts device coordinates via the browser Geolocation API (`navigator.geolocation.watchPosition`) over HTTPS/localhost when the driver tab stays active in the foreground, using monotonic `trip_sequence` ordering and idempotent `client_event_id` telemetry ingestion (`POST /api/v1/tracking/event`). *(Backgrounded tabs or locked mobile screens may pause browser geolocation until foregrounded.)*

### 3. Student, Parent, Bus, Route & Attendance Operations
- Tenant-isolated CRUD across schools (`school_id` scoped in DAL queries and database foreign keys).
- Daily bus attendance tracking and student-level history views.
- Pickup change request workflow (`Pending` -> `Approved` / `Rejected`) with audit logging.

---

## Current Scope (v1.0.1)

- **Multi-Tenant Isolation:** Row-level `school_id` scoping in the DAL, composite foreign keys and unique constraints across tenant tables, and fail-closed JWT tenant validation.
- **Database Migrations:** Base schema bootstrap plus Alembic revisions `0001`–`0005` (`school`, multi-tenant core tables, `route_stop` / `school_service_area`, `trips` / telemetry, and `retention_policy` / `audit_log`).
- **Mobile-Native Dual-Mode UI:** Responsive app-like mobile layouts (`<lg` bottom navigation, segmented map/dashboard switchers, card lists, bottom-sheet modals) paired with full desktop layouts, plus Light/Dark mode with zero-flash pre-hydration (`/theme-init.js`).
- **Security Hardening:** `PyJWT` (HS256 bearer auth), memory-bounded global/auth/telemetry rate limits, cached `/health` DB pings, trusted-proxy IP parsing opt-in, 1 MB body cap (including chunked streams), HTTP security headers & strict CSP (`vercel.json` + FastAPI middleware), and `ILIKE` wildcard escaping.
- **Upgraded Frontend Toolchain (`v1.0.1`):** `vite` `8.4.4` (Rolldown `codeSplitting.groups`), `@vitejs/plugin-react` `6.3.1`, and `react-router-dom` `7.18.8` (keeping `react`/`react-dom` `18.3.1` and `tailwindcss` `3.4.x`), with `0` `npm audit` vulnerabilities.
- **CI Pipeline (`.github/workflows/ci.yml`):** 3 parallel GitHub Actions jobs — `backend-tests` (Python 3.12 + Postgres 16 + Alembic head check + `pytest`), `frontend-build` (Node 22 + `tsc`/`vite build` + demo-string bundle guard), and `dependency-audit` (`pip-audit` + strict `npm audit --audit-level=high`).

---

## Tech Stack & Database Schema

- **Frontend**: React 18, TypeScript, Vite 8 (Rolldown), React Router 7, Tailwind CSS 3, Leaflet, TanStack Query, Recharts, Lucide Icons, Axios (`/api/v1`).
- **Backend**: Python 3, FastAPI, Uvicorn, Alembic + SQLAlchemy (migrations), `psycopg2` (`ThreadedConnectionPool` with `40001`/`40P01` concurrency retry), `PyJWT` (JWT), `bcrypt`.
- **PostgreSQL Schema (16 application tables via base init + Alembic `0001`–`0005`, plus `alembic_version`)**:
  - Core tenant & operations (9): `school`, `admin`, `parent`, `route`, `bus`, `student`, `attendance`, `transport_change_request`, `user_settings`
  - Geospatial & live tracking (5): `route_stop`, `school_service_area`, `trips`, `bus_telemetry_events`, `bus_live_location`
  - Compliance & governance (2): `retention_policy`, `audit_log`

---

## Project Structure

```text
School-Transport-Management-System/
├── backend/
│   ├── alembic/                  # Alembic config & migrations (0001 -> 0005)
│   ├── routers/                  # FastAPI /api/v1 routers (auth, students, parents, buses, routes, attendance, dashboard, requests, tracking)
│   ├── middleware/               # Auth dependencies, rate limiter, psycopg2 retry decorator
│   ├── tests/                    # Pytest security, multi-tenancy, GPS & hardening suites
│   ├── database.py               # ThreadedConnectionPool, Alembic upgrade runner, opt-in dev demo seeding
│   ├── dal.py                    # Multi-tenant Data Access Layer
│   ├── security.py               # Password hashing, JWT & client IP validation helpers
│   ├── reset_db.py               # Development-only database reset utility
│   ├── main.py                   # FastAPI app factory, security/rate/body middleware, /health, maintenance worker
│   ├── requirements.txt          # Backend Python dependencies (includes alembic & sqlalchemy)
│   └── .env.example              # Backend environment configuration template
├── frontend/
│   ├── public/                   # Static assets (_redirects, theme-init.js)
│   ├── src/
│   │   ├── api/                  # Axios /api/v1 API clients
│   │   ├── components/           # Layout, tables, modals, ThemeToggle & LiveMap (Leaflet)
│   │   ├── context/              # AuthContext & ThemeContext
│   │   ├── pages/                # Admin, Parent & Driver portal views
│   │   └── App.tsx               # Client router & protected routes
│   ├── package.json
│   └── vite.config.ts
├── requirements.txt              # Root Python dependencies (synced with backend/requirements.txt)
└── README.md
```

---

## Running Locally

### Prerequisites
- Node.js (`^20.19.0` or `>=22.12.0`; CI uses Node `22`)
- Python (`3.10+`; CI uses Python `3.12`)
- PostgreSQL running locally (or a PostgreSQL connection URL)

### Step 1: Backend Setup

1. Create and activate a virtual environment, then install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   ```

2. Create your environment file from the template:
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
   Configure `DB_*` (or `DATABASE_URL`) in `backend/.env`. For initial local development with sample accounts/routes, set `ENVIRONMENT=development` and `ENABLE_DEMO_SEED=true`.

3. Start the FastAPI server:
   ```powershell
   $env:PYTHONPATH="backend"
   uvicorn main:app --reload --port 8000
   ```
   - Canonical API base URL: `http://localhost:8000/api/v1`
   - Minimal health check: `http://localhost:8000/health`
   - Interactive OpenAPI docs (`http://localhost:8000/docs`) are enabled in `development` and automatically disabled in `production` unless `ENABLE_API_DOCS=true`.

### Step 2: Frontend Setup

1. Install dependencies and run the Vite dev server:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
2. Open `http://localhost:5173`. Set `VITE_API_URL` (e.g., `http://localhost:8000/api/v1`) in `frontend/.env` when pointing to a remote backend.

---

## Development Seed Credentials

Demo records are **never** seeded when `ENVIRONMENT=production`. In non-production (`ENVIRONMENT=development` and `ENABLE_DEMO_SEED=true`), `seed_demo_data()` inserts sample accounts under school code `DEFAULT` (never overwriting existing passwords):

| Role | School Code | Username | Password |
|---|---|---|---|
| **Admin** | `DEFAULT` | `admin` | `admin123` |
| **Parent** | `DEFAULT` | `parent` / `parent1` | `parent123` |
| **Driver** | `DEFAULT` | `driver` / `driver1` | `driver123` |

---

## Running Tests

`backend/tests/conftest.py` blocks remote database URLs from `backend/.env` by default (forcing loopback `DB_HOST` unless `ALLOW_REMOTE_TEST_DB=true` is explicitly set) and resets in-memory rate-limit and `/health` caches around every test.

```powershell
$env:PYTHONPATH="backend"
pytest -v --tb=short
```

Production build check for the frontend:
```powershell
cd frontend
npm run build
```

---

## Known Limitations (v1.0.1)

- **Foreground-Only Browser GPS:** Driver live tracking uses `navigator.geolocation.watchPosition` and may pause when the browser tab is backgrounded or the phone screen is locked.
- **Password Reset Email Delivery Not Wired:** `/forgot-password` generates and hashes reset tokens securely, but outbound email delivery is not configured yet (users currently request resets via their school administrator).
- **Schema-Only Stop Geofencing:** `route_stop` radius metadata exists in the database schema (`0003`), while automated stop-arrival geofence alerts are not yet implemented.
- **Single-Process In-Memory Rate Limiting:** Rate-limit buckets are memory-bounded per Python worker; deploy Redis-backed shared limits before scaling past one backend worker (and place a WAF/CDN such as Cloudflare in front of the API for volumetric DDoS protection).
- **`localStorage` JWT Storage:** Bearer tokens are stored in `localStorage` (hardened with React escaping, `escapeHtml()` in Leaflet popups, and a strict `script-src 'self'` CSP, though `HttpOnly` cookies remain a stronger future option).
