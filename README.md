# SBPS Microfinance

**SBPS Microfinance Management System**

A bilingual (Bangla/English) microfinance management platform for South Bangla Polli Sangstha (SBPS).

## Project status

Development foundation with member/samity and loan workflow APIs. The application has not yet been run or independently tested; it is not production-ready and must not be used for real member or financial records.

## Planned architecture

- Backend: Django + Django REST Framework
- Database: PostgreSQL
- Web: React
- Android: React Native / Expo
- Local and cloud deployment: Docker Compose

## Planned modules

Implemented foundation: member and samity records, loan product setup, loan applications, approval/rejection, disbursement schedule generation, repayment receipts and installment allocations. Planned: savings, double-entry accounting, branch-scoped permissions, audit controls, and MRA/PKSF reporting.

## Security and data

Never commit passwords, API keys, NID data, member records, or live financial information. Configure secrets through environment variables. Production deployment requires HTTPS, tested backups, access controls, and a security review.

## Initial setup

See `docs/ROADMAP.md` and `deployment/README-WINDOWS.md` for the implementation plan and Windows setup notes.

## Run the web preview

```powershell
cd web
npm install
npm run dev
```

Open the local URL printed by Vite. This preview is a branded frontend shell; it is not yet connected to the API.

## Android preview

See `android/README.md` for the Expo development steps.

## Current limitations

The web and Android clients remain introductory UI shells. Backend loan workflows are implemented as development features, but they are not connected to the clients and do not post to a general ledger. Production authentication, branch-level authorization, maker-checker enforcement, immutable audit, offline synchronization, and regulatory reports remain outstanding. Do not enter real member identities or financial transactions.
