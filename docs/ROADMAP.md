# SBPS Microfinance — Roadmap

## Phase 1: Foundation
- Establish Django REST API and PostgreSQL database.
- Establish bilingual React web and Expo Android clients.
- Add environment-based configuration and Docker development setup.
- Define organization, branch, user, role, and audit foundations.

## Phase 2: Core operations
- Member, group/samity, and staff registration.
- Loan products, applications, maker-checker approval, disbursement, and repayment schedules.
- Daily collections, receipts, savings, and member statements.

## Phase 3: Finance and compliance
- Double-entry accounting ledger with balanced journal validation.
- Cash/bank books, vouchers, trial balance, income/expense, and financial statements.
- MRA/PKSF reporting templates and reconciliation controls.

## Phase 4: Field operations
- Android field workflows and secure offline collection queue.
- Idempotent sync, conflict detection, device registration, and supervisor reconciliation.
- Payment-provider integrations only after credentials, contracts, and sandbox testing.

## Phase 5: Production readiness
- Branch-scoped authorization, MFA, secure sessions, rate limiting, immutable audit events.
- HTTPS, secrets management, encrypted backups, restore drills, monitoring, and penetration testing.
- Independent accounting and regulatory validation before live use.

## Important
Cloud and local installations are separate databases initially. Do not synchronize them by copying database files. A designed, conflict-safe sync service is required before both environments can accept concurrent transactions.