# Backend

Django REST Framework API with PostgreSQL configuration. Current implemented foundation includes branches, samities, members, loan products, loan applications, loan accounts, installment schedules, repayment receipts, and repayment allocations.

## Local development

After starting PostgreSQL and installing requirements:

```powershell
python manage.py makemigrations core
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Health check: `GET http://localhost:8000/api/health/`

## Authenticated API routes

- `GET /api/branches/`
- `GET, POST, PUT, PATCH, DELETE /api/samities/`
- `GET, POST, PUT, PATCH, DELETE /api/members/`
- `GET, POST, PUT, PATCH, DELETE /api/loan-products/`
- `GET, POST /api/loan-applications/`
- `POST /api/loan-applications/{id}/approve/`
- `POST /api/loan-applications/{id}/reject/` (requires a reason in `note`)
- `POST /api/loan-applications/{id}/disburse/` (optional `disbursed_on` as YYYY-MM-DD)
- `GET /api/loan-accounts/` (includes installment schedule)
- `POST /api/loan-accounts/{id}/collect/`

Repayment collection JSON fields: `receipt_no`, `amount`, `received_on`, `payment_channel` (cash/bank/bkash/nagad/other), and optional `reference`. Collections allocate to oldest outstanding installments, interest first, then principal. Each allocation is stored for traceability.

Search uses `?search=...`; filters are available for branch, member, status, product, frequency, and calculation method where configured.

## Important accounting and safety limitations

This is a development-stage workflow, not a production-ready microfinance core. Loan disbursement and repayment endpoints currently create operational records but are **not yet integrated with a balanced double-entry general ledger, cashbook, bank reconciliation, reversals, or teller close**. Do not use for real money until those controls are implemented and independently reconciled.

The current API uses basic authenticated-user permissions only. It does not yet enforce branch-scoped access, maker-checker separation, immutable audit trails, receipt cancellation/reversal controls, or MFA. A reviewer must not approve their own application in the production policy. Do not expose this API publicly or enter real member identities or financial transactions.
