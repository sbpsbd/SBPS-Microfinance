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

This is development code and has not yet been run or independently tested. Phase 6.4 adds automatic journals for loan disbursements, loan repayments and savings deposits/withdrawals, provided accounting mappings are configured. Cashbook/bankbook and basic financial reports are available from posted journals. Bank reconciliation, teller close, reversal workflow, automated savings-interest accrual and production verification remain outstanding. Do not use this code for live member data or real money.

Basic authenticated-user permissions are in place, but branch-scoped access, fine-grained role permissions, full maker-checker enforcement, immutable audit trails, MFA, idempotency protection, and production security hardening are outstanding. Do not expose this API publicly.


## Financial reports (authenticated, posted journals only)

- `GET /api/reports/trial-balance/?date_to=2026-06-30`: cumulative debit/credit balances through the selected date.
- `GET /api/reports/income-expenditure/?date_from=2025-07-01&date_to=2026-06-30`: income, expenditure and surplus/deficit for the period.
- `GET /api/reports/balance-sheet/?date_to=2026-06-30`: cumulative assets, liabilities, equity and current-period surplus through the selected date.
- `GET /api/reports/account-ledger/?account_id=1&date_from=2025-07-01&date_to=2026-06-30`: selected account's posted journal movements and running debit-minus-credit balance.
- `GET /api/reports/cashbook/?account_id=1&date_from=2025-07-01&date_to=2026-06-30`: same ledger view for a cash or bank account selected from the chart of accounts.

The trial balance and balance sheet use cumulative posted journal entries through `date_to`. The income/expenditure report and ledger/cashbook use the requested date range. Draft journals are excluded. Loan and savings transactions created through the operational APIs now create posted journals automatically when valid accounting mappings have been configured.

## Reporting limitations

Reports are only as complete as the posted journal entries and chart-of-account setup. Journal vouchers now carry a branch dimension and reports can be filtered by branch. Cashbook/bankbook requires the user to select the appropriate cash or bank account code. No automated posting, opening-balance migration, reversal workflow, or statutory MRA/PKSF report mapping is included yet. Validate all reports against independently prepared books before any operational use.


## Phase 6 operational controls (initial foundation)

- API access requires an authenticated user with an active `StaffProfile` (or a Django superuser).
- Staff roles: administrator, branch manager, accountant, field officer, cashier, auditor.
- Branch-scoped list/detail access is enforced for branches, samities, members, loan applications, loan accounts and savings accounts. A staff profile with no branch is organization-wide; assign this only to trusted administrators/managers.
- Journal posting enforces maker-checker: the journal creator cannot post their own entry.
- Audit events are recorded for loan approval/rejection/disbursement, loan collections, savings transactions and journal posting. Audit records are read-only in Django admin.
- Manage staff profiles through Django admin for now. Create a profile for each user and assign a role and branch.

Example setup in Django shell:

```python
from django.contrib.auth import get_user_model
from core.models import StaffProfile, Branch
user = get_user_model().objects.get(username='branch_user')
branch = Branch.objects.get(code='MAIN')
StaffProfile.objects.update_or_create(user=user, defaults={'branch': branch, 'role': 'field_officer', 'is_active': True})
```

**Security limitations:** This is an initial control layer, not a production security certification. Loan/savings approval workflows are not yet uniformly maker-checker; branch-aware journal/report controls are an initial implementation and still require tests on every write path and admin access; audit coverage is not yet universal. Generate and apply a migration for the StaffProfile changes, run automated tests, and perform role/branch penetration tests before using real member or financial data.


### Phase 6.2 – audit coverage and approval queue

- All mutating requests under `/api/` now create an audit event with actor, HTTP method, route and response status. Request bodies and credentials are deliberately not logged.
- Financial reporting APIs now use the SBPS staff-role permission policy instead of generic authenticated-user access.
- Read-only approval queue: `GET /api/approvals/queue/` returns submitted loan applications for the staff member's branch and draft journal entries for authorized accounting approvers. Journal entries remain organization-wide until branch is modeled on the ledger.
- Explicit approval actions remain `/api/loan-applications/{id}/approve/` and `/api/journal-entries/{id}/post/`; maker-checker checks apply to loan applicant/reviewer and journal creator/poster.

**Important:** The audit middleware logs metadata after a response; it is not a tamper-proof external audit store. Django superusers bypass API role checks. This stage still requires runtime migration, integration tests and security review before production.


## Phase 6.3 – branch-aware general ledger

- Journal vouchers now carry a branch reference; journal list/detail access is filtered to the staff member’s assigned branch.
- Branch staff create journals only for their assigned branch. Organization-wide staff must select a branch (superusers may create unassigned legacy/system entries).
- Trial balance, income/expenditure, balance sheet, account ledger and cashbook accept an optional `branch_id`. Branch-assigned users are always restricted to their own branch; organization-wide authorized users may select a branch or omit it for consolidated reporting.
- The chart of accounts remains organization-wide and shared. Branch staff cannot administer or browse the chart of accounts.
- Existing journal entries remain nullable at the database level for backward-compatible migration. Review and assign a branch to historical entries before relying on branch reports; unassigned entries are excluded from a branch-specific report.

**Migration and validation required:** run `python manage.py makemigrations core`, `python manage.py migrate`, and `python manage.py check`; add tests for branch isolation and consolidated totals. This change has not been runtime-tested and must not be used with live financial data until migration, tests and security review are complete.


## Phase 6.4 – operational transaction posting

- Added a single organization-wide `AccountingSettings` record configured in Django admin. Map cash, bank, mobile-money clearing, other-channel clearing, loan receivable, loan interest income and member savings liability accounts before enabling operations.
- Loan disbursements automatically create a posted journal: debit loan receivable, credit cash. The current disbursement API has no payout-channel input, so disbursement is treated as cash until that workflow is extended.
- Loan repayments automatically create a posted journal using actual repayment allocations: debit the received channel account, credit loan receivable for principal and loan interest income for interest.
- Savings deposits and withdrawals automatically create posted journals using the selected cash/bank/mobile channel and the member savings liability account.
- Generated journals carry the source branch, actor, source reference and posted metadata. A unique source reference prevents duplicate journal creation on retry; the operation and journal are inside the same database transaction.
- Configure the mappings in Django admin before collecting/disbursing. Do not post operational transactions until every mapped account is selected, active, and correctly classified.

**Scope and controls:** Savings interest accrual, loan write-offs, fees, reversals/refunds, teller reconciliation, channel settlement, and payout-channel selection for disbursement are not included. Automated journals are system-generated and immediately posted as part of the source transaction; they do not use the manual journal maker-checker action. Run migrations and tests before any live use.


## Phase 6.5 – voucher reversals and daily teller close

- Posted journal entries can be reversed through `POST /api/journal-entries/{id}/reverse/`. The original is retained; the system creates a new posted voucher with debit/credit lines swapped and links it to the original.
- A voucher can be reversed only once. Reversal vouchers cannot themselves be reversed through this endpoint. The original creator and poster cannot reverse their own voucher; reversal is restricted to administrator/accountant roles by the API permission matrix.
- Daily branch cash closing is available at `/api/teller-closes/`. Submit branch, business date, the configured cash account, opening balance, physical counted balance and optional notes. The server calculates expected cash from posted journal movements for that branch from the day after the previous close through the closing date (or the closing date for the first close), then records the variance.
- The opening balance must match the previous recorded close for that branch and cash account. Close dates must be entered chronologically. A unique branch/date/cash-account constraint prevents duplicate closes.
- Teller close records are immutable through the API and Django admin. A discrepancy is recorded as a variance; the system does not automatically create an adjustment journal. Investigate and authorize any correction separately.

Example request body for `POST /api/teller-closes/`:

```json
{
  "branch": 1,
  "business_date": "2026-11-28",
  "cash_account": 1,
  "opening_balance": "25000.00",
  "counted_balance": "26350.00",
  "notes": "End-of-day physical cash count"
}
```

The response includes `expected_balance` and `variance` calculated by the server. The selected cash account must match the cash account configured in Accounting Settings. This is a branch-level daily cash close, not a per-employee cash drawer reconciliation.

**Verification required:** generate and apply migrations, run the Django checks and tests, and test duplicate close, wrong opening balance, branch isolation, maker-checker reversal and reversal-of-reversal rejection before live use.


## Phase 6.6 – field collection sheets and cashier handover

- Field officers create a daily sheet with `POST /api/field-collection-sheets/`, supplying `samity` and `business_date`. Branch and field officer are assigned by the server. A unique officer/samity/date constraint prevents duplicate sheets.
- The officer submits the sheet through `POST /api/field-collection-sheets/{id}/submit/` with `cash_handed_over` and optional notes. The system totals that officer's cash loan repayments and cash savings deposits for the selected samity/date. Non-cash collections and savings withdrawals are excluded.
- The cashier verifies through `POST /api/field-collection-sheets/{id}/verify/` with `cash_received` and optional notes. The API records two separate variances: amount handed over minus system cash collections, and amount received by cashier minus amount handed over.
- Field officers can view only their own sheets; branch-scoped cashier and accounting roles can view branch sheets. Verification is restricted to authorized cashier/manager/accountant/admin roles and the field officer cannot verify their own sheet.
- After submission, the system blocks additional cash loan repayments and cash savings deposits by that officer for that samity/date. The samity row is locked during submission and cash collection posting to reduce race conditions.
- Read daily collection reports from `GET /api/field-collection-sheets/?business_date=YYYY-MM-DD&samity={id}`; filter by branch, status and field officer as permitted by role.

Example create request:

```json
{
  "samity": 1,
  "business_date": "2026-11-28",
  "notes": "Weekly meeting collection"
}
```

Example submit request:

```json
{
  "cash_handed_over": "12500.00",
  "notes": "Cash handed to branch cashier"
}
```

Example cashier verification request:

```json
{
  "cash_received": "12400.00",
  "notes": "Short by Tk 100; discrepancy recorded"
}
```

**Scope note:** This is a samity/day cash collection sheet, not yet a full per-member passbook/receipt print workflow or a bank/mobile-money settlement reconciliation. The report is based on the operational repayment and savings transaction records, so the API and database migrations must be applied before use.

**Verification required:** generate and apply migrations, run `python manage.py check` and `python manage.py test core`, then test field-officer isolation, cashier branch isolation, duplicate sheets, submitted-sheet collection locking, and both variance calculations before live deployment.


## Phase 7.1 – operational report API

The report catalogue is available at `GET /api/reports/catalog/`. Operational reports use:

`GET /api/reports/operational/{report_key}/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&branch_id={id}&samity_id={id}&member_id={id}`

Supported report keys in this first operational pack:

- `borrower-ledger` – borrower loan account position and repayment receipts/allocations in the date range.
- `repayment-schedule` – installment schedule and paid/outstanding amounts for the date range.
- `loan-balance`, `saving-balance`, `loan-savings-balance` – member/account balances as of the selected end date.
- `borrower-loan-approval-list`, `pending-disburse-list` – loan application decisions and approved-but-not-disbursed applications.
- `borrower-loan-ledger`, `member-savings-ledger` – dated transaction listings.
- `daily-transaction-summary`, `daily-loan-collection`, `daily-saving-collection`, `daily-recoverable-recovery` – daily collection and scheduled-recovery summaries.
- `group-ledger-loan`, `group-ledger-savings`, `loan-savings-collection-samity` – samity/member collection summaries.
- `member-profile`, `samity-list`, `employee-list`, `paid-off-list`, `overdue-borrowers`, `member-all-loan-info`.

Available common filters: `date_from`, `date_to`, `branch_id`, `samity_id`, `member_id`, `member_no`, `account_no`, and `loan_account_id`, where relevant. The API applies branch-level authorization using the signed-in staff profile. Date ranges default to the full history through today if omitted; specify dates for efficient reports.

**Report definitions and limitations:** borrower and savings ledgers show records currently stored in the application; they do not reconstruct unrecorded legacy history. The overdue list currently means an unpaid/part-paid installment with a due date before today. The daily recoverable figure is the sum of scheduled installments due in the selected period; recovery is actual repayments received in that period and is not yet a collection-to-due allocation ageing calculation. The balance reports derive loan amounts from installment principal/interest paid fields and savings from posted savings transactions, not from the general ledger alone.

The following requested report families are still pending and must not be treated as implemented: write-off/pre-write-off and post-write-off history; rebate and advance adjustment; DPS maturity/monthly information and interest payable; member/samity/office transfers and category transfers; savings withdrawal special/memberwise reports; account closing; zero-balance and inactive-member lists; loan classification, dual-loan and special collections; FOWise/changes/working logs; office dashboards; balance comparative and passbook/POMIS reconciliation; provision calculations; MRA/PKSF POMIS and quarterly supplementary statements; head-office consolidation; PDF/Excel export and Android report screens.

**Verification status:** code and routes have been committed and statically reviewed. Django runtime checks, database migrations, report fixture tests, performance tests and regulatory reconciliation have not yet been run. Do not submit MRA/PKSF reports from this preliminary implementation. POMIS/MRA/PKSF reports need formally agreed definitions, reporting-period rules and reconciliation against the applicable current regulator templates before release.


## Phase 7.2 – preliminary PKSF POMIS data extracts

Three read-only, branch-scoped data extracts are available under `/api/reports/pksf/{report_key}/`:

- `pomis-1` – savings opening balance, period deposits, withdrawals, interest and closing balance grouped by gender.
- `pomis-2` – period loan disbursement and repayment, principal/interest recovered, and outstanding portfolio grouped by gender.
- `pomis-3` – installment overdue ageing as of `date_to`, using 1–30, 31–60, 61–90 and over-90-day buckets.

Example:
```text
GET /api/reports/pksf/pomis-1/?date_from=2026-11-01&date_to=2026-11-30&branch_id=1
GET /api/reports/pksf/pomis-2/?date_from=2026-11-01&date_to=2026-11-30
GET /api/reports/pksf/pomis-3/?date_from=2026-11-30&date_to=2026-11-30
```

These are **preliminary data extracts, not official PKSF/MRA submission templates**. POMIS-1 currently combines all savings products because the model does not yet classify regular/voluntary/other savings. Member admission, cancellation and transfer history is not stored, so historic member movement counts cannot be reconstructed. POMIS-2 uses installment allocations for principal/interest recovery and does not yet model write-offs, rebates or rescheduling. POMIS-3 is contractual days-past-due ageing; it is not the official overdue-type classification/provision matrix. Validate every indicator and template against the current PKSF version before use.

Official background references used to shape the data model:
- PKSF PRA Guideline (Version 3) contains indicators linked to POMIS-1 and POMIS-2: https://pksf.org.bd/wp-content/uploads/2018/07/PRA-Guideline-for-Version-3.pdf
- MRA legislative information and amendments: https://mra.gov.bd/pages/legislative-informations
- MRA notifications/circulars: https://mra.gov.bd/pages/notification-circulars

**Still pending in Phase 7.2:** POMIS-4/5/6 official mapping, POMIS-5A notes/write-off, quarterly supplementary reports, MRA MFI-01 onward, branch/office consolidation, provision matrix and regulator-specific Excel templates. No official file should be submitted from these preliminary endpoints.


## Phase 7.3 – preliminary PKSF financial report extracts

Read-only endpoints:

- `GET /api/reports/pksf-financial/pomis-4/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&branch_id={id}`
  - Posted general-ledger income and expense by account, with this-month, current-fiscal-year (July–June) and cumulative amounts.
- `GET /api/reports/pksf-financial/pomis-5/?date_to=YYYY-MM-DD&branch_id={id}`
  - Cumulative posted-ledger asset, liability, equity and surplus totals, including a balance check.
- `GET /api/reports/pksf-financial/pomis-5a/?date_to=YYYY-MM-DD&branch_id={id}`
  - Preliminary operational note: cumulative loan disbursement, principal recovery, principal outstanding and member savings balance by gender.
- `GET /api/reports/pksf-financial/pomis-6/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&branch_id={id}`
  - Posted movements in the configured cash and bank control accounts.

All endpoints are read-only and use the existing branch reporting scope. They require posted journals for financial statement amounts; POMIS-5A uses loan/savings operational subledgers.

**Important limitations:** These are data extracts, not official PKSF templates. POMIS-4 requires an approved account-code-to-POMIS-line mapping; the current output lists chart-of-account heads without asserting regulatory classifications. POMIS-5 is based only on posted GL journals and will be incomplete if opening balances or operational transactions have not been posted correctly. POMIS-5A does not yet include PKSF fund receipts/refunds, service charge payable/paid, field write-off or related note schedules. POMIS-6 shows cash/bank control account debits and credits, not regulator-defined receipt/payment categories. Consolidation and elimination entries are not implemented.

Reference context: PKSF PRA Guideline Version 3 describes indicators whose sources include POMIS-4 and POMIS-5A; published PO annual reports illustrate POMIS-4 month/year/cumulative columns. These sources are useful context, not confirmation of the currently applicable official form. See https://pksf.org.bd/wp-content/uploads/2018/07/PRA-Guideline-for-Version-3.pdf and https://icda-bd.org/wp-content/uploads/2024/02/Annual-Report-2022-2023.pdf.

Do not submit these preliminary extracts to PKSF or MRA. Confirm the current official template and mapping with PKSF/MRA, reconcile each line to audited books, and run runtime/database tests before regulatory use.


## Phase 7.4 – MRA MFI-DBMS preparatory reporting

The application now provides two internal MRA-oriented data endpoints:

- `GET /api/reports/mra/operational-summary/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&branch_id={id}`
  - Organization/branch/samity counts, current member status, active staff by role, and loan/savings operational aggregates grouped by gender.
  - Loan disbursement and repayments are period-filtered; principal outstanding and overdue amounts are derived from installment schedules.
- `GET /api/reports/mra/data-readiness/?date_to=YYYY-MM-DD&branch_id={id}`
  - Reports which MRA-related data categories are represented in the current schema and which important categories are not yet captured.

Both endpoints are read-only, require normal API authentication/permissions, and apply the existing branch reporting scope.

**Regulatory caution:** MRA's official MFI-DBMS is a national sector database; these endpoints are internal extracts and do not connect to or submit data to MRA. MRA's published material includes operational-management information such as general-body/executive-body meeting details, policy availability and staffing disclosures. The current SBPS schema does not capture all of those fields, and the readiness endpoint marks them as missing rather than inventing values. Current MRA legislative listings include the Microcredit Information Regulations, 2020. Consult the current MRA system, instructions and forms for exact reporting periods, field definitions and submission requirements.

The overdue figure is a system-derived aging indicator, not an MRA-approved classification or loan-loss provision calculation. MRA circular letter 84 dated 30 December 2025 concerns loan-loss reserves; this implementation intentionally does not infer its rates or classifications. A configurable, effective-dated policy engine must be built from the complete current circular and any superseding instructions before provision figures are generated.

Official references:
- MRA MFI-DBMS: https://ndb.mra.gov.bd/mra_web/
- MRA legislative information: https://mra.gov.bd/pages/legislative-informations
- MRA circulars: https://mra.gov.bd/pages/notification-circulars
- MRA annual reports: https://mra.gov.bd/pages/annual-reports

Do not treat these reports as a compliance certificate or upload them as official MRA returns. Validate the exact current reporting template and reconcile the extracts to approved books and source registers first.
