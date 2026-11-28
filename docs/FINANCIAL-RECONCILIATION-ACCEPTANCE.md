# SBPS Microfinance — Financial Reconciliation Acceptance Matrix

**Purpose:** accountant-facing acceptance record for synthetic-data testing before a controlled branch pilot. This document is a test plan, not a chart-of-accounts approval or authorization to post live transactions.

## 1. Required transaction-to-ledger evidence

| Workflow | Expected debit | Expected credit | Required control |
|---|---|---|---|
| Loan disbursement | Loan receivable | Configured cash/bank settlement account | Loan account, installment schedule and posted voucher agree |
| Loan repayment | Configured cash/bank settlement account | Loan principal receivable and applicable interest income | Receipt is unique; allocation does not exceed amount due; schedule and GL agree |
| Loan advance receipt | Configured cash/bank settlement account | Loan advance liability | Unapplied amount remains a liability |
| Advance adjustment | Loan advance liability | Loan receivable and applicable income allocation | Applied amount cannot exceed available advance or outstanding installment |
| Savings deposit | Configured cash/bank settlement account | Member savings liability | Account balance equals transaction history and GL control |
| Savings withdrawal | Member savings liability | Configured cash/bank settlement account | Minimum balance and withdrawable rules enforced |
| Savings interest | Savings interest expense | Member savings liability | Interest calculation approved; subledger and GL agree |
| Principal write-off | Approved write-off expense | Loan receivable | Independent approval, reason and audit trail required |
| Reversal | Exact opposite of the original posted journal | Exact opposite of the original posted journal | Independent reviewer; one reversal only; subledger restored |
| Rebate / fee / insurance / provision | Product-specific approved accounts | Product-specific approved accounts | Accountant-approved mapping and policy calculation required |

The actual configured accounts in `AccountingSettings` must be checked against SBPS's approved chart of accounts. Do not infer that a technically balanced voucher is necessarily the correct accounting treatment.

## 2. Report and balance assertions

A synthetic branch dataset must satisfy all of the following at the same as-of date:

1. Every posted journal has at least two lines and total debits equal total credits.
2. Trial balance total debit balances equal total credit balances.
3. Balance sheet assets equal liabilities plus equity plus current surplus/deficit.
4. Outstanding loan principal by member/loan/installment equals the mapped loan-receivable GL control balance.
5. Member savings transaction balances equal the mapped savings-liability GL control balance.
6. Cashbook/bankbook movements agree to the corresponding cash/bank GL account for the same period.
7. External bank statement reconciliation identifies all unmatched, duplicate, stale and unpresented items; book balance must not be silently overwritten.
8. Teller expected cash equals opening cash plus posted cash debits less posted cash credits; counted cash and variance are separately recorded.
9. Reversals restore the affected subledger and post a separately identifiable opposite journal.
10. Branch users cannot query another branch's financial reports by changing request parameters or related-object IDs.

## 3. Automated evidence currently in the repository

The `FinancialLifecycleEndToEndTests` suite exercises synthetic loan disbursement, repayment, savings deposits/withdrawals, duplicate receipt protection, failed-post rollback, advance receipt/application, write-off approval, loan/savings reversals, and loan/savings subledger-to-GL comparisons. The main lifecycle test also checks trial balance, balance sheet, income/expenditure and bankbook outputs. Reversal tests assert that loan and savings subledgers reconcile after reversal.

Backend CI runs the complete `core` test suite against PostgreSQL. The latest verified CI run passed these tests and the Django/migration checks. The CI evidence does not replace external bank statement testing, concurrent load testing, accountant review, or live branch acceptance.

## 4. Mandatory manual accountant sign-off

Before pilot opening balances or live transactions are entered, the branch accountant and SBPS finance authority must:

- Approve chart-of-accounts codes, account types and every operational mapping.
- Approve product rates, installment allocation order, rebates, advance adjustment, write-off and savings-interest policies.
- Reconcile opening loan principal and member savings account-by-account to the approved cut-off.
- Reconcile cash counts and bank statements to opening GL balances.
- Review trial balance, balance sheet, income/expenditure and cashbook/bankbook outputs.
- Verify MRA/PKSF report definitions, period boundaries and rounding against approved source records.
- Sign and date the branch acceptance evidence and retain the source reports.

## 5. Outstanding technical gates

- Concurrent collections and savings postings under real PostgreSQL transaction contention.
- Duplicate/retry tests across client timeouts and network interruptions.
- Independent external bank statement reconciliation fixtures.
- Reconciliation after every reversal, rebate, write-off, advance adjustment, interest accrual and opening-balance batch.
- Month-end/year-end, financial-year rollover, date cut-off and Asia/Dhaka timezone tests.
- A complete isolated backup/restore followed by the same financial reconciliation checks.

**Release rule:** no real member records, deposits, disbursements or collections until all manual and technical gates above are complete and signed.