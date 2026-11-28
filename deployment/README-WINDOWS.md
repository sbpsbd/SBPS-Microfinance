# Windows local development and offline pilot preparation

## Development preview

Prerequisites: Git for Windows, Docker Desktop with WSL2 backend, and a current browser.

1. Clone the repository: `git clone https://github.com/sbpsbd/SBPS-Microfinance.git`
2. Enter the folder: `cd SBPS-Microfinance`
3. Copy `.env.example` to `.env` and replace every development secret.
4. Start the development services: `docker compose up --build`
5. Follow the backend README for migrations and creating the first administrator.

This is a development scaffold, not a production deployment. Do not expose the database or Django development server to the public internet. Use synthetic test data only.

## Offline local pilot target

The intended first release is a dedicated Windows or Linux office server running PostgreSQL and the application locally. Office PCs connect over the trusted LAN; internet access is not required for normal operations. The Android app is not yet complete.

See [Offline Local Deployment Guide](../docs/OFFLINE-LOCAL-DEPLOYMENT.md) for the server, LAN, local HTTPS, offline installation bundle, backup, restore and acceptance requirements.

**Release limitation:** the current production Compose file does not yet include the complete local web-serving and HTTPS reverse-proxy stack. Do not treat the current Compose files as a ready-to-install offline production package.
