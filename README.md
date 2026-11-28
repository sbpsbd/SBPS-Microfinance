# SBPS Microfinance

**SBPS Microfinance Management System**

A bilingual (Bangla/English) microfinance management platform for South Bangla Polli Sangstha (SBPS).

## Project status

Phase 1 foundation. This repository is being initialized; it is not yet production-ready and must not be used for real member or financial records.

## Planned architecture

- Backend: Django + Django REST Framework
- Database: PostgreSQL
- Web: React
- Android: React Native / Expo
- Local and cloud deployment: Docker Compose

## Planned modules

Member and samity management, loan applications and approvals, disbursement, repayment collection, savings, accounting, staff permissions, audit trails, and MRA/PKSF reporting.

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

The current commit provides the project scaffold and introductory UI only. It does not yet implement real member registration, loan accounting, collections, savings transactions, production authentication, branch-level authorization, offline synchronization, or regulatory reports. Do not enter real member identities or financial transactions.
