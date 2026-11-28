# SBPS Microfinance — Technical Code Audit

**Audit date:** 2026-11-28  
**Audited revision:** `b13a993f801e4ac3fb4382d695112fc96c320996`  
**Remediation branch:** `audit/release-blockers-2026-11-28`  
**Pull request:** https://github.com/sbpsbd/SBPS-Microfinance/pull/1

## Scope and limitations

Reviewed the Django settings, REST permission policy, branch-scope helper, core models, serializers, API viewsets, accounting journal service, audit helper, backend tests, production/development Compose files, backend CI workflow, web package manifest, and offline deployment/production-gate documentation.

This is a targeted static review, not a complete line-by-line audit, penetration test, execution of the test suite, financial certification, or MRA/PKSF compliance opinion. The code was inspected through repository file access; runtime behavior still requires CI and controlled staging tests.

## Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| SEC-001 | High | The shared staff permission/branch-scope helpers, report branch helper, working-area creation guard, and specialized loan-provisioning/loan-insurance API helpers checked `StaffProfile.is_active` but ignored `employment_status`. A profile marked inactive/resigned could retain access if the boolean was not also cleared. | Fixed on audit branch; regression tests added |
| SEC-002 | High | An unrecognized non-safe custom ViewSet action fell back to the resource's `read` permission. This made future write actions easy to expose accidentally. | Fixed on audit branch; regression test added |
| AUTH-001 | High | The web client has no first-party sign-in/sign-out workflow. It offers an optional `Authorization: Token` field, but `rest_framework.authtoken` is not installed and TokenAuthentication is not configured; the UI instead relies on a Django admin/session cookie. | Open |
| REL-001 | Critical release blocker | Production Compose starts PostgreSQL and Django API only. It does not include the local web frontend or TLS reverse proxy required by the offline branch design. | Open |
| REL-002 | High | The web package manifest uses unpinned `latest` versions for Vite and React dependencies. This makes builds non-reproducible and creates dependency drift risk. | Open |
| QA-001 | Critical release blocker | No completed, independently evidenced financial acceptance suite was established in this review for loan/savings subledgers, GL, cash/bank, reversals, concurrent posting, and MRA/PKSF report reconciliation. | Open |
| QA-002 | High | The backend CI workflow runs Django checks/tests and builds the API image, but does not build/test the web client or Android client. | Open |
| OPS-001 | Critical release blocker | The offline branch guide still requires a signed/checksummed offline bundle, repeatable branch provisioning, encrypted backup handling, and a successful restore drill. | Open |
| OPS-002 | High | The Android client remains a starter and is not yet integrated with the branch LAN API. | Open |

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

1. Obtain a green backend CI run for PR #1; resolve any test or migration failures.
2. Implement a supported local sign-in/sign-out and session lifecycle for the web client (including CSRF handling and account deactivation), or deliberately configure a supported token strategy; remove the nonfunctional token field until then.
3. Pin web dependencies and commit a lockfile; add web build/test checks to CI.
4. Add the local frontend-serving and HTTPS reverse-proxy stack, certificate provisioning, offline assets, and a branch-specific installation template.
5. Add cross-branch API tests for list/detail/create/update/action/report/export/file paths, including forged branch IDs and related-object IDs.
6. Add concurrency/idempotency tests for collection retries, receipt numbers, journal source references, reversals, and simultaneous balance changes.
7. Reconcile loan and savings subledgers to GL, cashbook, bankbook, trial balance, balance sheet, and income/expenditure reports using accountant-approved fixtures.
8. Implement encrypted backup retention and complete a restore drill on an isolated server.
9. Complete WAN-disconnected branch acceptance, security review, user acceptance, and management/accountant sign-off.

## Release decision

**Not approved for production.** Continue with synthetic data only. Do not enter live member identity documents, accept deposits, disburse loans, or process live collections until every release gate is passed and documented.
