# ROBO DIGITAL COMPUTERS — Office Quotation System (Django)

A Django + SQLite office quotation application for quoting **Camera**, **Desktop**, and **Printer** equipment to customers.

## Features
- **Admin-Managed Catalog, Materials, Prices & Product Discount Rules** (`/admin/catalog`):
  - Pre-seeded **Camera**, **Desktop**, and **Printer** categories with sample items, materials/specs, and Indian Rupee (`₹`) prices.
  - Admin sets the **Default Selected Category** and updates item **Material**, **Price**, and **Product Discount Rule (%)**.
- **Staff Authentication & Admin-Only Staff Creation** (`/admin/staff`):
  - Django authentication with username and password.
  - Only Admins can create staff accounts or enable/disable access.
- **Customer Quote Builder & PDF Export** (`/quotes/new`, `/quotes/<id>/print`, `/quotes/<id>/pdf`):
  - Staff create multi-item customer quotes with per-product discount clamping and optional extra quote discount.
  - Generates clean customer PDF quotations via `fpdf2` (without internal "Prepared By" staff details).

## Quick Start

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:5000
```

Then open `http://127.0.0.1:5000`.

### Default Accounts
- **Admin**: `admin` / `admin123`
- **Staff**: `staff1` / `staff123`

## Run Tests

```powershell
.\.venv\Scripts\python.exe manage.py test
```
