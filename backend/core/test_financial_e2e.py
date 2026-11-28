from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from .models import (
    AccountingSettings, Branch, ChartOfAccount, Installment, JournalEntry,
    JournalLine, LoanApplication, LoanProduct, LoanAccount, Member,
    Organization, SavingsAccount, SavingsProduct, StaffProfile,
)
from .views import LoanApplicationViewSet, LoanAccountViewSet, SavingsAccountViewSet


class FinancialLifecycleEndToEndTests(TestCase):
    """Exercise real API actions and verify their posted GL/subledger effects."""

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = get_user_model().objects.create_user(username="finance-e2e-admin")
        self.org = Organization.objects.create(name="SBPS E2E", short_name="E2E")
        self.branch = Branch.objects.create(
            organization=self.org, name="E2E Branch", code="E2E-BR"
        )
        StaffProfile.objects.create(user=self.user, role="admin", branch=None)
        self.member = Member.objects.create(
            branch=self.branch, member_no="E2E-M-001", full_name="E2E Member",
            status="active", approval_status="approved",
        )
        self.cash = ChartOfAccount.objects.create(
            code="E2E-100", name="Cash", account_type="asset"
        )
        self.bank = ChartOfAccount.objects.create(
            code="E2E-101", name="Bank", account_type="asset"
        )
        self.mobile = ChartOfAccount.objects.create(
            code="E2E-102", name="Mobile Money", account_type="asset"
        )
        self.loan_gl = ChartOfAccount.objects.create(
            code="E2E-120", name="Loan Receivable", account_type="asset"
        )
        self.interest_gl = ChartOfAccount.objects.create(
            code="E2E-400", name="Loan Interest Income", account_type="income"
        )
        self.savings_gl = ChartOfAccount.objects.create(
            code="E2E-210", name="Member Savings Liability", account_type="liability"
        )
        AccountingSettings.objects.create(
            cash_account=self.cash, bank_account=self.bank,
            mobile_money_account=self.mobile, other_receipts_account=self.mobile,
            loan_receivable_account=self.loan_gl,
            loan_interest_income_account=self.interest_gl,
            member_savings_liability_account=self.savings_gl,
        )
        self.loan_product = LoanProduct.objects.create(
            name="E2E General Loan", code="E2E-LN", annual_interest_rate=0,
            min_amount=100, max_amount=50000, min_periods=1, max_periods=52,
        )

    def call_action(self, viewset, action, payload, pk=None):
        path = f"/api/{viewset.__name__.lower()}/"
        request = self.factory.post(path, payload, format="json")
        force_authenticate(request, user=self.user)
        response = viewset.as_view({"post": action})(request, **({"pk": pk} if pk else {}))
        return response

    def gl_net(self, account):
        lines = JournalLine.objects.filter(
            account=account, entry__status="posted"
        )
        debit = sum(lines.values_list("debit", flat=True), Decimal("0.00"))
        credit = sum(lines.values_list("credit", flat=True), Decimal("0.00"))
        return debit - credit

    def assert_all_posted_journals_balance(self):
        for entry in JournalEntry.objects.filter(status="posted"):
            lines = list(entry.lines.all())
            self.assertGreaterEqual(len(lines), 2, entry.voucher_no)
            self.assertEqual(
                sum((line.debit for line in lines), Decimal("0.00")),
                sum((line.credit for line in lines), Decimal("0.00")),
                entry.voucher_no,
            )

    def test_disbursement_repayment_savings_and_gl_reconcile_end_to_end(self):
        today = timezone.localdate()
        application = LoanApplication.objects.create(
            member=self.member, product=self.loan_product,
            requested_amount=Decimal("1000.00"), requested_periods=2,
            purpose="E2E lifecycle", applied_by=self.user, status="approved",
        )

        # Approved application -> loan account + repayment schedule + balanced disbursement voucher.
        disburse = self.factory.post(
            f"/api/loan-applications/{application.pk}/disburse/",
            {"disbursed_on": today.isoformat()}, format="json",
        )
        force_authenticate(disburse, user=self.user)
        disbursed = LoanApplicationViewSet.as_view({"post": "disburse"})(
            disburse, pk=application.pk
        )
        self.assertEqual(disbursed.status_code, 201, disbursed.data)
        loan = LoanAccount.objects.get(application=application)
        self.assertEqual(loan.status, "active")
        self.assertEqual(loan.installments.count(), 2)
        self.assertEqual(
            JournalEntry.objects.filter(source_reference=f"loan_disbursement:{loan.pk}").count(), 1
        )

        # Collect the complete schedule via the bank channel (no field cash-sheet dependency).
        total_due = sum(
            (row.outstanding for row in loan.installments.all()), Decimal("0.00")
        )
        collect = self.factory.post(
            f"/api/loan-accounts/{loan.pk}/collect/",
            {
                "receipt_no": "E2E-RCPT-001", "amount": str(total_due),
                "received_on": today.isoformat(), "payment_channel": "bank",
                "reference": "E2E bank receipt",
            }, format="json",
        )
        force_authenticate(collect, user=self.user)
        collected = LoanAccountViewSet.as_view({"post": "collect"})(collect, pk=loan.pk)
        self.assertEqual(collected.status_code, 201, collected.data)
        loan.refresh_from_db()
        self.assertEqual(loan.status, "closed")
        self.assertEqual(
            sum((row.outstanding for row in loan.installments.all()), Decimal("0.00")),
            Decimal("0.00"),
        )
        self.assertEqual(
            JournalEntry.objects.filter(source_reference=f"loan_repayment:{loan.repayments.get().pk}").count(),
            1,
        )

        # Savings deposit and partial withdrawal both create their own operational vouchers.
        savings_product = SavingsProduct.objects.create(
            name="E2E Savings", code="E2E-SV", annual_interest_rate=0,
            minimum_balance=Decimal("50.00"), is_withdrawable=True,
        )
        savings = SavingsAccount.objects.create(
            member=self.member, product=savings_product,
            account_no="E2E-SV-0001", opened_on=today,
        )
        deposit = self.factory.post(
            f"/api/savings-accounts/{savings.pk}/transact/",
            {
                "transaction_no": "E2E-SV-DEP-001", "transaction_type": "deposit",
                "amount": "500.00", "transaction_date": today.isoformat(), "channel": "bank",
            }, format="json",
        )
        force_authenticate(deposit, user=self.user)
        deposited = SavingsAccountViewSet.as_view({"post": "transact"})(deposit, pk=savings.pk)
        self.assertEqual(deposited.status_code, 201, deposited.data)
        self.assertEqual(Decimal(str(deposited.data["balance"])), Decimal("500.00"))

        withdrawal = self.factory.post(
            f"/api/savings-accounts/{savings.pk}/transact/",
            {
                "transaction_no": "E2E-SV-WD-001", "transaction_type": "withdrawal",
                "amount": "125.00", "transaction_date": today.isoformat(), "channel": "bank",
            }, format="json",
        )
        force_authenticate(withdrawal, user=self.user)
        withdrawn = SavingsAccountViewSet.as_view({"post": "transact"})(withdrawal, pk=savings.pk)
        self.assertEqual(withdrawn.status_code, 201, withdrawn.data)
        savings.refresh_from_db()
        self.assertEqual(Decimal(str(savings.balance)), Decimal("375.00"))

        # Reconcile loan principal and savings liability subledgers against their GL control accounts.
        loan_subledger = sum(
            (row.principal_due - row.principal_paid for row in Installment.objects.filter(loan=loan)),
            Decimal("0.00"),
        )
        savings_subledger = savings.balance
        self.assertEqual(loan_subledger, -self.gl_net(self.loan_gl))
        self.assertEqual(savings_subledger, -self.gl_net(self.savings_gl))
        self.assert_all_posted_journals_balance()

        expected_sources = [
            f"loan_disbursement:{loan.pk}",
            f"loan_repayment:{loan.repayments.get().pk}",
        ]
        self.assertTrue(all(
            JournalEntry.objects.filter(source_reference=source, status="posted").exists()
            for source in expected_sources
        ))
        self.assertEqual(
            JournalEntry.objects.filter(source_reference__startswith="savings_transaction:").count(), 2
        )

        # The published statements and bankbook must reconcile to these same posted entries.
        client = APIClient()
        client.force_authenticate(user=self.user)
        trial = client.get(reverse("trial-balance"), {"date_from": today.isoformat(), "date_to": today.isoformat()})
        self.assertEqual(trial.status_code, 200, trial.data)
        self.assertTrue(trial.data["balanced"])
        self.assertEqual(trial.data["total_debit"], trial.data["total_credit"])

        balance_sheet = client.get(
            reverse("balance-sheet"), {"date_from": today.isoformat(), "date_to": today.isoformat()}
        )
        self.assertEqual(balance_sheet.status_code, 200, balance_sheet.data)
        self.assertTrue(balance_sheet.data["balanced"])

        income_expenditure = client.get(
            reverse("income-expenditure"), {"date_from": today.isoformat(), "date_to": today.isoformat()}
        )
        self.assertEqual(income_expenditure.status_code, 200, income_expenditure.data)
        self.assertEqual(
            income_expenditure.data["surplus_or_deficit"],
            income_expenditure.data["total_income"] - income_expenditure.data["total_expenditure"],
        )

        bankbook = client.get(
            reverse("cashbook"),
            {"account_id": self.bank.pk, "date_from": today.isoformat(), "date_to": today.isoformat()},
        )
        self.assertEqual(bankbook.status_code, 200, bankbook.data)
        self.assertEqual(
            bankbook.data["closing_debit_less_credit"],
            bankbook.data["period_debit"] - bankbook.data["period_credit"],
        )
        self.assertEqual(
            bankbook.data["period_debit"] - bankbook.data["period_credit"],
            total_due + Decimal("500.00") - Decimal("125.00"),
        )

    def test_withdrawal_cannot_breach_minimum_balance_and_posts_nothing(self):
        today = timezone.localdate()
        product = SavingsProduct.objects.create(
            name="Protected Savings", code="E2E-SV-MIN", annual_interest_rate=0,
            minimum_balance=Decimal("100.00"), is_withdrawable=True,
        )
        account = SavingsAccount.objects.create(
            member=self.member, product=product, account_no="E2E-SV-0002", opened_on=today,
        )
        from .models import SavingsTransaction
        SavingsTransaction.objects.create(
            account=account, transaction_no="E2E-SEED-001", transaction_type="deposit",
            amount=Decimal("150.00"), transaction_date=today, channel="bank", received_by=self.user,
        )
        request = self.factory.post(
            f"/api/savings-accounts/{account.pk}/transact/",
            {
                "transaction_no": "E2E-SV-WD-FAIL", "transaction_type": "withdrawal",
                "amount": "60.00", "transaction_date": today.isoformat(), "channel": "bank",
            }, format="json",
        )
        force_authenticate(request, user=self.user)
        response = SavingsAccountViewSet.as_view({"post": "transact"})(request, pk=account.pk)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(account.balance, Decimal("150.00"))
        self.assertFalse(JournalEntry.objects.filter(
            source_reference__startswith="savings_transaction:"
        ).exists())


    def test_failed_repayment_gl_post_rolls_back_receipt_and_allocations(self):
        today = timezone.localdate()
        application = LoanApplication.objects.create(
            member=self.member, product=self.loan_product,
            requested_amount=Decimal("600.00"), requested_periods=1,
            purpose="Rollback test", applied_by=self.user, status="approved",
        )
        request = self.factory.post(
            f"/api/loan-applications/{application.pk}/disburse/",
            {"disbursed_on": today.isoformat()}, format="json",
        )
        force_authenticate(request, user=self.user)
        response = LoanApplicationViewSet.as_view({"post": "disburse"})(request, pk=application.pk)
        self.assertEqual(response.status_code, 201, response.data)
        loan = LoanAccount.objects.get(application=application)
        due = sum((item.outstanding for item in loan.installments.all()), Decimal("0.00"))

        # Simulate a broken chart mapping after disbursement. The operational action
        # must roll back its receipt, allocation and installment mutations.
        self.bank.is_active = False
        self.bank.save(update_fields=["is_active"])
        collect = self.factory.post(
            f"/api/loan-accounts/{loan.pk}/collect/",
            {
                "receipt_no": "E2E-ROLLBACK-001", "amount": str(due),
                "received_on": today.isoformat(), "payment_channel": "bank",
            }, format="json",
        )
        force_authenticate(collect, user=self.user)
        failed = LoanAccountViewSet.as_view({"post": "collect"})(collect, pk=loan.pk)
        self.assertEqual(failed.status_code, 400)
        from .models import Repayment
        self.assertFalse(Repayment.objects.filter(receipt_no="E2E-ROLLBACK-001").exists())
        self.assertEqual(
            sum((item.outstanding for item in loan.installments.all()), Decimal("0.00")),
            due,
        )
        self.assertFalse(JournalEntry.objects.filter(
            source_reference__startswith="loan_repayment:"
        ).exists())


    def create_active_loan(self, application_suffix):
        today = timezone.localdate()
        application = LoanApplication.objects.create(
            member=self.member, product=self.loan_product,
            requested_amount=Decimal("1000.00"), requested_periods=2,
            purpose=f"Boundary test {application_suffix}", applied_by=self.user, status="approved",
        )
        request = self.factory.post(
            f"/api/loan-applications/{application.pk}/disburse/",
            {"disbursed_on": today.isoformat()}, format="json",
        )
        force_authenticate(request, user=self.user)
        response = LoanApplicationViewSet.as_view({"post": "disburse"})(
            request, pk=application.pk
        )
        self.assertEqual(response.status_code, 201, response.data)
        return LoanAccount.objects.get(application=application)

    def collect_amount(self, loan, receipt_no, amount):
        request = self.factory.post(
            f"/api/loan-accounts/{loan.pk}/collect/",
            {
                "receipt_no": receipt_no, "amount": str(amount),
                "received_on": timezone.localdate().isoformat(),
                "payment_channel": "bank", "reference": "E2E boundary test",
            }, format="json",
        )
        force_authenticate(request, user=self.user)
        return LoanAccountViewSet.as_view({"post": "collect"})(request, pk=loan.pk)

    def test_partial_repayment_keeps_loan_open_and_reconciles_remaining_principal(self):
        loan = self.create_active_loan("partial")
        installment = loan.installments.first()
        due_before = installment.outstanding
        response = self.collect_amount(loan, "E2E-PARTIAL-001", Decimal("100.00"))
        self.assertEqual(response.status_code, 201, response.data)
        loan.refresh_from_db()
        installment.refresh_from_db()
        self.assertEqual(loan.status, "active")
        self.assertEqual(installment.status, "partial")
        self.assertEqual(installment.outstanding, due_before - Decimal("100.00"))
        self.assertEqual(
            JournalEntry.objects.filter(
                source_reference=f"loan_repayment:{loan.repayments.get().pk}", status="posted"
            ).count(), 1,
        )
        principal_remaining = sum(
            (item.principal_due - item.principal_paid for item in loan.installments.all()),
            Decimal("0.00"),
        )
        self.assertEqual(principal_remaining, self.gl_net(self.loan_gl))
        self.assert_all_posted_journals_balance()

    def test_overpayment_is_rejected_without_receipt_or_gl_mutation(self):
        loan = self.create_active_loan("overpayment")
        due = sum((item.outstanding for item in loan.installments.all()), Decimal("0.00"))
        before_entries = JournalEntry.objects.count()
        response = self.collect_amount(loan, "E2E-OVERPAY-001", due + Decimal("0.01"))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(loan.repayments.filter(receipt_no="E2E-OVERPAY-001").exists())
        self.assertEqual(JournalEntry.objects.count(), before_entries)
        self.assertEqual(
            sum((item.outstanding for item in loan.installments.all()), Decimal("0.00")),
            due,
        )

    def test_duplicate_receipt_number_is_rejected_without_second_posting(self):
        loan = self.create_active_loan("duplicate")
        self.assertEqual(
            self.collect_amount(loan, "E2E-DUPLICATE-001", Decimal("100.00")).status_code,
            201,
        )
        count_before = JournalEntry.objects.filter(
            source_reference__startswith="loan_repayment:"
        ).count()
        duplicate = self.collect_amount(loan, "E2E-DUPLICATE-001", Decimal("100.00"))
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(loan.repayments.filter(receipt_no="E2E-DUPLICATE-001").count(), 1)
        self.assertEqual(
            JournalEntry.objects.filter(source_reference__startswith="loan_repayment:").count(),
            count_before,
        )

    def create_savings_account(self, suffix, *, withdrawable=True):
        today = timezone.localdate()
        product = SavingsProduct.objects.create(
            name=f"E2E Savings {suffix}", code=f"E2E-SV-{suffix}",
            annual_interest_rate=0, minimum_balance=Decimal("0.00"),
            is_withdrawable=withdrawable,
        )
        return SavingsAccount.objects.create(
            member=self.member, product=product,
            account_no=f"E2E-SV-{suffix}", opened_on=today,
        )

    def savings_transaction(self, account, transaction_no, transaction_type, amount):
        request = self.factory.post(
            f"/api/savings-accounts/{account.pk}/transact/",
            {
                "transaction_no": transaction_no, "transaction_type": transaction_type,
                "amount": str(amount), "transaction_date": timezone.localdate().isoformat(),
                "channel": "bank",
            }, format="json",
        )
        force_authenticate(request, user=self.user)
        return SavingsAccountViewSet.as_view({"post": "transact"})(request, pk=account.pk)

    def test_duplicate_savings_transaction_number_is_rejected_without_second_posting(self):
        account = self.create_savings_account("DUP")
        first = self.savings_transaction(account, "E2E-SV-DUP-001", "deposit", "200.00")
        self.assertEqual(first.status_code, 201, first.data)
        count_before = JournalEntry.objects.filter(
            source_reference__startswith="savings_transaction:"
        ).count()
        duplicate = self.savings_transaction(account, "E2E-SV-DUP-001", "deposit", "200.00")
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(account.transactions.filter(transaction_no="E2E-SV-DUP-001").count(), 1)
        self.assertEqual(
            JournalEntry.objects.filter(source_reference__startswith="savings_transaction:").count(),
            count_before,
        )
        self.assertEqual(account.balance, Decimal("200.00"))

    def test_non_withdrawable_savings_product_rejects_withdrawal_without_posting(self):
        account = self.create_savings_account("LOCKED", withdrawable=False)
        deposit = self.savings_transaction(account, "E2E-SV-LOCKED-DEP", "deposit", "300.00")
        self.assertEqual(deposit.status_code, 201, deposit.data)
        count_before = JournalEntry.objects.filter(
            source_reference__startswith="savings_transaction:"
        ).count()
        withdrawal = self.savings_transaction(
            account, "E2E-SV-LOCKED-WD", "withdrawal", "50.00"
        )
        self.assertEqual(withdrawal.status_code, 400)
        self.assertEqual(account.balance, Decimal("300.00"))
        self.assertFalse(account.transactions.filter(
            transaction_no="E2E-SV-LOCKED-WD"
        ).exists())
        self.assertEqual(
            JournalEntry.objects.filter(source_reference__startswith="savings_transaction:").count(),
            count_before,
        )

    def test_closed_savings_account_rejects_transaction_without_posting(self):
        account = self.create_savings_account("CLOSED")
        account.status = "closed"
        account.save(update_fields=["status"])
        before = JournalEntry.objects.count()
        response = self.savings_transaction(account, "E2E-SV-CLOSED-001", "deposit", "100.00")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(account.transactions.filter(
            transaction_no="E2E-SV-CLOSED-001"
        ).exists())
        self.assertEqual(JournalEntry.objects.count(), before)

    def test_savings_transaction_works_through_registered_http_route(self):
        account = self.create_savings_account("HTTP")
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.post(
            reverse("savings-account-transact", kwargs={"pk": account.pk}),
            {
                "transaction_no": "E2E-SV-HTTP-001", "transaction_type": "deposit",
                "amount": "125.00", "transaction_date": timezone.localdate().isoformat(),
                "channel": "bank",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        account.refresh_from_db()
        self.assertEqual(account.balance, Decimal("125.00"))
        self.assertEqual(
            JournalEntry.objects.filter(
                source_reference=f"savings_transaction:{account.transactions.get().pk}",
                status="posted",
            ).count(),
            1,
        )

    def test_branch_subledger_reconciliation_matches_loan_and_savings_control_accounts(self):
        loan = self.create_active_loan("branch-reconciliation")
        repayment = self.collect_amount(loan, "E2E-RECON-RCPT-001", Decimal("100.00"))
        self.assertEqual(repayment.status_code, 201, repayment.data)

        savings = self.create_savings_account("RECON")
        deposit = self.savings_transaction(savings, "E2E-RECON-SV-DEP", "deposit", "500.00")
        self.assertEqual(deposit.status_code, 201, deposit.data)
        withdrawal = self.savings_transaction(savings, "E2E-RECON-SV-WD", "withdrawal", "125.00")
        self.assertEqual(withdrawal.status_code, 201, withdrawal.data)

        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get(
            reverse("subledger-reconciliation"),
            {"branch_id": self.branch.pk},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["branches"]), 1)
        branch = response.data["branches"][0]
        self.assertEqual(branch["branch_id"], self.branch.pk)
        self.assertEqual(branch["loan_principal"]["subledger_outstanding"], Decimal("900.00"))
        self.assertEqual(branch["loan_principal"]["gl_debit_balance"], Decimal("900.00"))
        self.assertEqual(branch["loan_principal"]["difference"], Decimal("0.00"))
        self.assertEqual(branch["member_savings"]["subledger_liability"], Decimal("375.00"))
        self.assertEqual(branch["member_savings"]["gl_credit_balance"], Decimal("375.00"))
        self.assertEqual(branch["member_savings"]["difference"], Decimal("0.00"))
        self.assertTrue(branch["reconciled"])
        self.assertTrue(response.data["all_reconciled"])

    def test_branch_reconciliation_respects_assigned_staff_branch_scope(self):
        other_branch = Branch.objects.create(
            organization=self.org, name="Other E2E Branch", code="E2E-OTHER"
        )
        branch_user = get_user_model().objects.create_user(username="finance-e2e-branch-user")
        StaffProfile.objects.create(user=branch_user, role="accountant", branch=self.branch)
        client = APIClient()
        client.force_authenticate(user=branch_user)

        own_branch = client.get(reverse("subledger-reconciliation"))
        self.assertEqual(own_branch.status_code, 200, own_branch.data)
        self.assertEqual(
            [row["branch_id"] for row in own_branch.data["branches"]],
            [self.branch.pk],
        )

        forbidden = client.get(
            reverse("subledger-reconciliation"),
            {"branch_id": other_branch.pk},
        )
        self.assertEqual(forbidden.status_code, 400)

    def test_loan_repayment_works_through_registered_http_route(self):
        loan = self.create_active_loan("HTTP-collection")
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.post(
            reverse("loan-account-collect", kwargs={"pk": loan.pk}),
            {
                "receipt_no": "E2E-HTTP-RCPT-001", "amount": "100.00",
                "received_on": timezone.localdate().isoformat(),
                "payment_channel": "bank", "reference": "Routed API test",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        loan.refresh_from_db()
        self.assertEqual(loan.status, "active")
        self.assertEqual(loan.repayments.filter(receipt_no="E2E-HTTP-RCPT-001").count(), 1)
        self.assertEqual(
            JournalEntry.objects.filter(
                source_reference=f"loan_repayment:{loan.repayments.get().pk}",
                status="posted",
            ).count(),
            1,
        )



    def create_finance_reviewer(self):
        reviewer = get_user_model().objects.create_user(username="finance-e2e-independent-reviewer")
        StaffProfile.objects.create(user=reviewer, role="accountant", branch=self.branch)
        return reviewer

    def test_advance_receipt_application_releases_liability_and_posts_balanced_gl(self):
        from django.urls import reverse

        loan = self.create_active_loan("advance")
        advance_liability = ChartOfAccount.objects.create(
            code="E2E-220", name="Loan Advance Liability", account_type="liability"
        )
        settings = AccountingSettings.objects.get(pk=1)
        settings.loan_advance_liability_account = advance_liability
        settings.save()
        client = APIClient()
        client.force_authenticate(user=self.user)
        today = timezone.localdate()
        created = client.post(
            reverse("loan-advance-receipt-list"),
            {
                "loan": loan.pk, "receipt_no": "E2E-ADV-001", "amount": "100.00",
                "received_on": today.isoformat(), "payment_channel": "bank",
                "reference": "Advance lifecycle test",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        receipt_id = created.data["id"]
        applied = client.post(
            reverse("loan-advance-receipt-apply", kwargs={"pk": receipt_id}),
            {"amount": "100.00", "adjusted_on": today.isoformat()},
            format="json",
        )
        self.assertEqual(applied.status_code, 200, applied.data)
        self.assertEqual(Decimal(str(applied.data["available_balance"])), Decimal("0.00"))
        self.assertEqual(self.gl_net(advance_liability), Decimal("0.00"))
        self.assertTrue(JournalEntry.objects.filter(
            source_reference=f"loan_advance_receipt:{receipt_id}", status="posted"
        ).exists())
        self.assertTrue(JournalEntry.objects.filter(
            source_reference__startswith=f"loan_advance_apply:{receipt_id}:", status="posted"
        ).exists())
        self.assert_all_posted_journals_balance()

    def test_principal_writeoff_requires_independent_approval_and_reconciles_gl(self):
        from django.urls import reverse

        loan = self.create_active_loan("writeoff")
        expense = ChartOfAccount.objects.create(
            code="E2E-510", name="Loan Write-off Expense", account_type="expense"
        )
        settings = AccountingSettings.objects.get(pk=1)
        settings.loan_writeoff_expense_account = expense
        settings.save()
        before = sum(
            (row.principal_due - row.principal_paid for row in loan.installments.all()),
            Decimal("0.00"),
        )
        client = APIClient()
        client.force_authenticate(user=self.user)
        today = timezone.localdate()
        requested = client.post(
            reverse("loan-writeoff-list"),
            {
                "loan": loan.pk, "reference": "E2E-WO-001", "principal_amount": "100.00",
                "reason": "End-to-end controlled write-off test", "effective_on": today.isoformat(),
            },
            format="json",
        )
        self.assertEqual(requested.status_code, 201, requested.data)
        writeoff_id = requested.data["id"]
        self.assertEqual(requested.data["status"], "pending")
        reviewer = self.create_finance_reviewer()
        client.force_authenticate(user=reviewer)
        approved = client.post(
            reverse("loan-writeoff-approve", kwargs={"pk": writeoff_id}), {}, format="json"
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data["status"], "approved")
        loan.refresh_from_db()
        after = sum(
            (row.principal_due - row.principal_paid for row in loan.installments.all()),
            Decimal("0.00"),
        )
        self.assertEqual(after, before - Decimal("100.00"))
        self.assertEqual(self.gl_net(self.loan_gl), after)
        self.assertEqual(self.gl_net(expense), Decimal("100.00"))
        self.assert_all_posted_journals_balance()

    def test_loan_repayment_reversal_restores_schedule_and_posts_opposite_journal(self):
        from django.urls import reverse

        loan = self.create_active_loan("reversal")
        collected = self.collect_amount(loan, "E2E-REV-RCPT-001", Decimal("100.00"))
        self.assertEqual(collected.status_code, 201, collected.data)
        repayment = loan.repayments.get(receipt_no="E2E-REV-RCPT-001")
        before_reverse = sum(
            (row.principal_due - row.principal_paid for row in loan.installments.all()),
            Decimal("0.00"),
        )
        reviewer = self.create_finance_reviewer()
        client = APIClient()
        client.force_authenticate(user=reviewer)
        response = client.post(
            reverse("loan-account-reverse-repayment", kwargs={"pk": loan.pk}),
            {"repayment_id": repayment.pk, "reason": "E2E reversal verification"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        loan.refresh_from_db()
        self.assertEqual(loan.status, "active")
        after_reverse = sum(
            (row.principal_due - row.principal_paid for row in loan.installments.all()),
            Decimal("0.00"),
        )
        self.assertGreater(after_reverse, before_reverse)
        self.assertEqual(after_reverse, self.gl_net(self.loan_gl))
        self.assertTrue(JournalEntry.objects.filter(
            reversal_of_id=JournalEntry.objects.get(source_reference=f"loan_repayment:{repayment.pk}").pk,
            status="posted",
        ).exists())
        recon = client.get(reverse("subledger-reconciliation"))
        self.assertEqual(recon.status_code, 200, recon.data)
        branch_row = recon.data["branches"][0]
        self.assertEqual(branch_row["loan_principal"]["subledger_outstanding"], after_reverse)
        self.assertEqual(branch_row["loan_principal"]["gl_debit_balance"], after_reverse)
        self.assertEqual(branch_row["loan_principal"]["difference"], Decimal("0.00"))
        self.assert_all_posted_journals_balance()

    def test_savings_deposit_reversal_requires_independent_user_and_restores_balance(self):
        from django.urls import reverse

        account = self.create_savings_account("REVERSAL")
        deposited = self.savings_transaction(
            account, "E2E-SV-REV-DEP-001", "deposit", "250.00"
        )
        self.assertEqual(deposited.status_code, 201, deposited.data)
        original = account.transactions.get(transaction_no="E2E-SV-REV-DEP-001")
        reviewer = self.create_finance_reviewer()
        client = APIClient()
        client.force_authenticate(user=reviewer)
        response = client.post(
            reverse("savings-account-reverse-transaction", kwargs={"pk": account.pk}),
            {"transaction_id": original.pk, "reason": "E2E savings reversal verification"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        account.refresh_from_db()
        self.assertEqual(account.balance, Decimal("0.00"))
        self.assertTrue(hasattr(original, "transaction_reversal"))
        recon = client.get(reverse("subledger-reconciliation"))
        self.assertEqual(recon.status_code, 200, recon.data)
        branch_row = recon.data["branches"][0]
        self.assertEqual(branch_row["member_savings"]["subledger_liability"], Decimal("0.00"))
        self.assertEqual(branch_row["member_savings"]["gl_credit_balance"], Decimal("0.00"))
        self.assertEqual(branch_row["member_savings"]["difference"], Decimal("0.00"))
        self.assert_all_posted_journals_balance()
