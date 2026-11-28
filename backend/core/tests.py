from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.exceptions import ValidationError

from .accounting import post_operational_journal
from .models import AccountingSettings, Branch, ChartOfAccount, JournalEntry, Organization


class OperationalAccountingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='accounting-test')
        organization = Organization.objects.create(name='Test SBPS', short_name='TEST')
        self.branch = Branch.objects.create(organization=organization, name='Main', code='TST')
        self.cash = ChartOfAccount.objects.create(code='1000', name='Cash', account_type='asset')
        self.loan = ChartOfAccount.objects.create(code='1200', name='Loan receivable', account_type='asset')
        self.interest = ChartOfAccount.objects.create(code='4000', name='Loan interest income', account_type='income')
        self.savings = ChartOfAccount.objects.create(code='2100', name='Member savings', account_type='liability')
        self.bank = ChartOfAccount.objects.create(code='1010', name='Bank', account_type='asset')
        self.mobile = ChartOfAccount.objects.create(code='1020', name='Mobile money', account_type='asset')
        AccountingSettings.objects.create(
            cash_account=self.cash,
            bank_account=self.bank,
            mobile_money_account=self.mobile,
            other_receipts_account=self.mobile,
            loan_receivable_account=self.loan,
            loan_interest_income_account=self.interest,
            member_savings_liability_account=self.savings,
        )

    def test_creates_balanced_posted_journal_and_is_idempotent(self):
        kwargs = dict(
            source_reference='test:receipt:1',
            voucher_no='TEST-0001',
            entry_date=date(2026, 11, 28),
            narration='Test repayment',
            branch=self.branch,
            actor=self.user,
            debit_items=[('cash_account', Decimal('100.00'))],
            credit_items=[('loan_receivable_account', Decimal('80.00')), ('loan_interest_income_account', Decimal('20.00'))],
        )
        first = post_operational_journal(**kwargs)
        second = post_operational_journal(**kwargs)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(JournalEntry.objects.filter(source_reference='test:receipt:1').count(), 1)
        self.assertEqual(first.status, 'posted')
        self.assertEqual(sum(first.lines.values_list('debit', flat=True)), Decimal('100.00'))
        self.assertEqual(sum(first.lines.values_list('credit', flat=True)), Decimal('100.00'))

    def test_rejects_inactive_mapping_account(self):
        self.cash.is_active = False
        self.cash.save(update_fields=['is_active'])
        with self.assertRaises(ValidationError):
            post_operational_journal(
                source_reference='test:inactive:1',
                voucher_no='TEST-0002',
                entry_date=date(2026, 11, 28),
                narration='Test inactive mapping',
                branch=self.branch,
                actor=self.user,
                debit_items=[('cash_account', Decimal('10.00'))],
                credit_items=[('loan_receivable_account', Decimal('10.00'))],
            )
