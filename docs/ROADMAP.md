# SBPS Microfinance — Roadmap

## Deployment decision

The first release target is **offline-first, locally hosted, and locally stored**. One dedicated SBPS office server will host the application and PostgreSQL database on the office LAN. Office computers use a browser; Android devices may connect over the same LAN when the mobile client is complete.

Normal office operations must continue without public internet access. Cloud hosting, remote access, multi-branch database synchronization and payment-provider integrations are not part of offline v1.

See [Offline Local Deployment Guide](OFFLINE-LOCAL-DEPLOYMENT.md).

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

## Phase 4: Local web pilot
- [ ] Complete guided web workflows and replace prompt-based actions with validated forms.
- [ ] Package the web frontend, Django API, PostgreSQL and local HTTPS reverse proxy as one installable local stack.
- [ ] Ensure all assets, fonts and dependencies are served locally without public CDN calls.
- [ ] Add local server health monitoring, startup recovery, logs and versioned upgrade/rollback.
- [ ] Complete branch-scoped authorization, MFA or approved local authentication policy, secure sessions and immutable audit events.
- [ ] Complete offline LAN acceptance testing with WAN disconnected.
- [ ] Complete encrypted local backup and tested restore drill.
- [ ] Independent accounting, regulatory and security validation before live use.
- [ ] SBPS user acceptance and one-branch pilot approval.

## Phase 5: Android and later extensions
- [ ] Connect Android app to the office LAN API with secure device authentication.
- [ ] Test Android behavior when WAN is unavailable but office Wi-Fi is available.
- [ ] Design an offline field collection queue only if required; include idempotent sync, conflict detection, device registration and supervisor reconciliation.
- [ ] Evaluate cloud backup, remote access, multi-site sync and payment integrations as separate approved projects.

## Important
The local office LAN is still a network: the server and LAN must be running for multiple devices to share the same database. A fully standalone single-PC deployment is a separate option. Never synchronize databases by copying PostgreSQL data files or merging independently accepted financial transactions. The current code remains a development foundation and must not be used for real member records or live financial transactions until release gates are passed.
