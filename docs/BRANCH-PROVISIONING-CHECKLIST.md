# SBPS Branch Provisioning and Go-Live Checklist

Use this checklist for every branch installation. A branch is not ready for live transactions until every mandatory item is completed and signed off. Never reuse another branch's database, secrets, TLS private key, backup set or installation identity.

## A. Site and identity

- [ ] SBPS management approves branch name and permanent branch code.
- [ ] Assign a unique installation ID and record software release/version.
- [ ] Record site address, responsible branch manager and technical custodian.
- [ ] Confirm the branch is an independent installation; no shared live DB.
- [ ] Record server asset tag, serial number, CPU/RAM/storage and OS version.

## B. Server and network

- [ ] Dedicated supported server hardware and SSD health verified.
- [ ] Static LAN IP and internal DNS/hostname assigned.
- [ ] Router, switch, Wi-Fi and firewall configuration documented.
- [ ] Only authorized branch LAN clients can reach the application.
- [ ] PostgreSQL is private to the application network; port 5432 is not exposed to staff VLAN or WAN.
- [ ] No public port forwarding or remote administration exposure.
- [ ] UPS runtime and safe shutdown/restart tested.
- [ ] Server physical access restricted; administrator accounts controlled.

## C. Security and application setup

- [ ] Install approved signed/checksummed offline release bundle.
- [ ] Generate unique Django secret, database password and other credentials for this branch.
- [ ] Create unique TLS certificate/private key for this branch hostname.
- [ ] Install trusted local CA certificate on authorized workstations/devices.
- [ ] Configure immutable branch code and installation identity.
- [ ] Initialize this branch's empty database and run reviewed migrations.
- [ ] Create first administrator through approved provisioning process.
- [ ] Configure least-privilege roles, maker-checker separation and user offboarding.
- [ ] Confirm server-side branch isolation tests pass.
- [ ] Confirm all required assets, fonts and workflows load without internet.

## D. Finance and master data

- [ ] SBPS approves branch chart-of-accounts and accounting mappings.
- [ ] Configure cash/bank accounts, products, fees, holidays and approval ceilings.
- [ ] Verify financial year, Asia/Dhaka timezone and receipt/voucher numbering.
- [ ] Define opening balance cut-off and independently reconcile GL and member subledgers.
- [ ] Accountant signs off trial balance, cashbook, loan and savings controls.
- [ ] Use synthetic test records until opening balances and live-data authorization are approved.

## E. Backup and recovery

- [ ] Configure encrypted local backup destination separate from live DB disk.
- [ ] Configure retention and rotate encrypted removable media.
- [ ] Record encryption key custody and authorized restore personnel.
- [ ] Run backup and verify checksum.
- [ ] Restore to a separate database/server and verify application startup and sample reports.
- [ ] Record backup RPO and recovery RTO approved by management.
- [ ] Document server replacement and disaster recovery contacts.

## F. Branch acceptance tests

- [ ] Disconnect WAN; confirm normal workflows remain available over LAN.
- [ ] Verify member, loan, collection, savings, accounting and reports.
- [ ] Verify receipts and Bangla/English printouts.
- [ ] Test concurrent transactions and duplicate/retry protection.
- [ ] Test approval/reversal and audit history.
- [ ] Verify a branch user cannot view or modify another branch's records.
- [ ] Reboot server and confirm committed data remains.
- [ ] Simulate client and server interruption; verify safe recovery.
- [ ] Confirm backup/restore after WAN is disconnected.
- [ ] Branch staff complete UAT and training.

## G. Approval record

- Branch manager: ____________________  Date: __________
- Branch accountant: __________________  Date: __________
- IT/technical custodian: ______________  Date: __________
- SBPS management authorization: ______  Date: __________

**Go-live rule:** do not process real member data or live financial transactions if any mandatory security, accounting, restore, branch-isolation or acceptance item remains incomplete.
