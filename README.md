# CAFE POS System

A **Point of Sale (POS)** system for cafes and restaurants, built with **Django**, **PostgreSQL**, and **Django REST Framework**. It supports staff-driven order taking, QR-code table ordering by customers, a phone-based loyalty program, GST-compliant billing, and Razorpay online payments — with security-hardened, server-authoritative business logic.

---

## Features

### Ordering
- **Staff POS** — create orders, add items, apply discounts, take payment.
- **QR table ordering** — a customer scans the QR on their table, the table is auto-detected (no re-selection), browses the menu, and checks out **without logging in**.
- **Kitchen Display System (KDS)** — live board with drag-and-drop tickets across *Pending → In Progress → Ready → Served*.
- **Order tracking** — customers get a live wait/tracking screen after ordering.

### Loyalty program
- First-time customers are registered by **phone number**.
- **Earn:** 10% of the amount paid is credited as points (e.g. ₹190 → 19 points, ₹250 → 25 points).
- **Redeem:** 1 point = ₹1 off the bill.
- **Earn XOR redeem:** an order that redeems points earns nothing — you either spend points or earn them, never both on the same purchase.
- Points are **reserved at order creation** and **restored automatically** if the order is cancelled or refunded, so the same points can't be double-spent (e.g. via the browser Back button).

### Billing & payments
- **GST 18%** on every bill, split into **9% CGST + 9% SGST**, shown as separate line items.
- **Razorpay** online payments via the native checkout modal, with **HMAC-SHA256 signature verification** on every transaction (test keys supported out of the box).
- **Refunds** — reverse the Razorpay payment, restore loyalty points and stock, and free the table, with a double-refund guard.
- **Invoices** — a printable GST invoice is generated for every purchase (public, UUID-addressed URL).
- **Transactions ledger** — admin view of all paid/refunded orders with collected / refunded / net / GST totals.
- **Customer history** — per-customer purchase history and loyalty balance.

### Platform
- **Role-based access** — custom user model (UUID PK) with `admin`, `staff`, and `kitchen` roles.
- **RESTful API** — DRF endpoints with JWT authentication and Swagger/OpenAPI docs.
- **Table & floor management**, product/inventory management, and analytics dashboards.

---

## Security

Business-critical logic is **server-authoritative** — the frontend can display totals, but it never decides them:

- **Prices come from the database**, not the client. Quantities are coerced to positive integers; discounts are clamped to a valid range server-side.
- **GST and loyalty math** run on the server (`apps/orders/services.py` + the `Order` model), never trusted from the request body.
- **Payments** are only accepted after Razorpay signature verification.
- **DOM-XSS hardening** — a single global `esc()` helper escapes any user/DB text before it enters `innerHTML` across all templates.
- **API authorization** — DRF permission classes gate every viewset (`IsAdminUser`, custom `IsAdminOrReadOnly`); staff pages use a `StaffRequiredMixin`. Sensitive fields (e.g. `is_staff`) are read-only in serializers to prevent privilege escalation.
- **PII protection** — the loyalty lookup endpoint is per-IP throttled and returns only points + first name.
- **Fail-closed config** — `DEBUG` defaults to `False`; the app refuses to boot with an insecure `SECRET_KEY` outside DEBUG. JWT token blacklisting is enabled.

> Do not commit `.env`. Set a strong `SECRET_KEY`, use a strong DB password, and enable SSL/TLS in production.

---

## Quick Start

### Prerequisites
- **Python 3.10+**
- **PostgreSQL 12+**
- **Git**

### Installation

```bash
# 1. Clone
git clone <repository-url>
cd Cafe-POS

# 2. Virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate      # Linux/Mac

# 3. Dependencies
cd backend
pip install -r requirements.txt

# 4. Database (PostgreSQL on localhost:5433)
psql -U postgres -h localhost -p 5433 -f ../database/init_database.sql

# 5. Environment file — see "Configuration" below
cp .env.example .env          # then edit it

# 6. Migrate & create an admin
python manage.py migrate
python manage.py createsuperuser

# 7. Run
python manage.py runserver 0.0.0.0:8000
```

Backend runs at **http://localhost:8000**.

---

## Configuration

Edit `backend/.env`:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Django secret — must be strong/unique outside DEBUG. |
| `DEBUG` | `True` for local development only (defaults to `False`). |
| `DATABASE_PASSWORD` | Your PostgreSQL password. |
| `RAZORPAY_KEY_ID` | Razorpay key id (test: `rzp_test_...`). |
| `RAZORPAY_KEY_SECRET` | Razorpay key secret. |

Razorpay runs in test mode with the test keys — no real money moves. Use a test card / test UPI in the checkout modal.

---

## Accessing the Application

- **Staff dashboard / POS:** http://localhost:8000/dashboard/
- **Kitchen display:** http://localhost:8000/staff/kitchen-display/
- **Admin panel:** http://localhost:8000/admin
- **API docs (Swagger):** http://localhost:8000/api/docs/
- **API docs (ReDoc):** http://localhost:8000/api/redoc/

**Customer flow:** scan a table QR → `/table/<token>/order/` (auto-detects the table) → menu → `/customer/checkout/` → pay with Razorpay or cash → invoice + live order tracking.

### Key API endpoints (`/api/v1/`)
- Products: `/api/v1/products/products/`
- Orders: `/api/v1/orders/`
- Customers: `/api/v1/customers/`
- Users: `/api/v1/users/`

---

## Project Structure

```
backend/
├── apps/
│   ├── users/            # Custom user model, auth, RBAC
│   ├── products/         # Products, categories, inventory (IsAdminOrReadOnly)
│   ├── orders/           # Orders, GST, loyalty, payments, refunds
│   │   ├── models.py         # Order (GST_RATE, cgst/sgst, invoice_number)
│   │   ├── services.py       # Loyalty + stock business rules (earn/redeem/reserve/refund)
│   │   └── razorpay_service.py  # Razorpay checkout + signature verification + refunds
│   ├── customers/        # Customer records & loyalty balances
│   ├── tables/           # Floors, tables, QR tokens
│   ├── analytics/        # Reports & dashboards
│   ├── audit/            # Security event logging
│   └── frontend/
│       ├── views/            # Server-rendered views, split by domain (see below)
│       └── urls.py
├── templates/            # "Amber & Oak" server-rendered UI
├── cafe_project/         # Django settings (fail-closed) & config
├── manage.py
└── requirements.txt

database/
├── init_database.sql     # Schema
└── generate_database.py  # Sample-data generator
```

### Modular view layer
The frontend view layer is a **package split by domain** — no monolith. `urls.py` is unchanged because `views/__init__.py` re-exports every view:

```
apps/frontend/views/
├── __init__.py       # re-exports all views (urls.py sees `views.X` unchanged)
├── common.py         # shared imports, StaffRequiredMixin, helpers
├── auth.py           dashboard.py    analytics.py
├── products.py       users.py        customers.py
├── kitchen.py        tables.py
├── customer.py       # public QR ordering, checkout, loyalty, payment, tracking
└── orders.py         # staff order create/pay/refund, invoice, transactions
```

Business rules (loyalty, stock) live only in `apps/orders/services.py` — views call the services, they never re-implement the logic.

---

## Common Commands

```bash
python manage.py migrate                 # apply migrations
python manage.py createsuperuser         # create an admin
python manage.py check                   # system checks
python manage.py collectstatic --noinput # static files
python manage.py runserver               # dev server
python ../database/generate_database.py  # sample data
```

Test/dev users (only when `DEBUG=True`):
```bash
python manage.py create_test_user --password <strong-password>
```

---

## Tech Stack

- **Django 4.2** + **Django REST Framework**
- **PostgreSQL**
- **SimpleJWT** (JWT auth + token blacklist)
- **Razorpay** (payments)
- **qrcode** (table QR generation)
- Server-rendered templates (Lora + Work Sans, "Amber & Oak" theme)

See `backend/requirements.txt` for the full pinned list. Keep dependencies patched:
```bash
pip install -r requirements.txt --upgrade
```

---

## Troubleshooting

**PostgreSQL connection error** — confirm Postgres is up on `localhost:5433`:
```bash
pg_isready -h localhost -p 5433
```

**Database missing** — create it, then re-run the schema:
```bash
createdb -U postgres -h localhost -p 5433 CAFE
psql -U postgres -h localhost -p 5433 -f database/init_database.sql
```

**Port 8000 in use** — run on another port:
```bash
python manage.py runserver 0.0.0.0:8001
```

**App refuses to start / SECRET_KEY error** — this is intentional (fail-closed). Set a strong `SECRET_KEY` in `.env`, or set `DEBUG=True` for local development.

---

**Last Updated:** July 2026
