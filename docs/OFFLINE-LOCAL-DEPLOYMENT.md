# SBPS Microfinance — Offline Local Deployment Target

## Decision

The first SBPS release is **offline-first and locally hosted**. It must not require a public cloud account, internet access, or a remote database for normal office operations.

Recommended topology: one dedicated office server on the SBPS local area network (LAN), with PostgreSQL and the Django API stored and operated locally. Office PCs use a browser over Ethernet/Wi-Fi. Android devices may use the same local API over office Wi-Fi after the Android client is implemented.

This is a local-network system, not a promise that multiple devices can share data without any network. The LAN, server, and power must be available. If SBPS instead requires one standalone computer with no LAN, that is a different deployment profile and must be designed separately.

## Data location and ownership

- PostgreSQL data stays on the office server's local storage.
- Uploaded documents and generated reports stay on approved local storage.
- Backups are written to a separate local backup disk and rotated encrypted removable media kept securely off the server.
- Do not store the only copy of the database on the same disk as the running database.
- Do not use a synced consumer folder as the live PostgreSQL data directory.
- No automatic cloud replication or public internet dependency is part of v1.
- Remote access, cloud sync, and cross-office replication are out of scope until separately designed, threat-modelled, and approved.

## Network behavior

- Normal login, member management, loan processing, collections, savings, accounting, and reporting must work when the WAN/internet cable is disconnected.
- Workstations connect to the server using a fixed LAN address or internal DNS name.
- The database port (5432) must not be exposed to workstation networks; only the application server may connect to PostgreSQL.
- The application/API must not be exposed directly to the public internet.
- Use a local HTTPS reverse proxy and an internal certificate authority or managed internal certificate. Install the trusted CA certificate on authorized PCs and Android devices.
- Firewall rules should allow the application port only from the trusted office LAN/VLAN.
- Do not disable CSRF, authentication, secure cookies, or other security controls just because the system is offline.

## Server requirements to finalize

SBPS must select and approve:
- Dedicated server/PC model, CPU, RAM, SSD capacity and expansion.
- Supported server operating system and Docker/runtime version.
- Static LAN IP address and internal DNS name.
- UPS capacity and safe shutdown behavior.
- Server physical security, restricted administrator access and ventilation.
- Separate backup disk and encrypted removable backup media.
- Recovery replacement hardware or a documented rebuild procedure.

Do not use an ordinary staff workstation as the production server if it is regularly shut down, used for unrelated work, or accessible to unauthorized users.

## Application packaging required before offline installation

The current repository has a development Compose setup and a production Compose file. The production Compose file currently defines PostgreSQL and the Django API only; it does not yet provide the complete local HTTPS reverse proxy and web-client serving stack.

Before a production offline installation, the release bundle must include:
1. Versioned backend image and migrations.
2. Built web frontend assets and a local web-serving/reverse-proxy service.
3. Local TLS certificate deployment instructions.
4. Production environment template with strong generated secrets.
5. Database initialization and administrator provisioning procedure.
6. Health checks, startup ordering, restart policy and local logs.
7. Versioned installation, upgrade, rollback and recovery scripts.
8. All required container images and packages pre-downloaded for the target architecture.

An internet-connected staging computer may download and verify the release bundle. Transfer it to the office server using approved removable media, verify checksums/signatures, and install without requiring internet access at the office. Never transfer a live database by copying its data directory while PostgreSQL is running; use a proper database backup/restore.

## Backup and recovery policy

- Run scheduled PostgreSQL logical backups at least daily; choose more frequent backups if the transaction volume requires it.
- Encrypt backup files and removable media.
- Keep multiple generations and at least one disconnected/off-server copy.
- Record backup time, file size, checksum, and success/failure.
- Test restoration to a separate database/server before go-live and periodically afterward.
- Define acceptable recovery point (RPO) and recovery time (RTO) with SBPS management.
- A backup job is not accepted until a restore has been successfully demonstrated.
- UPS protects against short power interruptions; it is not a backup.

## Offline acceptance tests

Before pilot approval, disconnect the WAN/internet connection while keeping the office LAN and server running. Verify:
- Staff can sign in and authorized users can access only their assigned branch.
- Member, samity, loan, savings, collection, advance adjustment, rebate, write-off, reversal and accounting workflows work.
- Receipts, statements and reports render and print locally.
- Bangla fonts and language resources load without external CDNs.
- No required script, font, image, API, authentication service, licence check or analytics call depends on a public internet host.
- Restarting the server does not lose committed transactions.
- A client disconnect/reconnect does not duplicate a financial transaction.
- Backup and restore work without cloud services.
- Date/time is correct and the server uses Asia/Dhaka time.

## Release gates

Do not enter live member data until all of the following are signed off:
- Financial workflow and general-ledger reconciliation by the SBPS accountant.
- Role, branch isolation, maker-checker and audit controls.
- Offline LAN acceptance test.
- Security review and local HTTPS verification.
- Successful encrypted backup and restore drill.
- Pilot user acceptance and management approval.

## Not included in offline v1

- Cloud hosting or cloud database.
- Automatic synchronization between separate branch databases.
- Public internet access or remote staff access.
- Payment-provider integrations that require internet connectivity.
- Android offline transaction queue and later synchronization.

These can be evaluated later. Do not synchronize PostgreSQL data directories or allow multiple independent databases to accept transactions and then merge them. Multi-site synchronization requires explicit conflict handling, unique transaction IDs, idempotency, auditability and financial reconciliation.
