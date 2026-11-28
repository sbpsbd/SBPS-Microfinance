# SBPS Microfinance

**SBPS Microfinance Management System** — a bilingual (Bangla/English) microfinance management platform being developed for South Bangla Polli Sangstha (SBPS).

## Project status

This is an active development project, not a production-ready financial system. Backend modules and preliminary reporting endpoints have been added, and every new schema migration and CI run must be reviewed before deployment. Use synthetic test data only; do not enter real member identities, NID details, or live financial transactions.

## Architecture

- Deployment target: separate, independent offline local server at each SBPS branch (head office may run its own instance).
- Each branch has its own Django API, PostgreSQL database, local web application, branch identity, TLS certificate, users, documents and encrypted backups.
- Branch PCs connect over the branch LAN; Android will connect over the same branch Wi-Fi after API integration.
- Normal branch operations must not require public internet, cloud hosting, another branch or a central database.
- No automatic inter-branch synchronization or central live dashboard is included in v1. Future consolidation will use a separately approved, audited export/import design.
- Backend: Django + Django REST Framework; database: PostgreSQL; web: React / Vite; Android: React Native / Expo starter (not yet connected to API).
- Local development: Docker Compose; languages: Bangla and English foundations.

See [Independent Offline Branch Deployment](docs/OFFLINE-LOCAL-DEPLOYMENT.md) and the [branch provisioning checklist](docs/BRANCH-PROVISIONING-CHECKLIST.md).

## Backend modules currently in development

- Organization and office/branch management, Samity and branch-wise Samity views, employee directory, working-area logs, member groups/categories, member registration and maker-checker approval, detailed member/KYC profiles, passbook stock/issue registers, and limited member information lookup
- Loan products, applications, approval/rejection, disbursement, installments, and repayments
- Savings products, accounts, and transactions
- Chart of accounts, journal entries, operational journal posting, and financial reports
- Role-based permissions and branch scoping
- Audit events, maker-checker workflows, teller closing, field collection sheets, and journal reversals
- Setup masters: designations, investors, loan purposes, holidays, process/time configuration, approval ceilings, product mappings, account mappings, application settings, and family grace rules
- Bank statement capture, one-to-one matching against posted GL lines, reconciliation summary reports, and maker-checker general-ledger opening balance batches
- Configurable, independently approved loan-loss provision policies and immutable branch/date provision snapshots with loan-level risk bands
- Recurring weekly/monthly member savings schemes, maturity interest quotations, independent approval, and controlled maturity payout
- Preliminary operational, PKSF-style, and MRA-oriented report extracts

Office modules reuse canonical Branch and Samity records, add employee profile metadata to StaffProfile, and provide employee-submitted/reviewer-approved working-area logs. Member registration is pending until a different admin/manager approves it; loan applications and savings-account opening require approved members. Passbook issue is limited to approved members and stock serial ranges. Member details currently store KYC metadata and a photo URL; secure document/image upload and encrypted identity-document storage are not implemented. Setup masters currently provide audited, role-protected CRUD APIs and Django Admin maintenance. Approval ceilings, process/time rules, product/account mappings, and family grace rules are stored as configuration but are not yet enforced by all transaction workflows. Investor records do not yet create investment receipts or liabilities; application settings do not yet control every frontend behavior. The web client is partially connected to these APIs through a bilingual register workspace and selected operational screens; complex workflows still require dedicated guided forms and end-to-end acceptance. The Android client remains a starter and is not yet connected to the APIs. These features require full runtime testing, accounting reconciliation, security review, and regulatory validation. Preliminary report extracts are not official MRA/PKSF submissions or compliance certificates.

## Local setup (Windows / Docker Desktop)

1. Install Git for Windows and Docker Desktop (WSL2 backend).
2. Clone the repository:
   ```powershell
   git clone https://github.com/sbpsbd/SBPS-Microfinance.git
   cd SBPS-Microfinance
   ```
3. Create the local environment file:
   ```powershell
   Copy-Item .env.example .env
   ```
4. Edit `.env` and replace the development database password and Django secret key with local-only values.
5. Start PostgreSQL and Django:
   ```powershell
   docker compose up --build
   ```
6. In a second terminal, create the first administrator:
   ```powershell
   docker compose exec api python manage.py createsuperuser
   ```
7. Open `http://localhost:8000/admin/`. The API is under `/api/`.

The backend container applies committed migrations on startup. Do not generate migrations automatically in a production startup command; schema changes must be reviewed and committed before deployment.

## Web preview

```powershell
cd web
npm install
npm run dev
```

The web app provides API-backed registers, setup forms, member registration/approval and preliminary loan application actions. It remains a preliminary operational UI and requires end-to-end security and workflow validation.

## Android preview

See [android/README.md](android/README.md) for Expo development instructions. The Android app is currently a starter shell, not a complete field application.

## Security and production requirements

- Never commit passwords, API keys, NID data, member records, or live financial information.
- Use HTTPS, secure secret management, least-privilege staff accounts, and tested encrypted backups.
- Complete authentication hardening, MFA, rate limiting, monitoring, audit-log archival, restore drills, and penetration testing.
- Reconcile every accounting and savings/loan workflow against approved SBPS policies.
- Validate official MRA and PKSF reporting formats before regulatory use.
- Test migrations, all automated tests, concurrency behavior, and branch-level access before any real deployment.

For development planning, see [docs/ROADMAP.md](docs/ROADMAP.md) and [deployment/README-WINDOWS.md](deployment/README-WINDOWS.md).


Opening-balance batches currently initialize **general-ledger balances only**. They require a balanced debit/credit batch, a separate poster, and create one posted opening journal. Member-level loan and savings opening balances are intentionally not imported by this workflow: loan schedules, principal/interest splits, savings product rules, and member subledger reconciliation must be defined and validated before those balances can be safely brought forward.

### General-ledger opening balances

- `POST /api/opening-balance-batches/` creates a draft batch with branch, effective date, reference, and debit/credit account lines.
- `POST /api/opening-balance-batches/{id}/submit/` checks the batch is balanced and submits it for independent posting.
- `POST /api/opening-balance-batches/{id}/post/` creates the posted opening journal; the creator/submitting user cannot post it.
- `GET /api/opening-balance-batches/` lists batches within the user's permitted branch scope.

The batch date is unique per branch. Posted batches and their journal entries are immutable through this API. Opening balances are general-ledger only; do not use this as a member-level loan or savings import.

### Member loan and savings opening balances

- `POST /api/member-opening-balance-batches/` creates a draft branch-level import containing loan and savings account rows.
- Loan rows require an approved active member, active loan product, legacy account number, original disbursement date, outstanding principal and interest, and the complete remaining installment schedule. Schedule principal/interest totals must exactly match the opening amounts.
- Savings rows require an approved active member, active savings product, legacy account number, original opening date, and positive opening balance. Posting records the opening balance as a dated deposit transaction.
- `POST /api/member-opening-balance-batches/{id}/submit/` validates and locks the draft for posting.
- `POST /api/member-opening-balance-batches/{id}/post/` creates loan applications/accounts/installments and savings accounts/transactions. A different user must post the batch.
- `POST /api/member-opening-balance-batches/{id}/reconcile/` compares branch loan principal and member savings subledger balances with the configured GL control accounts as of the batch date. Only exact matches become reconciled.

This import creates **subledger records only** and deliberately does not create a GL journal. Post the corresponding branch opening balances through the general-ledger opening batch first; otherwise reconciliation will fail. Outstanding loan interest is retained in the remaining installment schedule but is not compared to the loan-receivable GL control, because the current accounting configuration does not define a separate accrued-interest receivable control account. This import does not recreate historical repayments, past savings movements, or the original complete loan history; it imports the remaining schedule and the opening savings balance as of the cut-off date.


## Phase 12.1 — Loan approval ceiling controls

- Loan approval now resolves the most specific active approval ceiling for the approver's role, designation and loan product. Product-specific and designation-specific rules override general rules.
- When a matching ceiling exists, an approver cannot approve an application above their configured maximum.
- If the matching ceiling requires second approval, the first approval moves the application to `pending_second_approval`. A different authorized approver must approve it before disbursement is possible.
- The application records first and second approver identities/timestamps; audit events distinguish first, ordinary and second approvals.
- For backward compatibility, no configured matching ceiling means the existing single-approval workflow remains in effect. Configure ceilings for every approving role/product before relying on this control in production.


## Phase 12.2 — Collection validation and duplicate receipt safeguards

- Loan collections reject duplicate receipt numbers before creating a repayment, reject collection dates before loan disbursement or after the current local date, and continue to lock the loan and unpaid installments during allocation.
- Savings transactions reject duplicate transaction numbers and dates before account opening or after the current local date. Account-level row locking remains in place for balance-sensitive withdrawals.
- Savings transactions paid through the `other` channel now use the configured other-receipts control account rather than the mobile-money account.
- Database unique constraints on receipt and transaction numbers remain the final duplicate safeguard. API checks provide a clear validation response for ordinary duplicate submissions.


## Phase 12.3 — Loan advance receipts and installment adjustment

- `POST /api/loan-advance-receipts/` records money received ahead of installments as a separate advance receipt and credits the configured loan-advance liability account.
- `GET /api/loan-advance-receipts/` lists branch-scoped receipts and their applied/unapplied balances.
- `POST /api/loan-advance-receipts/{id}/apply/` applies a specified amount only to installments whose due date is on/after the adjustment date, oldest due date first. Each allocation updates installment principal/interest paid and posts a liability-release journal.
- Configure an active liability account in Django Admin under Accounting Settings as **Loan advance liability account** before recording receipts or applying advances. Existing Accounting Settings records may leave this new optional mapping blank until configured.
- Advance receipts and adjustments are separate immutable records; the original receipt is not edited. Repeated applications are bounded by the locked unapplied balance and remaining future installment amount.
- This phase implements advance receipts and future installment adjustment only. Rebate and write-off workflows are not yet implemented; do not use journal reversals as a substitute for subledger adjustments.


## Phase 12.4 — Loan rebate and principal write-off

- `/api/loan-rebates/`: create a pending rebate request with loan, unique reference, unpaid-interest amount, effective date, and mandatory reason. Only a different authorized staff member can approve or reject it using `/{id}/approve/` or `/{id}/reject/`.
- Approved rebates reduce only unpaid scheduled interest, oldest due installment first. Already collected interest is never reduced. Under this application's cash-basis interest recognition (interest income is credited when repayment is collected), waiving uncollected interest does not create a GL journal; the allocation and audit event are retained.
- `/api/loan-writeoffs/`: create a pending principal write-off request. Approval allocates against unpaid scheduled principal, oldest due installment first, and posts debit to the configured `loan_writeoff_expense_account` and credit to `loan_receivable_account`. Configure an active **Expense** chart-of-account for the write-off mapping before approval.
- Both workflows are branch-scoped, immutable after creation, maker-checker controlled, and record approval/rejection identities, timestamps, reason, allocations and audit events. Write-off is principal-only; unpaid interest concession is handled by the separate rebate workflow.
- These are subledger schedule adjustments, not regulator-specific MRA write-off classifications. Confirm policy, provisioning, and reporting treatment with SBPS's accountant before production use.


## Phase 12.5 — repayment and savings transaction reversals

- `POST /api/loan-accounts/{id}/reverse_repayment/` requires `repayment_id` and a reason. It reverses the original repayment allocations against the same installments, reopens a loan that had been closed by the receipt, and posts an opposite journal dated on the reversal day.
- `POST /api/savings-accounts/{id}/reverse_transaction/` requires `transaction_id` and a reason. It creates a compensating savings transaction and an opposite posted journal; reversing a deposit is blocked if it would breach the current available or minimum balance.
- Only administrators and accountants may perform reversals. The original receipt/transaction creator cannot reverse their own transaction. Original transactions remain immutable; each can be reversed only once, and reversal records are retained read-only in Django Admin.
- Reversals are posted on the current business date; the original transaction and original journal remain unchanged. Review the resulting receipt and daily cash/bank reconciliation as part of the correction process.


## Phase 12.6 — overdue recovery follow-ups and controlled rescheduling

- Existing overdue portfolio report remains available at `GET /api/reports/operational/overdue-borrowers/` with the standard operational report filters.
- `/api/recovery-followups/` records dated field visits, phone calls, messages, meetings, outcomes, payment promises, and next follow-up dates. Records are branch-scoped, attributed to the staff officer, audited, and cannot be deleted through the API.
- `/api/loan-reschedules/` creates a pending reschedule request. Submit every unpaid installment in its existing sequence with `installment_id`, new `due_date`, `remaining_principal`, and `remaining_interest`. Paid installments are never changed.
- A reschedule must preserve total outstanding principal and interest. Interest concessions must use the separate approved rebate process. An independent administrator/accountant must approve or reject the request with a reason for rejection.
- Approval checks that no collections or schedule changes occurred after the request, then updates only unpaid installment due dates and remaining amounts. Original and proposed schedules remain stored on the request for audit.
- Endpoints: `GET/POST/PUT/PATCH /api/recovery-followups/`; `GET/POST /api/loan-reschedules/`; `POST /api/loan-reschedules/{id}/approve/`; `POST /api/loan-reschedules/{id}/reject/`.
- This is an operational recovery workflow, not an official MRA/PKSF rescheduling classification or provision calculation. Confirm regulatory treatment and required approvals with SBPS management/accountant before production use.

- Database migration: `0013_loanreschedulerequest_recoveryfollowup.py` is generated and committed by the migration workflow.


## Phase 12.7 — collection targets and recovery performance

- `/api/collection-targets/` manages branch/officer targets for a date period: loan collections, savings deposits, and member visits. A branch manager or administrator can create/update targets; staff can read their authorized branch targets. Duplicate branch/officer/period targets are blocked by a database constraint.
- Targets can only be assigned to active staff in the same branch. Branch staff cannot create targets for another branch.
- `GET /api/reports/recovery-performance/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&branch_id=<id>&officer_id=<id>` returns target vs actual loan collections, savings deposits, target achievement percentages, field visits, follow-ups, payment promises, and an overdue portfolio summary with 1–30, 31–60, 61–90, and over-90-day ageing.
- Collections are attributed to the user recorded on the repayment or savings transaction. Visits and payment promises are attributed to the recovery follow-up officer. This is an operational performance report, not an HR appraisal or official MRA/PKSF return.


## Phase 12.8 — portfolio risk, PAR and delinquency analysis

- `GET /api/reports/portfolio-risk/?as_of=YYYY-MM-DD&branch_id=<id>&samity_id=<id>&member_id=<id>&product_id=<id>&loan_account_id=<id>&officer_id=<id>` provides a branch-scoped, read-only portfolio quality snapshot. `as_of` defaults to today; `include_loans=true` includes individual account details.
- PAR1, PAR30, PAR60 and PAR90 are calculated using the **full outstanding principal** of each active loan that has at least one unpaid installment overdue by the threshold number of days. The denominator is gross outstanding principal for all included active loans. A loan is counted once in each applicable PAR threshold.
- Delinquency classification uses the oldest unpaid overdue installment: current, 1–29, 30–59, 60–89, and 90+ days. Overdue installment principal and interest are reported separately from the full-loan principal-at-risk exposure.
- The response includes portfolio totals, PAR ratios, risk-classification totals, overdue ageing, and a samity-level risk breakdown. Optional loan details include account/member, outstanding balances, days past due, and risk class.
- These are management analytics, not official MRA/PKSF loan classification, provisioning, or write-off calculations. Apply the organization's approved policy and official regulatory instructions before using the figures in statutory returns.


## Loan-loss provisioning (Phase 12.9)

Provisioning is policy-driven. Administrators/accountants create an effective-dated policy with ordered DPD bands and percentage rates; a different administrator/accountant must approve it before a run can be generated. A policy must cover day 0 through an open-ended final band. Runs snapshot active loans, days past due, outstanding principal/interest, applied rate, and required provision. Automated tests cover independent policy approval, 45-day delinquency band assignment, provision calculation, and repeat-run idempotency. Repeating a run for the same policy, branch, and date returns the existing immutable snapshot.

- `GET /api/provisioning/` — list policies
- `POST /api/provisioning/` — create policy (pending approval)
- `POST /api/provisioning/{policy_id}/` with `{"action":"approve"}` or `{"action":"reject","reason":"..."}`
- `POST /api/provisioning/` with `{"action":"run","policy_id":1,"as_of":"YYYY-MM-DD","branch_id":1}` — generate snapshot; omit branch_id for organization-wide run where authorized
- `GET /api/provisioning/runs/{run_id}/` — retrieve run and loan-level lines

The configured rates are SBPS management policy inputs, not claimed MRA/PKSF regulatory rates. DPD is the maximum overdue age across unpaid installments; provision is calculated on outstanding principal only. This is a management register, not an official classified-loan return. No GL journal is posted and no provision expense/liability is changed. Obtain board/accountant approval of policy, accounting basis, and official regulatory mapping before production use.


## Phase 12.10 — loan insurance and borrower-protection claims

- `/api/insurance/products/` — administrators/accountants configure cover products with provider, coverage and premium amounts. Values are organization-entered commercial terms, not an asserted insurance offer.
- `/api/insurance/enrollments/` — authorized staff enroll a disbursed loan in an active product for a defined coverage period. One enrollment per loan is allowed; coverage and premium amounts are snapshotted at enrollment.
- `/api/insurance/claims/` — submit claims against an active enrollment. Incident date must fall within the coverage period and requested amount cannot exceed cover.
- `POST /api/insurance/claims/{id}/` with `{"action":"approve","approved_amount":1000}`, `{"action":"reject","reason":"..."}`, or `{"action":"pay","payment_reference":"..."}` manages independent review and payment recording.
- Claim submitter cannot review their own claim; claim approver cannot record payment. Branch staff are restricted to their own branch. Audit events record product, enrollment, submission, review and payment actions.
- This is an internal tracking workflow. It does not connect to an insurer, verify documents, collect premiums, settle claims externally, reduce loan balances, or post GL entries. Store evidence in an approved secure document system and retain only its reference here. Automated coverage checks verify the enrollment, claim, independent approval and payment-recording workflow. Obtain insurer terms and legal/compliance approval before offering coverage to members.


## Phase 12.11 — member DPS and savings maturity

- `POST /api/savings-schemes/` creates a weekly or monthly recurring savings plan against a new, zero-balance savings account. The annual interest rate is snapshotted from the linked savings product; changing the product later does not silently change an existing scheme.
- `GET /api/savings-schemes/` lists branch-scoped schemes. `POST /api/savings-schemes/{id}/quote/` creates the one-time maturity quote after the scheme maturity date.
- Interest uses a simple daily-weighted principal-balance method: each deposit/withdrawal changes the principal balance from its transaction date; annual rate is applied to weighted balance-days on a 365-day basis. Existing interest transactions are excluded from principal and no compounding is assumed. Actual interest therefore depends on dated cashflows, not a guaranteed fixed-return table.
- `GET /api/savings-maturity-quotes/` lists quotes. A different authorized accountant/admin must call `POST /api/savings-maturity-quotes/{id}/approve/`; a third user records payout using `POST /api/savings-maturity-quotes/{id}/pay/` with a channel.
- Payout credits accrued interest to the member savings liability and debits the configured `savings_interest_expense_account`, then pays out principal plus interest and clears the savings liability. Configure this active **Expense** chart-of-account mapping in Accounting Settings before paying a quote with positive interest.
- A quote is immutable and one-time per scheme. If the savings balance changes after quotation, payout is blocked; the immutable quote is not recalculated in place and requires administrative review before settlement. Only one maturity quote is currently allowed per scheme. Scheme contributions are recorded through the existing savings deposit endpoint; this phase does not yet enforce missed-installment penalties, automated recurring collection, partial withdrawal rules, tax/withholding, or early-closure settlement.
- This is an SBPS-configurable management calculation, not an official MRA/PKSF interest formula or a bank deposit guarantee. Approve rates, day-count convention, product terms, tax and member disclosures with SBPS management/accountant before production.


## Web application — initial connected workspace

The React web client now provides a bilingual responsive workspace with navigation for Setup, office/member registers, loan operations, savings, accounting, approvals, and reports. Register pages read their corresponding API endpoints and provide a JSON-based create form; all writes are validated by the backend API. The client sends the browser's Django session cookie and optionally supports a DRF token saved in browser local storage. In local development, Vite proxies `/api` and `/admin` to `http://127.0.0.1:8000`; set `VITE_API_PROXY` to override the backend origin. For a deployed frontend, set `VITE_API_BASE_URL` to the deployed API base path/origin and configure CORS/CSRF and HTTPS correctly.

This is an initial operational web shell, not a complete production interface. Complex workflows (approvals, collection posting, disbursement, reversals, teller close and maturity payout) still need dedicated guided forms and end-to-end testing. Do not expose the API to public users until authentication, CSRF/CORS, role permissions, TLS, monitoring, and backup controls have been reviewed.


## Production deployment gate

See [deployment/PRODUCTION-GATE.md](deployment/PRODUCTION-GATE.md) for the hardened Docker topology, required secrets, deployment commands, and mandatory go-live checks. The production Compose file uses Gunicorn, internal-only API exposure, secure cookie settings, HSTS, and fail-closed secret/host validation. It still requires a TLS reverse proxy and independent acceptance/security testing; do not process real transactions until those gates are complete.


### Branch subledger reconciliation in the web workspace

Open **Reports → Subledger Reconciliation** to compare current branch-level loan principal and member savings subledger balances with their posted general-ledger control accounts. The page displays the report date, branch totals, differences, reconciliation status, and unassigned-branch GL line warnings. An optional numeric branch ID filter can narrow the report; clear it to view all branches permitted to the signed-in user. The endpoint is `GET /api/reports/subledger-reconciliation/`. This is a current snapshot, not an historical as-of report, and its returned limitations must be reviewed before treating a branch as financially reconciled.
