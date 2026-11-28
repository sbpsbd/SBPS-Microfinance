# SBPS Microfinance — Roadmap

## Deployment decision

The approved v1 target is **separate, independent offline local deployments at multiple SBPS branches**. Each branch has its own local application server, PostgreSQL database, branch-scoped users and records, TLS identity, and encrypted backup process. Head office has its own instance if it uses the system.

Every branch must operate without public internet access or dependency on another branch. There is no shared live database or automatic cross-branch synchronization in v1. See [Independent Offline Branch Deployment](OFFLINE-LOCAL-DEPLOYMENT.md).

## Phase 1: Foundation and branch tenancy
- [x] Django REST API and PostgreSQL foundation.
- [x] React web and Expo Android starter clients.
- [x] Docker development setup and environment-based configuration.
- [x] Organization, branch, staff, and audit foundation models.
- [ ] Finalize immutable branch code and per-installation identity provisioning.
- [ ] Audit every API, report, export, file and approval path for server-side branch isolation.
- [ ] Define globally unique IDs, branch-scoped receipt/voucher numbering and idempotency keys.
- [ ] Add automated cross-branch isolation and tenant-boundary regression tests.

## Phase 2: Core microfinance operations
- [x] Member and samity model/API foundation.
- [x] Loan products, applications, approval/rejection, disbursement schedules, repayment receipts and installment allocation foundation.
- [x] Savings products, member savings accounts, deposits and withdrawal validation.
- [x] Chart of accounts, draft journals, balanced-posting validation and posted-entry locking.
- [ ] Complete field collection, member statements, reversals and cashbook posting.
- [ ] Production-grade role permissions and complete maker-checker controls.
- [ ] Validate all transaction retry, concurrency, duplicate receipt and reversal behavior.

## Phase 3: Finance and compliance
- [ ] Automatically post all approved loan, savings, fee and collection workflows to the GL.
- [ ] Cash/bank books, vouchers, bank reconciliation and teller close.
- [x] Trial balance, income/expenditure, balance sheet, account ledger and selected cashbook report API foundation.
- [ ] Savings interest accrual/payment and financial statement validation.
- [ ] Branch-level MRA/PKSF reporting templates and reconciliation controls, with accountant/regulatory validation.

## Phase 4: Repeatable offline branch release
- [ ] Complete guided web workflows; replace prompt-based actions with validated forms.
- [ ] Package frontend, Django API, PostgreSQL and local HTTPS reverse proxy as a versioned offline stack.
- [ ] Eliminate public CDN, remote font, analytics and internet dependencies from required workflows.
- [ ] Create branch provisioning process: branch code, installation ID, isolated secrets, TLS identity, admin setup and network config.
- [ ] Build offline installation/update/rollback/diagnostics scripts and signed/checksummed release bundle.
- [ ] Add health monitoring, disk-space alerts, logs, startup recovery and safe migration process.
- [ ] Implement per-branch encrypted backup, retention, restore and disaster-recovery drill.
- [ ] Complete WAN-disconnected, concurrency, branch-isolation and security acceptance tests.
- [ ] Pilot at one branch first; approve repeatable rollout only after management and accountant sign-off.

## Phase 5: Android branch client
- [ ] Connect Android app securely to its own branch LAN API.
- [ ] Register and authorize devices; handle branch server address and certificate trust safely.
- [ ] Test WAN outage while branch Wi-Fi remains available.
- [ ] If field staff must work outside branch Wi-Fi, design encrypted offline capture queue, device binding, idempotent upload, conflict review and supervisor reconciliation as a separate capability.

## Phase 6: Controlled head-office consolidation (future, not v1)
- [ ] Approve data-sharing scope, governance, central reporting model and branch provenance.
- [ ] Design versioned, signed/encrypted, append-only branch export packages.
- [ ] Build idempotent central import, duplicate detection, quarantine, reconciliation and import audit.
- [ ] Start with one-way reporting consolidation; do not silently merge or overwrite branch financial transactions.
- [ ] Consider bidirectional synchronization only after a separate conflict-resolution and accounting design is approved.

## Release rule

The repository is an active development foundation, not a production-ready financial system. Use synthetic data until each pilot branch passes accounting, security, branch-isolation, offline, backup/restore and user-acceptance gates. Never merge databases by copying PostgreSQL data files.
