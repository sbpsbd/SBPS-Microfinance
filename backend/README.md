# Backend

Django REST Framework API with PostgreSQL configuration. The development foundation includes member and samity management, loan products/applications/disbursement schedules/repayments, savings products/accounts/transactions, chart of accounts, and draft/posted journal entries.

## Local development

After starting PostgreSQL and installing requirements:

```powershell
python manage.py makemigrations core
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Health check: `GET http://localhost:8000/api/health/`

## API routes (authentication required)

- Members and groups: `/api/branches/`, `/api/samities/`, `/api/members/`
- Loans: `/api/loan-products/`, `/api/loan-applications/`, `/api/loan-accounts/`
- Loan actions: `POST /api/loan-applications/{id}/approve/`, `reject/`, `disburse/`; `POST /api/loan-accounts/{id}/collect/`
- Savings: `/api/savings-products/`, `/api/savings-accounts/`
- Savings transaction: `POST /api/savings-accounts/{id}/transact/`
- General ledger setup: `/api/chart-of-accounts/`
- Journals: `/api/journal-entries/`; `POST /api/journal-entries/{id}/post/`

Savings transaction JSON: `transaction_no`, `transaction_type` (deposit/withdrawal), `amount`, `transaction_date`, `channel` (cash/bank/bkash/nagad/other), optional `reference`. Withdrawals are blocked if the product disallows withdrawals, funds are insufficient, or the minimum balance would be breached. Savings balance is calculated from the transaction history.

Journal entry JSON example:

```json
{
  "voucher_no": "JV-0001",
  "entry_date": "2026-11-28",
  "narration": "Opening journal test",
  "lines": [
    {"account": 1, "debit": "1000.00", "credit": "0.00", "description": "Cash"},
    {"account": 2, "debit": "0.00", "credit": "1000.00", "description": "Capital"}
  ]
}
```

Create a draft journal, then post it using the `post` action. Posting requires at least two lines, positive balanced debit and credit totals, and active account codes. Posted entries cannot be edited through the API.

## Important limitations

This is development code and has not yet been run or independently tested. Savings deposits/withdrawals and loan disbursements/repayments are **not automatically posted to the general ledger**. There is no cashbook/bankbook, bank reconciliation, teller close, reversal workflow, automated savings-interest accrual, trial balance, or financial statements yet. Do not use this code for live member data or real money.

Basic authenticated-user permissions are in place, but branch-scoped access, fine-grained role permissions, full maker-checker enforcement, immutable audit trails, MFA, idempotency protection, and production security hardening are outstanding. Do not expose this API publicly.


## Financial reports (authenticated, posted journals only)

- `GET /api/reports/trial-balance/?date_to=2026-06-30`: cumulative debit/credit balances through the selected date.
- `GET /api/reports/income-expenditure/?date_from=2025-07-01&date_to=2026-06-30`: income, expenditure and surplus/deficit for the period.
- `GET /api/reports/balance-sheet/?date_to=2026-06-30`: cumulative assets, liabilities, equity and current-period surplus through the selected date.
- `GET /api/reports/account-ledger/?account_id=1&date_from=2025-07-01&date_to=2026-06-30`: selected account's posted journal movements and running debit-minus-credit balance.
- `GET /api/reports/cashbook/?account_id=1&date_from=2025-07-01&date_to=2026-06-30`: same ledger view for a cash or bank account selected from the chart of accounts.

The trial balance and balance sheet use cumulative posted journal entries through `date_to`. The income/expenditure report and ledger/cashbook use the requested date range. Draft journals and operational loan/savings transactions are excluded until they are posted through a controlled accounting integration.

## Reporting limitations

Reports are only as complete as the posted journal entries and chart-of-account setup. There is currently no branch dimension on journal entries, so branch-wise financial statements are not yet supported. Cashbook/bankbook requires the user to select the appropriate cash or bank account code. No automated posting, opening-balance migration, reversal workflow, or statutory MRA/PKSF report mapping is included yet. Validate all reports against independently prepared books before any operational use.
