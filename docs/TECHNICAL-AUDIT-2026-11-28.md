# SBPS Microfinance — Technical Code Audit

**Audit date:** 2026-11-28  
**Audited baseline:** `d49e72ea26339cc7e4f5c597aa56605b7149027d`  
**Remediation head:** `86e18cc272d13ed4a3f8f4e5cd96b5fd8337579c`  
**Remediation branch:** `audit/release-blockers-2026-11-28`  
**Pull request:** https://github.com/sbpsbd/SBPS-Microfinance/pull/1

## Scope and limitations

Reviewed the Django settings, REST permission policy, branch-scope helper, core models, serializers, API viewsets, accounting journal service, audit helper, backend tests, production/development Compose files, backend CI workflow, web package manifest, and offline deployment/production-gate documentation.

This is a targeted code review and remediation record, not an independent penetration test, financial certification, or MRA/PKSF compliance opinion. GitHub Actions was used to run backend tests, Django/migration checks, Compose validation, API/web image builds, and the frontend production build. Actual Windows host deployment, branch LAN behavior, TLS trust, WAN-disconnected acceptance, restore testing, and accountant sign-off have not been performed.

## Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| SEC-001 | High | Shared staff permission/branch-scope helpers and specialized financial API guards previously ignored employment status. | Fixed; regression tests pass in Backend CI |
| SEC-002 | High | Unknown non-safe custom ViewSet actions previously fell back to read permission. | Fixed; regression test passes in Backend CI |
| AUTH-001 | High | Web app lacked first-party login/logout and CSRF-aware session handling. | Implemented; login/logout, CSRF and resigned-staff tests pass; Web CI passes |
| REL-001 | Critical release blocker | Production topology lacked local web serving and HTTPS reverse proxy. | Deployment files and image-only offline Compose added; API/web image builds and Nginx config test pass; offline bundle artifact generated; real Windows/LAN install remains unverified |
| REL-002 | High | Web dependencies used floating `latest` versions and had no lockfile. | Direct dependency versions pinned; lockfile still outstanding |
| QA-001 | Critical release blocker | Financial acceptance needed stronger evidence for subledger/GL, statements, cashbook, trial balance, balance sheet, reversals and idempotency. | Expanded end-to-end tests pass for transaction lifecycles, reversals, subledger/GL and statements; accountant-approved fixtures, concurrent stress and external bank reconciliation remain outstanding |
| QA-002 | High | CI did not validate frontend container builds. | Backend CI builds API/web containers and parses deployment PowerShell scripts; Web CI builds frontend; Android build/integration remains untested |
| OPS-001 | Critical release blocker | Offline provisioning, TLS, image packaging, encrypted backup and restore needed implementation/evidence. | TLS/image export/install assets added with checksums; offline bundle artifact generated; backup is still plaintext (encryption/key custody outstanding); restore drill, signed manifest and real offline install remain outstanding |
| OPS-002 | High | Android client remains a starter and is not integrated with the branch LAN API. | Open |

## Remediation applied on the audit branch

### SEC-001 — Employment-status enforcement

`SBPSPermission.has_permission()`, `staff_branch()`, `report_branch_id()`, the working-area creation guard, and the role/branch checks in `LoanProvisioningView` and `LoanInsuranceView` now require:
- `StaffProfile.is_active == True`
- `StaffProfile.employment_status == "active"`

This makes API authorization and branch-scope decisions consistent with the employee lifecycle field.

### SEC-002 — Fail-closed custom actions

Unknown non-safe actions now receive a deny policy instead of inheriting read permission. Existing explicitly mapped actions retain their configured role policy.

### Regression tests added

- Resigned staff are denied even if `is_active` was accidentally left true, including through report, working-area, provisioning, and insurance paths.
- Inactive employment status is denied.
- An unclassified custom write action is denied to a field-officer/read role.
- Active staff can still read resources within their assigned branch.

## Required next remediation sequence

1. Commit a reproducible frontend lockfile and switch CI/container builds to `npm ci`.
2. Expand cross-branch API tests for list/detail/create/update/action/report/export/file paths, including forged branch IDs and related-object IDs.
3. Add concurrent-posting stress tests for collections, savings, receipt retries, journal source references, reversals and simultaneous balance changes.
4. Complete accountant-approved transaction fixtures covering loan disbursement/collection/advance adjustment/rebate/write-off, savings deposit/withdrawal/interest/reversal, cash/bank movements, and all financial reports.
5. Reconcile external bank statements, teller cash counts, trial balance, balance sheet, income/expenditure and loan/savings subledgers; obtain accountant sign-off.
6. Implement encrypted backup retention, key custody and a successful restore drill on an isolated server.
7. Run the offline bundle on the actual Windows branch server; verify LAN binding, trusted CA on client devices, firewall isolation, reboot recovery, no WAN dependencies, backup/restore and operational monitoring.
8. Complete Android LAN integration, staff UAT/training, branch management sign-off and rollback rehearsal.

## Release decision

**Not approved for production.** Continue with synthetic data only. Do not enter live member identity documents, accept deposits, disburse loans, or process live collections until every release gate is passed and documented.
