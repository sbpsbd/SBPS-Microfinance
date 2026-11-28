# SBPS Microfinance — Roadmap

## Phase 1: Foundation
- [x] Django REST API and PostgreSQL project foundation.
- [x] React web and Expo Android starter clients.
- [x] Docker development setup and environment-based configuration.
- [x] Organization, branch, staff, and audit foundation models.

## Phase 2: Core operations
- [x] Member and samity model/API foundation.
- [x] Loan products, applications, approval/rejection, disbursement schedules, repayment receipts and installment allocation foundation.
- [x] Savings products, member savings accounts, deposits and withdrawal validation.
- [x] Chart of accounts, draft journal entries, balanced-posting validation and posted-entry locking.
- [ ] Daily field collection interface, member statements, reversals and cashbook posting.
- [ ] Production-grade role permissions and complete maker-checker controls.

## Phase 3: Finance and compliance
- [ ] Automatically post loan disbursements, loan repayments, savings deposits/withdrawals and fees to the general ledger.
- [ ] Cash/bank books, vouchers, bank reconciliation and teller close.
- [x] Trial balance, income/expenditure, balance sheet, account ledger and selected-account cashbook report API foundation.
- [ ] Savings interest accrual/payment and financial statement validation.
- [ ] Branch-wise reports, MRA/PKSF reporting templates and reconciliation controls.

## Phase 4: Field operations
- [ ] Android field workflows and secure offline collection queue.
- [ ] Idempotent sync, conflict detection, device registration and supervisor reconciliation.
- [ ] Payment-provider integrations only after credentials, contracts and sandbox testing.

## Phase 5: Production readiness
- [ ] Branch-scoped authorization, MFA, secure sessions, rate limiting and immutable audit events.
- [ ] HTTPS, secrets management, encrypted backups, restore drills, monitoring and penetration testing.
- [ ] Independent accounting and regulatory validation before live use.

## Important
Cloud and local installations are separate databases initially. Do not synchronize them by copying database files. A designed, conflict-safe sync service is required before both environments can accept concurrent transactions. The current code is a development foundation and must not be used for real member records or live financial transactions.
