# SmartBill AI POS — Billing Software

A beginner-friendly Flask web application with a modern Point of Sale layout.

## Features
- Dashboard with today's revenue, invoice count, product and customer totals
- POS billing screen with multiple products and quantities
- Product and customer management
- Invoice history and downloadable PDF invoice
- Basic GST split: CGST + SGST for same-state customers, IGST for interstate customers
- Automatic stock deduction after successful invoice creation
- AI/ML starter analytics:
  - Linear Regression sales trend forecast
  - Co-purchased product pair suggestions
  - 7-day inventory demand estimate based on last 30 days
  - Customer spend ranking
  - Isolation Forest unusual-invoice screening

## Install on Windows
1. Install Python 3.10+ from https://www.python.org/downloads/
2. Extract this ZIP folder.
3. Open the extracted `SmartBill_AI_POS` folder in VS Code.
4. Open Terminal > New Terminal.
5. Run:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
flask --app app init-db
flask --app app seed-demo
```

6. Edit `.env` and change `SECRET_KEY` and `ADMIN_PASSWORD`.
7. Open this URL once to create the admin account:
   `http://127.0.0.1:5000/setup`
8. Run:
```powershell
flask --app app run
```
9. Open `http://127.0.0.1:5000/login` and sign in using the credentials in `.env`.

## Default demo credentials
Username: `admin`
Password: `ChangeMe123!`
Change these in `.env` before using the app. The setup route only creates the first user; it returns 404 after an account exists.

## Configure your business
Edit `.env`:
- `SHOP_NAME`: business name
- `SHOP_GSTIN`: your GSTIN
- `SHOP_STATE_CODE`: two-digit state code for the business
- `ADMIN_USERNAME` and `ADMIN_PASSWORD`: first administrator login

## Important GST and commercial-use notice
This is a learning/prototyping starter, not a legally certified GST product. The simplified tax logic uses the configured shop state code versus the customer's state code. Real GST treatment depends on registration, place of supply, supply type, HSN/SAC, applicable tax rate, invoice particulars, credit/debit notes, e-invoicing/e-way bill applicability and current law. Product prices in this starter are treated as taxable values before GST. Get a GST professional to validate the system before issuing real tax invoices.

## AI/ML limitations
These are baseline models and heuristics, not guaranteed forecasts or proof of fraud. They require enough accurate historical records. A flagged invoice must be manually reviewed. The demand estimate does not yet include supplier lead time, seasonality or safety stock.

## Before commercial deployment
This ZIP is a local development starter. Before exposing it to the internet or using it commercially, add and test:
- Production WSGI server, HTTPS, secure cookies, rate limiting and security headers
- Proper role-based access control, MFA, password reset and audit logs
- PostgreSQL, schema migrations, backups and restore tests
- Idempotent billing, refunds, returns, credit/debit notes and payment gateway integration
- Full GST compliance review and applicable government integrations
- Automated tests, monitoring, error reporting and privacy/retention controls
- Remove or disable the `/setup` route
