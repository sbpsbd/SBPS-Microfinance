# SBPS Microfinance Android Beta 0.1

This is an **internal UI preview**, not a production field application.

## Build an installable preview APK

Push changes to `release/android-beta-0.1` or manually run **Actions → Android Beta APK → Run workflow**. The workflow:

1. Installs the Expo dependencies.
2. Generates the native Android project.
3. Builds a debug-signed APK.
4. Publishes the APK as the workflow artifact `sbps-microfinance-android-beta-0.1.0` for 14 days.

Download the APK from the successful GitHub Actions run under **Artifacts**. Install it on an Android test device after allowing installation from the browser/file manager used to open the APK.

## Local development

Install Node.js 20 LTS, then run:

```powershell
npm install
npx expo start
```

## Beta limitations

This beta currently contains a bilingual product preview screen only. It does not implement staff login, secure token storage, branch-server/API connection, member records, loan applications, disbursement, collections, savings posting, accounting, receipts, offline data capture, or synchronization.

Use synthetic/demo information only. Do not enter real member identities, NID details, savings balances, loan balances, or live financial transactions.

The GitHub Actions APK is debug-signed for controlled testing. It is not a Google Play production bundle and must not be distributed as a production release. A production-signed internal Play testing build requires verified application signing credentials and a configured Play Console release.
