# SBPS Microfinance — Independent Offline Branch Deployment

## Approved deployment decision

The first release will use **one independent local server and database at each SBPS branch**. Head office is also deployed as its own independent instance if it uses the application. Every branch can continue routine work without public internet access and without another branch or head-office server being online.

There is **no shared live database, automatic replication, or automatic cross-branch synchronization in v1**. Branches must not copy PostgreSQL data directories or merge independently accepted financial transactions.

## 1. Logical architecture

Each branch is a self-contained installation:

```text
Branch server (one installation per branch)
  ├── Local HTTPS reverse proxy + web application
  ├── Django REST API
  ├── PostgreSQL database (this branch only)
  ├── Local document/report storage
  ├── Health checks and audit logs
  └── Backup/restore service
          |
          +-- Office PCs (browser over Ethernet/Wi-Fi)
          +-- Android devices (branch Wi-Fi, when client is implemented)
          +-- Encrypted local backup disk / rotated removable media

No runtime dependency on WAN, cloud database, another branch, or head office.
```

Use the same signed/versioned application release at every site, with a separate environment file, database, TLS identity, administrator provisioning, and backup destination for each branch.

## 2. Branch identity and data boundaries

Every installation must be provisioned with an immutable branch identity:
- Stable branch code, e.g. an SBPS-assigned code (do not invent production codes).
- Human-readable branch name and timezone (Asia/Dhaka).
- Unique installation ID and release version.
- Separate PostgreSQL database and database credentials.
- Separate TLS certificate/private key and server hostname.
- Branch-scoped users, roles, permissions, cash/bank accounts, and audit trail.

The branch identity must be attached to every operational record and financial transaction. Use globally unique record identifiers (UUIDs) where practical; human-facing receipt/voucher numbers may follow approved branch-specific numbering rules. Enforce uniqueness at the correct scope (for example branch + financial year + document type + serial), and enforce idempotency for retried mobile/API submissions.

The application must fail closed if branch identity is missing or inconsistent. Users must not be able to change the active branch by editing a request, URL, or client-side setting. Branch authorization must be enforced server-side for every list, detail, create, update, approval, report, export, and file access operation.

A branch database must not be configured to accept writes for another branch. Head-office staff access to a branch's records is not available in v1 unless that staff member is explicitly provisioned at that branch; central consolidated visibility is a later controlled exchange feature.

## 3. Network and offline behavior

- Normal login, member/samity management, loan processing, collections, savings, accounting and reporting must work with the WAN disconnected.
- PCs and supported Android devices connect only to their own branch server using its fixed LAN address or internal DNS name.
- Keep PostgreSQL private to the application network; do not expose port 5432 to staff devices or the internet.
- Do not expose the application directly to the public internet.
- Use a local HTTPS reverse proxy and an internal certificate authority or managed internal certificate. Install the trusted CA certificate on authorized PCs and Android devices.
- Firewall application access to the trusted branch LAN/VLAN.
- Do not disable authentication, CSRF, secure cookies, authorization, or audit controls because the system is offline.
- Do not use public CDNs, remote fonts, analytics, external authentication, or online licence checks for required workflows.

An internet outage must not stop a healthy branch LAN. A branch server, LAN, or power failure can still interrupt that branch; provide UPS protection and a tested recovery process.

## 4. Local data, documents, and backups

- PostgreSQL data remains on that branch server's local storage.
- Uploaded documents and generated reports remain on approved branch-local storage.
- Backups are stored separately from the live database, encrypted, checksummed, retained by generation, and rotated to disconnected removable media.
- Never keep the only backup on the server or same physical disk as the live database.
- Do not use consumer cloud-sync folders as a live PostgreSQL data directory.
- No automatic cloud backup or cross-branch replication is included in v1.
- Define retention, encryption key custody, physical storage, and access responsibilities with SBPS management.

Run scheduled backups at least daily; choose more frequent backups according to transaction volume and the approved recovery point objective (RPO). Define recovery time objective (RTO). A backup is not accepted until a restore has been demonstrated on a separate database/server. Include database, required uploaded files, configuration metadata (excluding plaintext secrets), and a release/version manifest in the recovery procedure.

## 5. Future inter-branch exchange (not v1)

Because each branch operates independently, head-office consolidated reporting requires a separate, controlled data-exchange design. Do not imply that consolidated figures are live or automatically current.

Before building exchange, SBPS must approve:
1. Which branch data may be exported and who may receive it.
2. A central reporting data model and source-branch provenance.
3. Stable global IDs, branch IDs, event/transaction IDs and schema versions.
4. Signed/encrypted export packages, checksums, export windows and import receipts.
5. Idempotent import, duplicate detection, validation and quarantine.
6. Conflict policy: financial records are not silently overwritten or merged.
7. Reconciliation totals for loans, savings, cash, bank, GL and transaction counts.
8. Correction/reversal workflows and complete exchange audit history.
9. Whether exchange is one-way reporting only or eventually permits controlled master-data distribution.

Initial recommended future design: **one-way, append-only branch export packages into a central reporting store**, with branch-originated records retained as authoritative. Do not implement bidirectional transaction synchronization until a separate conflict and accounting design is approved. Exports can be transferred on encrypted removable media when no inter-branch network is available.

## 6. Installation and release bundle

The repository now includes a production Compose topology with local web serving, a LAN-bound HTTPS reverse proxy, an internal-only container network, a separate image-only offline Compose file, branch TLS provisioning, and PowerShell image export/install scripts. These are implementation assets, not a verified installer: a real Windows branch-host build, TLS trust, WAN-disconnected test, and restore drill are still required.

The release bundle must contain:
1. Versioned backend and frontend images/assets, migrations, and release manifest.
2. Local web server and HTTPS reverse proxy configuration (`web/Dockerfile`, `web/nginx.conf`, `deployment/nginx.conf`).
3. Offline TLS certificate installation and renewal/replacement procedure.
4. Per-branch configuration template; never reuse secrets or private keys between branches.
5. Database initialization and first administrator provisioning.
6. Health checks, service restart policy, startup ordering, logs and disk-space alerts.
7. Install, upgrade, rollback, backup, restore and diagnostics scripts.
8. All container images and dependencies for the target CPU/OS, exported by `deployment/export-offline-bundle.ps1` with SHA-256 checksum; add a signed release manifest before production.
9. Branch provisioning checklist and branch acceptance-test record.

Build and verify the bundle on a connected staging machine, then transfer it to each branch using approved removable media. Installation and ordinary operation at the branch must not need internet access.

## 7. Server and site requirements

Finalize per branch:
- Dedicated server hardware, supported OS/runtime, SSD capacity and expansion.
- Fixed LAN IP, internal DNS name, router/firewall and Wi-Fi coverage.
- UPS sizing, safe shutdown and power restoration behavior.
- Physical access controls, administrator access, ventilation and secure cabinet.
- Separate backup disk and encrypted removable media.
- Replacement hardware or documented rebuild/recovery plan.
- Named branch custodian and head-office release/backup oversight roles.

Do not use an ordinary staff workstation as a production server if it is regularly shut down, shared for unrelated work, or accessible to unauthorized users.

## 8. Offline acceptance tests

At every branch, disconnect WAN while keeping the local server and LAN running. Verify:
- Authorized branch users can sign in and cannot access another branch's records.
- Member, samity, loan, savings, collection, advance adjustment, rebate, write-off, reversal, accounting and reporting workflows work as implemented.
- Receipts, statements and reports render and print locally.
- Bangla fonts and all required assets load locally.
- No required request reaches a public internet host.
- Rebooting server does not lose committed transactions.
- Client timeout/retry does not duplicate a receipt, payment, approval or journal.
- Two users submitting concurrent transactions preserve balances and balanced journals.
- Backup and restore work without cloud services.
- Asia/Dhaka dates and financial-year boundaries are correct.
- A branch server outage does not affect another branch's installation.

## 9. Release gates

Do not enter real member data or process live financial transactions until every pilot branch has:
- Accountant-approved loan/savings/GL reconciliation and balanced journal tests.
- Verified server-side branch isolation and maker-checker/audit controls.
- Offline LAN and concurrent-transaction acceptance tests.
- Local HTTPS and security review.
- Encrypted backup and successful restore drill.
- User acceptance, training, support ownership and management sign-off.

## Out of scope for offline v1

Cloud hosting/database, public remote access, automatic inter-branch sync, central live dashboards, Android offline queue with later synchronization, and internet-dependent payment-provider integrations. These require separately approved designs. The system remains a development project until the release gates are passed.
