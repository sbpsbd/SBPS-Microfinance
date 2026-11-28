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

## Offline HTTPS bundle (pilot candidate)

On a connected staging PC with Docker Desktop/WSL2 and OpenSSL installed:

1. Create a unique branch hostname and fixed LAN IP; do not reuse another branch's CA, key, database, or secrets.
2. Generate the branch certificate: `powershell -ExecutionPolicy Bypass -File .\deployment\create-local-tls.ps1 -Hostname branch01.sbps.local -LanIp 192.168.50.10`.
3. Copy only `certs\ca-public\ca.crt` to authorized client devices and install it as a trusted root. Keep `certs\ca-private\ca.key` offline under administrator custody. Keep `certs\server\tls.key` private on the branch server.
4. Copy `.env.example` to `.env`; set a unique 50+ character `DJANGO_SECRET_KEY`, strong unique DB password, exact host/origin, `LAN_BIND_IP`, and `SBPS_RELEASE`.
5. Build and export images: `powershell -ExecutionPolicy Bypass -File .\deployment\export-offline-bundle.ps1 -Release pilot-candidate`.
6. Transfer the ZIP to the branch server using approved removable media. Extract it, create its `.env`, and place the branch's server cert/key in `certs\server`.
7. Load and start the release: `powershell -ExecutionPolicy Bypass -File .\deployment\install-offline-bundle.ps1 -Release pilot-candidate`.
8. Create the first admin, then create individual staff users and active StaffProfile records. Do not share accounts.
9. Install the CA certificate on each authorized PC/device, map the hostname to the server LAN IP using internal DNS or managed hosts entries, then browse to `https://branch01.sbps.local`.
10. Run the branch provisioning and finance acceptance checklists. Keep synthetic data until SBPS management authorizes a pilot.

The runtime Docker network is marked internal and PostgreSQL/API ports are not published to the LAN; only the HTTPS/HTTP reverse proxy is bound to the configured LAN interface. The build/export step requires internet on the staging PC to fetch base images and npm/Python dependencies. The branch installation and normal runtime use the transferred images and do not require WAN access.

This is an installation candidate, not proof of an offline acceptance test. Validate the actual Windows host, Docker engine, certificate trust on target browsers, reboot behavior, backup/restore, and LAN isolation at the pilot site.
