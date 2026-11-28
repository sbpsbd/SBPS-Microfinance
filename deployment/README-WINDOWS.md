# Windows local development and offline branch pilot preparation

## Development preview

Prerequisites: Git for Windows, Docker Desktop with WSL2 backend, and a current browser.

1. Clone the repository: `git clone https://github.com/sbpsbd/SBPS-Microfinance.git`
2. Enter the folder: `cd SBPS-Microfinance`
3. Copy `.env.example` to `.env` and replace every development secret.
4. Start the development services: `docker compose up --build`
5. Follow the backend README for migrations and creating the first administrator.

This is a development scaffold, not a production deployment. Do not expose the database or Django development server to the public internet. Use synthetic test data only.

## Intended offline branch deployment

SBPS will deploy a separate local server and PostgreSQL database at each branch. Each installation has its own branch code, installation identity, secrets, TLS certificate, users, local documents and encrypted backups. Office PCs connect over that branch's LAN; Android devices will connect over the same Wi-Fi when the mobile client is implemented.

A branch must not depend on head office, another branch, cloud hosting or public internet for routine operations. Do not share one database between branches and do not copy/merge PostgreSQL data directories. Cross-branch consolidation is a future controlled export/import project.

## Windows pilot preparation

A Windows PC may be used for a controlled pilot if the exact Windows edition, Docker/runtime support, hardware, UPS, storage and physical security are validated. For permanent multi-branch service, evaluate a supported dedicated server OS and standardized hardware rather than assuming every staff PC is suitable.

Before production use, the release still needs:
- A local web frontend and HTTPS reverse proxy (not present in the current production Compose file).
- A repeatable per-branch provisioning process with unique credentials and certificates.
- A complete offline image/dependency bundle with checksums.
- Install, upgrade, rollback, backup, restore and diagnostics scripts.
- Branch isolation, financial reconciliation, security and WAN-disconnected acceptance tests.

See [Independent Offline Branch Deployment](../docs/OFFLINE-LOCAL-DEPLOYMENT.md) and [Roadmap](../docs/ROADMAP.md).

**Release limitation:** current Compose files are not a ready-to-install offline production package. Do not enter real member records or live transactions until all release gates pass.
