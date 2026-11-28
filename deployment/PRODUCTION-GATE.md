# Production deployment gate

This file describes a **deployment candidate topology**, not certification that the application is production-ready. Complete the checks below before handling real member data or money.

## Required secrets and host configuration

1. Copy `.env.example` to `.env`; set a unique random `DJANGO_SECRET_KEY` (at least 50 characters), strong unique `POSTGRES_PASSWORD`, `DEBUG=0`, exact `DJANGO_ALLOWED_HOSTS`, and `DJANGO_CSRF_TRUSTED_ORIGINS=https://your-domain.example`.
2. Set `SECURE_SSL_REDIRECT=1`. Terminate TLS at a maintained reverse proxy and forward `X-Forwarded-Proto: https`. The API service is internal-only in the production compose file; configure the reverse proxy on the same private Docker network before starting.
3. Keep `.env` out of source control. Never publish PostgreSQL port 5432 or Django's port 8000 directly to the internet.

## Production compose commands

```powershell
docker compose -f docker-compose.production.yml build
docker compose -f docker-compose.production.yml run --rm api python manage.py check --deploy
docker compose -f docker-compose.production.yml run --rm api python manage.py migrate --noinput
docker compose -f docker-compose.production.yml run --rm api python manage.py collectstatic --noinput
docker compose -f docker-compose.production.yml up -d
```

Create the first administrator with `docker compose -f docker-compose.production.yml exec api python manage.py createsuperuser`. Do not reuse shared administrator credentials.

## Mandatory go-live checks

- Provide a TLS reverse proxy, domain/DNS, certificate renewal and secure proxy headers.
- Verify authentication, password reset, staff deactivation, branch-level object permissions, CSRF, rate limiting and session expiry using separate test accounts.
- Run the complete automated test suite and an independent security review; verify no user can approve their own transaction.
- Reconcile loan schedules, savings subledgers, cash/bank balances, journals, reversals and all financial reports against accountant-approved test cases.
- Configure and test automated encrypted off-site backups and a full restore drill. Define retention, RPO/RTO, monitoring and incident response.
- Test concurrent collections, duplicate requests, failed payment flows, month-end/year-end closing and immutable audit history.
- Obtain SBPS management/accountant sign-off and validate applicable MRA/PKSF reporting requirements.

**Important limitations:** The current web client is a preliminary operational UI, the Android client is a starter, and some configuration/approval rules and report extracts remain incomplete or require validation. This repository has not undergone an independent penetration test or live operational acceptance test. Do not process live deposits, disbursements or personal identity documents until all gates are passed.

## Database backup and restore (PowerShell / Windows)

Run from the repository root with the production Compose stack available:

```powershell
.\\deployment\\backup.ps1
```

The script creates a PostgreSQL custom-format dump under `backups/` and a SHA-256 sidecar file. Store backups encrypted and off-site with access limited to authorized administrators; the dump contains confidential member and financial data.

To restore, first stop API writes and confirm that the backup has been tested:

```powershell
docker compose -f docker-compose.production.yml stop api
.\\deployment\\restore.ps1 -BackupFile .\\backups\\sbps-microfinance-YYYYMMDD-HHMMSS.dump
docker compose -f docker-compose.production.yml start api
```

The restore script verifies the SHA-256 sidecar when present and requires typing `RESTORE`. It is destructive. Test restore on an isolated staging database first, then reconcile member balances, loan balances, savings balances, cash/bank totals and trial balance before reopening service. These scripts do not encrypt backups or upload them off-site; configure that separately.
