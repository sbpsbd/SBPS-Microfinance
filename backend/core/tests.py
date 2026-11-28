from datetime import date, timedelta
from calendar import monthrange
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.db.models import Sum
from rest_framework.exceptions import ValidationError

from .accounting import post_operational_journal
from .models import AccountingSettings, Branch, ChartOfAccount, JournalEntry, Organization, Member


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


from rest_framework.test import APIRequestFactory, force_authenticate
from .models import StaffProfile, JournalLine, TellerClose
from .views import JournalEntryViewSet, TellerCloseViewSet


class Phase65ControlTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = get_user_model().objects.create_user(username='phase65-admin')
        StaffProfile.objects.create(user=self.user, role='admin', branch=None)
        organization = Organization.objects.create(name='Phase 6.5 Test', short_name='P65')
        self.branch = Branch.objects.create(organization=organization, name='Test Branch', code='P65')
        self.cash = ChartOfAccount.objects.create(code='P650', name='Cash', account_type='asset')
        self.loan = ChartOfAccount.objects.create(code='P651', name='Loan receivable', account_type='asset')
        self.income = ChartOfAccount.objects.create(code='P652', name='Interest income', account_type='income')
        self.liability = ChartOfAccount.objects.create(code='P653', name='Savings liability', account_type='liability')
        self.bank = ChartOfAccount.objects.create(code='P654', name='Bank', account_type='asset')
        self.mobile = ChartOfAccount.objects.create(code='P655', name='Mobile', account_type='asset')
        AccountingSettings.objects.create(
            cash_account=self.cash, bank_account=self.bank, mobile_money_account=self.mobile,
            other_receipts_account=self.mobile, loan_receivable_account=self.loan,
            loan_interest_income_account=self.income, member_savings_liability_account=self.liability,
        )

    def test_reversal_creates_opposite_posted_voucher_and_keeps_original(self):
        creator = get_user_model().objects.create_user(username='phase65-maker')
        poster = get_user_model().objects.create_user(username='phase65-checker')
        original = JournalEntry.objects.create(
            branch=self.branch, voucher_no='P65-ORIGINAL', entry_date=date(2026, 11, 27),
            narration='Original test voucher', status='posted', created_by=creator, posted_by=poster,
        )
        JournalLine.objects.create(entry=original, account=self.cash, debit=Decimal('75.00'), credit=Decimal('0.00'))
        JournalLine.objects.create(entry=original, account=self.loan, debit=Decimal('0.00'), credit=Decimal('75.00'))
        request = self.factory.post(f'/api/journal-entries/{original.pk}/reverse/', {}, format='json')
        force_authenticate(request, user=self.user)
        response = JournalEntryViewSet.as_view({'post': 'reverse'})(request, pk=original.pk)
        self.assertEqual(response.status_code, 201)
        original.refresh_from_db()
        reversal = JournalEntry.objects.get(reversal_of=original)
        self.assertEqual(original.status, 'posted')
        self.assertEqual(reversal.status, 'posted')
        self.assertEqual(reversal.lines.get(account=self.cash).credit, Decimal('75.00'))
        self.assertEqual(reversal.lines.get(account=self.loan).debit, Decimal('75.00'))

    def test_teller_close_calculates_expected_cash_and_variance(self):
        cashier = get_user_model().objects.create_user(username='phase65-cashier')
        StaffProfile.objects.create(user=cashier, role='cashier', branch=self.branch)
        entry = JournalEntry.objects.create(
            branch=self.branch, voucher_no='P65-CASH-MOVE', entry_date=date(2026, 11, 28),
            narration='Cash received', status='posted', created_by=self.user, posted_by=self.user,
        )
        JournalLine.objects.create(entry=entry, account=self.cash, debit=Decimal('200.00'), credit=Decimal('0.00'))
        JournalLine.objects.create(entry=entry, account=self.loan, debit=Decimal('0.00'), credit=Decimal('200.00'))
        payload = {
            'branch': self.branch.pk, 'business_date': '2026-11-28', 'cash_account': self.cash.pk,
            'opening_balance': '1000.00', 'counted_balance': '1150.00', 'notes': 'Test count',
        }
        request = self.factory.post('/api/teller-closes/', payload, format='json')
        force_authenticate(request, user=cashier)
        response = TellerCloseViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        close = TellerClose.objects.get(branch=self.branch, business_date=date(2026, 11, 28))
        self.assertEqual(close.expected_balance, Decimal('1200.00'))
        self.assertEqual(close.variance, Decimal('-50.00'))


from rest_framework.test import APIRequestFactory, force_authenticate
from django.utils import timezone
from .models import FieldCollectionSheet, StaffProfile, Samity, Member, SavingsProduct, SavingsAccount, SavingsTransaction
from .views import FieldCollectionSheetViewSet, ensure_collection_sheet_open


class FieldCollectionWorkflowTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        User = get_user_model()
        self.officer = User.objects.create_user(username='collection-officer')
        self.cashier = User.objects.create_user(username='collection-cashier')
        organization = Organization.objects.create(name='Collection Test Org', short_name='COL')
        self.branch = Branch.objects.create(organization=organization, name='Collection Branch', code='COL')
        StaffProfile.objects.create(user=self.officer, role='field_officer', branch=self.branch)
        StaffProfile.objects.create(user=self.cashier, role='cashier', branch=self.branch)
        self.samity = Samity.objects.create(branch=self.branch, code='COL-S1', name='Collection Samity')
        member = Member.objects.create(branch=self.branch, samity=self.samity, member_no='COL-M1', full_name='Test Member')
        product = SavingsProduct.objects.create(name='Collection Savings', code='COL-SAV')
        account = SavingsAccount.objects.create(member=member, product=product, account_no='COL-A1', opened_on=timezone.localdate())
        self.business_date = timezone.localdate()
        SavingsTransaction.objects.create(
            account=account, transaction_no='COL-TXN-1', transaction_type='deposit',
            amount=Decimal('100.00'), transaction_date=self.business_date, channel='cash', received_by=self.officer,
        )
        self.sheet = FieldCollectionSheet.objects.create(
            branch=self.branch, samity=self.samity, business_date=self.business_date, field_officer=self.officer,
        )

    def test_submit_totals_cash_savings_and_cashier_verifies_handover(self):
        request = self.factory.post('/api/field-collection-sheets/1/submit/', {'cash_handed_over': '110.00'}, format='json')
        force_authenticate(request, user=self.officer)
        response = FieldCollectionSheetViewSet.as_view({'post': 'submit'})(request, pk=self.sheet.pk)
        self.assertEqual(response.status_code, 200)
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.total_cash_collected, Decimal('100.00'))
        self.assertEqual(self.sheet.collection_variance, Decimal('10.00'))
        self.assertEqual(self.sheet.status, 'submitted')

        request = self.factory.post('/api/field-collection-sheets/1/verify/', {'cash_received': '105.00'}, format='json')
        force_authenticate(request, user=self.cashier)
        response = FieldCollectionSheetViewSet.as_view({'post': 'verify'})(request, pk=self.sheet.pk)
        self.assertEqual(response.status_code, 200)
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.handover_variance, Decimal('-5.00'))
        self.assertEqual(self.sheet.status, 'verified')

    def test_submitted_sheet_locks_later_cash_collection(self):
        self.sheet.status = 'submitted'
        self.sheet.save(update_fields=['status'])
        with self.assertRaises(ValidationError):
            ensure_collection_sheet_open(self.officer, self.samity, self.business_date)


from .models import Samity, Member
from .views import MRADataReportView


class MRAReportingAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = get_user_model().objects.create_user(username='mra-report-accountant')
        organization = Organization.objects.create(name='MRA Test SBPS', short_name='MRAT', registration_reference='TEST-REG')
        self.branch = Branch.objects.create(organization=organization, name='Test Branch', code='MRAT-01')
        self.other_branch = Branch.objects.create(organization=organization, name='Other Branch', code='MRAT-02')
        StaffProfile.objects.create(user=self.user, role='accountant', branch=self.branch)
        self.samity = Samity.objects.create(branch=self.branch, code='MRAT-S1', name='Test Samity')
        Member.objects.create(
            branch=self.branch, samity=self.samity, member_no='MRAT-M1',
            full_name='Test Member', gender='female', status='active',
            joined_on=date(2026, 1, 1),
        )
        Member.objects.create(
            branch=self.other_branch, member_no='MRAT-M2',
            full_name='Other Branch Member', gender='male', status='active',
        )

    def get_report(self, report_key, query_string=''):
        request = self.factory.get(f'/api/reports/mra/{report_key}/' + query_string)
        force_authenticate(request, user=self.user)
        return MRADataReportView.as_view()(request, report_key=report_key)

    def test_data_readiness_returns_gap_inventory_and_warning(self):
        response = self.get_report('data-readiness')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['report'], 'data-readiness')
        self.assertGreater(response.data['available_count'], 0)
        self.assertGreater(response.data['missing_count'], 0)
        self.assertIn('not_an_mra_compliance_certificate', response.data['regulatory_status'])
        self.assertTrue(response.data['warning'])

    def test_operational_summary_is_branch_scoped(self):
        response = self.get_report('operational-summary', '?date_from=2026-01-01&date_to=2026-11-28')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['organization_structure']['current_member_count'], 1)
        female = next(item for item in response.data['gender_summary'] if item['gender'] == 'female')
        self.assertEqual(female['current_member_count'], 1)
        self.assertEqual(response.data['branch_id'], self.branch.pk)

    def test_invalid_report_key_is_rejected(self):
        response = self.get_report('unknown-report')
        self.assertEqual(response.status_code, 400)


from .models import BankStatementLine
from .views import BankStatementLineViewSet, BankReconciliationReportView


class BankReconciliationTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.accountant = get_user_model().objects.create_user(username='bank-accountant')
        organization = Organization.objects.create(name='Bank Test Org', short_name='BANK')
        self.branch = Branch.objects.create(organization=organization, name='Bank Branch', code='BNK')
        StaffProfile.objects.create(user=self.accountant, role='accountant', branch=self.branch)
        self.bank = ChartOfAccount.objects.create(code='BNK100', name='Bank', account_type='asset')
        self.offset = ChartOfAccount.objects.create(code='BNK200', name='Loan Receivable', account_type='asset')
        entry = JournalEntry.objects.create(
            branch=self.branch, voucher_no='BNK-POSTED', entry_date=date(2026, 11, 28),
            narration='Bank deposit', status='posted', created_by=self.accountant, posted_by=self.accountant,
        )
        self.journal_line = JournalLine.objects.create(
            entry=entry, account=self.bank, debit=Decimal('500.00'), credit=Decimal('0.00'),
        )
        JournalLine.objects.create(
            entry=entry, account=self.offset, debit=Decimal('0.00'), credit=Decimal('500.00'),
        )
        self.statement = BankStatementLine.objects.create(
            branch=self.branch, bank_account=self.bank, transaction_date=date(2026, 11, 28),
            external_reference='BANK-REF-1', description='Deposit', amount=Decimal('500.00'),
            created_by=self.accountant,
        )

    def test_matches_exact_posted_bank_ledger_movement(self):
        request = self.factory.post('/api/bank-statement-lines/1/match/', {'journal_line_id': self.journal_line.pk}, format='json')
        force_authenticate(request, user=self.accountant)
        response = BankStatementLineViewSet.as_view({'post': 'match'})(request, pk=self.statement.pk)
        self.assertEqual(response.status_code, 200)
        self.statement.refresh_from_db()
        self.assertEqual(self.statement.matched_journal_line_id, self.journal_line.pk)
        self.assertEqual(self.statement.matched_by_id, self.accountant.pk)

    def test_reconciliation_summary_reports_unmatched_statement_and_gl(self):
        request = self.factory.get('/api/reports/bank-reconciliation/?date_from=2026-11-01&date_to=2026-11-30')
        force_authenticate(request, user=self.accountant)
        response = BankReconciliationReportView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        account = next(item for item in response.data['bank_accounts'] if item['bank_account_id'] == self.bank.pk)
        self.assertEqual(account['statement_line_count'], 1)
        self.assertEqual(account['matched_statement_line_count'], 0)
        self.assertEqual(account['unmatched_statement_line_count'], 1)
        self.assertEqual(account['unmatched_gl_line_count'], 1)
        self.assertEqual(account['unmatched_statement_net_amount'], Decimal('500.00'))
        self.assertEqual(account['unmatched_gl_net_amount'], Decimal('500.00'))

    def test_rejects_amount_mismatch(self):
        self.statement.amount = Decimal('499.00')
        self.statement.save(update_fields=['amount'])
        request = self.factory.post('/api/bank-statement-lines/1/match/', {'journal_line_id': self.journal_line.pk}, format='json')
        force_authenticate(request, user=self.accountant)
        response = BankStatementLineViewSet.as_view({'post': 'match'})(request, pk=self.statement.pk)
        self.assertEqual(response.status_code, 400)
        self.statement.refresh_from_db()
        self.assertIsNone(self.statement.matched_journal_line_id)


from .models import LoanProduct, Designation, LoanPurpose, Holiday, ProcessConfig, ApprovalCeiling, Investor, ProductMapping, AccountMapping, ApplicationSetting, FamilyGraceRule
from .serializers import HolidaySerializer, AccountMappingSerializer
from .views import DesignationViewSet, LoanPurposeViewSet, ProcessConfigViewSet


class SetupMasterAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin = get_user_model().objects.create_superuser(
            username='setup-admin', email='setup@example.test', password='test-password'
        )

    def test_designation_and_purpose_setup_endpoints_create_records(self):
        request = self.factory.post('/api/designations/', {'code': 'BM', 'name': 'Branch Manager'}, format='json')
        force_authenticate(request, user=self.admin)
        response = DesignationViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Designation.objects.filter(code='BM').exists())

        request = self.factory.post('/api/purposes/', {'code': 'AGRI', 'name': 'Agriculture'}, format='json')
        force_authenticate(request, user=self.admin)
        response = LoanPurposeViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(LoanPurpose.objects.filter(code='AGRI').exists())

    def test_time_setup_stores_json_configuration(self):
        request = self.factory.post('/api/time-setup/', {
            'key': 'weekly-meeting', 'name': 'Weekly Meeting',
            'value': {'weekday': 'sunday', 'start_time': '09:00'},
        }, format='json')
        force_authenticate(request, user=self.admin)
        response = ProcessConfigViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ProcessConfig.objects.get(key='weekly-meeting').value['weekday'], 'sunday')

    def test_holiday_requires_branch_for_branch_specific_type(self):
        serializer = HolidaySerializer(data={
            'name': 'Branch closure', 'holiday_date': '2026-12-01',
            'holiday_type': 'branch', 'branch': None,
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn('branch', serializer.errors)

    def test_account_mapping_requires_exactly_one_product_type(self):
        organization = Organization.objects.create(name='Setup Test', short_name='ST')
        branch = Branch.objects.create(organization=organization, name='Branch', code='SETUP')
        loan_product = LoanProduct.objects.create(
            name='Test Loan', code='SETUP-LN', annual_interest_rate=Decimal('12.0'),
            max_amount=Decimal('10000.00'),
        )
        savings_product = SavingsProduct.objects.create(name='Test Savings', code='SETUP-SV')
        debit = ChartOfAccount.objects.create(code='SETUP-DR', name='Debit', account_type='asset')
        credit = ChartOfAccount.objects.create(code='SETUP-CR', name='Credit', account_type='income')
        serializer = AccountMappingSerializer(data={
            'key': 'test-map', 'name': 'Test mapping', 'loan_product': loan_product.pk,
            'savings_product': savings_product.pk, 'debit_account': debit.pk,
            'credit_account': credit.pk,
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn('non_field_errors', serializer.errors)


from .models import WorkingAreaLog, StaffProfile, Samity
from .views import BranchViewSet, BranchSamityViewSet, EmployeeViewSet, WorkingAreaLogViewSet
from .serializers import WorkingAreaLogSerializer


class OfficeModuleAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.organization = Organization.objects.create(name='Office Test Org', short_name='OTO')
        self.branch = Branch.objects.create(organization=self.organization, name='Office A', code='OFF-A')
        self.admin = get_user_model().objects.create_superuser(username='office-admin', email='office-admin@example.test', password='test')
        self.officer = get_user_model().objects.create_user(username='field-officer')
        StaffProfile.objects.create(user=self.officer, branch=self.branch, role='field_officer', employee_id='EMP-001')
        self.samity = Samity.objects.create(branch=self.branch, code='SAM-001', name='Samity One')

    def test_branch_office_can_be_listed(self):
        request = self.factory.get('/api/branches/')
        force_authenticate(request, user=self.admin)
        response = BranchViewSet.as_view({'get': 'list'})(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_branch_samity_view_uses_same_samity_record(self):
        request = self.factory.get('/api/samities-branch/?branch=%s' % self.branch.pk)
        force_authenticate(request, user=self.admin)
        response = BranchSamityViewSet.as_view({'get': 'list'})(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['id'], self.samity.pk)
        self.assertEqual(Samity.objects.count(), 1)

    def test_employee_directory_lists_staff_profiles(self):
        request = self.factory.get('/api/employees/')
        force_authenticate(request, user=self.admin)
        response = EmployeeViewSet.as_view({'get': 'list'})(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['employee_id'], 'EMP-001')

    def test_field_officer_can_create_and_submit_own_working_log(self):
        request = self.factory.post('/api/working-area-logs/', {
            'branch': self.branch.pk, 'samity': self.samity.pk,
            'work_date': '2026-11-28', 'area_name': 'Newargachha',
            'activity': 'Member visit', 'start_time': '09:00',
            'end_time': '10:00', 'member_visits': 4,
        }, format='json')
        force_authenticate(request, user=self.officer)
        response = WorkingAreaLogViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        log = WorkingAreaLog.objects.get()
        self.assertEqual(log.employee_id, self.officer.pk)
        self.assertEqual(log.status, 'draft')

        request = self.factory.post('/api/working-area-logs/%s/submit/' % log.pk)
        force_authenticate(request, user=self.officer)
        response = WorkingAreaLogViewSet.as_view({'post': 'submit'})(request, pk=log.pk)
        self.assertEqual(response.status_code, 200)
        log.refresh_from_db()
        self.assertEqual(log.status, 'submitted')

    def test_working_log_rejects_samity_from_another_branch(self):
        other_branch = Branch.objects.create(organization=self.organization, name='Office B', code='OFF-B')
        other_samity = Samity.objects.create(branch=other_branch, code='SAM-002', name='Other Samity')
        serializer = WorkingAreaLogSerializer(data={
            'branch': self.branch.pk, 'samity': other_samity.pk,
            'work_date': '2026-11-28', 'area_name': 'Area',
            'activity': 'Visit',
        }, context={'request': type('Request', (), {'user': self.officer})()})
        self.assertFalse(serializer.is_valid())
        self.assertIn('samity', serializer.errors)


from rest_framework.test import APIRequestFactory, force_authenticate
from .models import Member, MemberGroup, MemberCategory, MemberPassbookStock, MemberPassbook, MemberDetail
from .serializers import MemberGroupSerializer, MemberDetailSerializer, MemberPassbookSerializer
from .views import MemberViewSet, MemberGroupViewSet, MemberCategoryViewSet, MemberDetailViewSet, MemberPassbookStockViewSet, MemberPassbookViewSet, OnlyMembersInfoViewSet


class MemberModuleAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.org = Organization.objects.create(name='Member Test Org', short_name='MTO')
        self.branch = Branch.objects.create(organization=self.org, name='Main Office', code='MEM-01')
        self.samity = Samity.objects.create(branch=self.branch, code='MEM-SAM-01', name='Test Samity')
        self.admin = get_user_model().objects.create_superuser(username='member-admin', email='member-admin@example.test', password='test')
        self.officer = get_user_model().objects.create_user(username='member-officer')
        StaffProfile.objects.create(user=self.officer, branch=self.branch, role='field_officer', employee_id='MEM-EMP-01')
        self.manager = get_user_model().objects.create_user(username='member-manager')
        StaffProfile.objects.create(user=self.manager, branch=self.branch, role='manager', employee_id='MEM-MGR-01')

    def test_member_registration_requires_separate_approval(self):
        request = self.factory.post('/api/members/', {
            'branch': self.branch.pk, 'samity': self.samity.pk,
            'member_no': 'MB-001', 'full_name': 'Test Member', 'gender': 'female',
        }, format='json')
        force_authenticate(request, user=self.officer)
        response = MemberViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        member = Member.objects.get(member_no='MB-001')
        self.assertEqual(member.approval_status, 'pending')
        self.assertEqual(member.created_by_id, self.officer.pk)
        request = self.factory.post('/api/members/%s/approve/' % member.pk)
        force_authenticate(request, user=self.manager)
        response = MemberViewSet.as_view({'post': 'approve'})(request, pk=member.pk)
        self.assertEqual(response.status_code, 200)
        member.refresh_from_db()
        self.assertEqual(member.approval_status, 'approved')
        self.assertEqual(member.approved_by_id, self.manager.pk)

    def test_member_group_must_belong_to_same_branch(self):
        other_branch = Branch.objects.create(organization=self.org, name='Other Office', code='MEM-02')
        other_samity = Samity.objects.create(branch=other_branch, code='MEM-SAM-02', name='Other Samity')
        serializer = MemberGroupSerializer(data={'branch': self.branch.pk, 'samity': other_samity.pk, 'code': 'GR-1', 'name': 'Group 1'}, context={'request': type('Request', (), {'user': self.officer})()})
        self.assertFalse(serializer.is_valid())
        self.assertIn('samity', serializer.errors)

    def test_passbook_stock_range_and_issue_are_controlled(self):
        member = Member.objects.create(branch=self.branch, samity=self.samity, member_no='MB-002', full_name='Approved Member', approval_status='approved')
        stock = MemberPassbookStock.objects.create(branch=self.branch, stock_reference='PB-2026-01', serial_start=100, serial_end=101, received_on=date(2026, 11, 28), received_quantity=2, created_by=self.admin)
        request = self.factory.post('/api/member-passbooks/', {'member': member.pk, 'stock': stock.pk, 'serial_no': 100, 'issued_on': '2026-11-28'}, format='json')
        force_authenticate(request, user=self.admin)
        response = MemberPassbookViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 201)
        stock.refresh_from_db()
        self.assertEqual(stock.available_quantity, 1)

    def test_member_details_and_only_members_info(self):
        member = Member.objects.create(branch=self.branch, member_no='MB-003', full_name='Detail Member')
        detail = MemberDetail.objects.create(member=member, village='Newargachha', upazila='Ullapara')
        request = self.factory.get('/api/only-members-info/')
        force_authenticate(request, user=self.admin)
        response = OnlyMembersInfoViewSet.as_view({'get': 'list'})(request)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(row['member_no'] == 'MB-003' for row in response.data))
        self.assertEqual(detail.member_id, member.pk)

    def test_member_details_and_passbook_cannot_cross_branch(self):
        other_branch = Branch.objects.create(organization=self.org, name='Restricted Office', code='MEM-03')
        other_member = Member.objects.create(branch=other_branch, member_no='MB-004', full_name='Other Branch Member', approval_status='approved')
        detail_serializer = MemberDetailSerializer(data={'member': other_member.pk, 'village': 'Other Village'}, context={'request': type('Request', (), {'user': self.officer})()})
        self.assertFalse(detail_serializer.is_valid())
        self.assertIn('member', detail_serializer.errors)
        stock = MemberPassbookStock.objects.create(branch=other_branch, stock_reference='PB-OTHER', serial_start=1, serial_end=1, received_on=date(2026, 11, 28), received_quantity=1, created_by=self.admin)
        passbook_serializer = MemberPassbookSerializer(data={'member': other_member.pk, 'stock': stock.pk, 'serial_no': 1, 'issued_on': '2026-11-28'}, context={'request': type('Request', (), {'user': self.officer})()})
        self.assertFalse(passbook_serializer.is_valid())
        self.assertIn('member', passbook_serializer.errors)


from .models import OpeningBalanceBatch
from .views import OpeningBalanceBatchViewSet

class OpeningBalanceBatchAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.org = Organization.objects.create(name='Opening Balance Org', short_name='OBO')
        self.branch = Branch.objects.create(organization=self.org, name='Opening Branch', code='OBR')
        self.maker = get_user_model().objects.create_user(username='opening-maker')
        StaffProfile.objects.create(user=self.maker, role='accountant', branch=self.branch)
        self.checker = get_user_model().objects.create_user(username='opening-checker')
        StaffProfile.objects.create(user=self.checker, role='accountant', branch=self.branch)
        self.cash = ChartOfAccount.objects.create(code='OB-CASH', name='Opening cash', account_type='asset')
        self.capital = ChartOfAccount.objects.create(code='OB-CAP', name='Opening capital', account_type='equity')

    def create_batch(self, debit='1000.00', credit='1000.00'):
        request = self.factory.post('/api/opening-balance-batches/', {
            'branch': self.branch.pk, 'as_of_date': '2026-06-30', 'reference': 'FY26-OPEN',
            'narration': 'Opening trial balance', 'lines': [
                {'account': self.cash.pk, 'debit': debit, 'credit': '0.00', 'description': 'Cash brought forward'},
                {'account': self.capital.pk, 'debit': '0.00', 'credit': credit, 'description': 'Opening capital'},
            ]
        }, format='json')
        force_authenticate(request, user=self.maker)
        return OpeningBalanceBatchViewSet.as_view({'post': 'create'})(request)

    def test_balanced_batch_requires_separate_poster_and_creates_posted_journal(self):
        response = self.create_batch()
        self.assertEqual(response.status_code, 201, response.data)
        batch_id = response.data['id']
        request = self.factory.post(f'/api/opening-balance-batches/{batch_id}/submit/')
        force_authenticate(request, user=self.maker)
        response = OpeningBalanceBatchViewSet.as_view({'post': 'submit'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 200, response.data)
        request = self.factory.post(f'/api/opening-balance-batches/{batch_id}/post/')
        force_authenticate(request, user=self.maker)
        response = OpeningBalanceBatchViewSet.as_view({'post': 'post'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 400)
        request = self.factory.post(f'/api/opening-balance-batches/{batch_id}/post/')
        force_authenticate(request, user=self.checker)
        response = OpeningBalanceBatchViewSet.as_view({'post': 'post'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 200, response.data)
        batch = OpeningBalanceBatch.objects.get(pk=batch_id)
        self.assertEqual(batch.status, 'posted')
        self.assertEqual(batch.journal_entry.status, 'posted')
        self.assertEqual(batch.journal_entry.lines.count(), 2)
        self.assertEqual(batch.journal_entry.source_reference, f'opening_balance_batch:{batch.pk}')

    def test_unbalanced_batch_cannot_be_submitted(self):
        response = self.create_batch(debit='1000.00', credit='900.00')
        self.assertEqual(response.status_code, 201, response.data)
        batch_id = response.data['id']
        request = self.factory.post(f'/api/opening-balance-batches/{batch_id}/submit/')
        force_authenticate(request, user=self.maker)
        response = OpeningBalanceBatchViewSet.as_view({'post': 'submit'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(OpeningBalanceBatch.objects.get(pk=batch_id).status, 'draft')

    def test_branch_date_batch_is_unique(self):
        response = self.create_batch()
        self.assertEqual(response.status_code, 201, response.data)
        duplicate = self.create_batch()
        self.assertEqual(duplicate.status_code, 400)


from django.utils import timezone
from .models import Member, LoanProduct, SavingsProduct, LoanAccount, SavingsAccount, Installment, SavingsTransaction, MemberOpeningBalanceBatch, JournalEntry
from .views import MemberOpeningBalanceBatchViewSet

class MemberOpeningBalanceAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.organization = Organization.objects.create(name='Member Opening Test', short_name='MOBT')
        self.branch = Branch.objects.create(organization=self.organization, name='Opening Branch', code='MOBT')
        self.maker = get_user_model().objects.create_user(username='member-opening-maker')
        StaffProfile.objects.create(user=self.maker, role='accountant', branch=self.branch)
        self.checker = get_user_model().objects.create_user(username='member-opening-checker')
        StaffProfile.objects.create(user=self.checker, role='accountant', branch=self.branch)
        self.member = Member.objects.create(branch=self.branch, member_no='MOB-001', full_name='Approved Member', status='active', approval_status='approved')
        self.loan_product = LoanProduct.objects.create(name='Opening Loan', code='MOB-LN', annual_interest_rate=12, max_amount=100000, min_periods=1, max_periods=100)
        self.savings_product = SavingsProduct.objects.create(name='Opening Savings', code='MOB-SV')
        self.loan_gl = ChartOfAccount.objects.create(code='MOB-1200', name='Loan receivable', account_type='asset')
        self.savings_gl = ChartOfAccount.objects.create(code='MOB-2100', name='Member savings liability', account_type='liability')
        self.cash = ChartOfAccount.objects.create(code='MOB-1000', name='Cash', account_type='asset')
        self.mobile = ChartOfAccount.objects.create(code='MOB-1010', name='Mobile', account_type='asset')
        self.income = ChartOfAccount.objects.create(code='MOB-4000', name='Interest income', account_type='income')
        self.equity = ChartOfAccount.objects.create(code='MOB-3000', name='Opening equity', account_type='equity')
        AccountingSettings.objects.create(cash_account=self.cash, bank_account=self.cash, mobile_money_account=self.mobile, other_receipts_account=self.mobile, loan_receivable_account=self.loan_gl, loan_interest_income_account=self.income, member_savings_liability_account=self.savings_gl)

    def create_batch(self):
        payload = {
            'branch': self.branch.pk, 'as_of_date': '2026-06-30', 'reference': 'MOB-OPEN-2026',
            'narration': 'Member opening balances', 'lines': [
                {'account_type': 'loan', 'member': self.member.pk, 'account_no': 'LEGACY-LN-001', 'loan_product': self.loan_product.pk, 'disbursed_on': '2026-01-01', 'principal_outstanding': '1000.00', 'interest_outstanding': '50.00', 'schedule': [
                    {'due_date': '2026-07-07', 'principal_due': '500.00', 'interest_due': '25.00'},
                    {'due_date': '2026-07-14', 'principal_due': '500.00', 'interest_due': '25.00'},
                ]},
                {'account_type': 'savings', 'member': self.member.pk, 'account_no': 'LEGACY-SV-001', 'savings_product': self.savings_product.pk, 'opened_on': '2025-01-01', 'savings_balance': '500.00'},
            ]
        }
        request = self.factory.post('/api/member-opening-balance-batches/', payload, format='json')
        force_authenticate(request, user=self.maker)
        return MemberOpeningBalanceBatchViewSet.as_view({'post': 'create'})(request)

    def test_import_creates_real_subledger_accounts_and_reconciles_to_gl(self):
        response = self.create_batch()
        self.assertEqual(response.status_code, 201, response.data)
        batch_id = response.data['id']
        request = self.factory.post(f'/api/member-opening-balance-batches/{batch_id}/submit/')
        force_authenticate(request, user=self.maker)
        response = MemberOpeningBalanceBatchViewSet.as_view({'post': 'submit'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 200, response.data)
        request = self.factory.post(f'/api/member-opening-balance-batches/{batch_id}/post/')
        force_authenticate(request, user=self.checker)
        response = MemberOpeningBalanceBatchViewSet.as_view({'post': 'post'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 200, response.data)
        loan = LoanAccount.objects.get(account_no='LEGACY-LN-001')
        self.assertEqual(loan.installments.count(), 2)
        self.assertEqual(loan.principal_amount, Decimal('1000.00'))
        savings = SavingsAccount.objects.get(account_no='LEGACY-SV-001')
        self.assertEqual(savings.balance, Decimal('500.00'))
        self.assertEqual(SavingsTransaction.objects.filter(account=savings, transaction_type='deposit').count(), 1)
        for voucher, debit_account, credit_account, amount in [
            ('MOB-GL-LN', self.loan_gl, self.equity, Decimal('1000.00')),
            ('MOB-GL-SV', self.equity, self.savings_gl, Decimal('500.00')),
        ]:
            entry = JournalEntry.objects.create(branch=self.branch, voucher_no=voucher, entry_date=date(2026, 6, 30), narration='GL opening control', status='posted', created_by=self.checker, posted_by=self.checker, posted_at=timezone.now())
            JournalLine.objects.create(entry=entry, account=debit_account, debit=amount, credit=0)
            JournalLine.objects.create(entry=entry, account=credit_account, debit=0, credit=amount)
        request = self.factory.post(f'/api/member-opening-balance-batches/{batch_id}/reconcile/')
        force_authenticate(request, user=self.checker)
        response = MemberOpeningBalanceBatchViewSet.as_view({'post': 'reconcile'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(MemberOpeningBalanceBatch.objects.get(pk=batch_id).status, 'reconciled')
        self.assertEqual(response.data['reconciliation']['loan_difference'], '0.00')
        self.assertEqual(response.data['reconciliation']['savings_difference'], '0.00')

    def test_creator_cannot_post_own_member_opening_batch(self):
        response = self.create_batch()
        self.assertEqual(response.status_code, 201, response.data)
        batch_id = response.data['id']
        request = self.factory.post(f'/api/member-opening-balance-batches/{batch_id}/submit/')
        force_authenticate(request, user=self.maker)
        response = MemberOpeningBalanceBatchViewSet.as_view({'post': 'submit'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 200, response.data)
        request = self.factory.post(f'/api/member-opening-balance-batches/{batch_id}/post/')
        force_authenticate(request, user=self.maker)
        response = MemberOpeningBalanceBatchViewSet.as_view({'post': 'post'})(request, pk=batch_id)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(LoanAccount.objects.filter(account_no='LEGACY-LN-001').exists())

    def test_loan_schedule_totals_must_match_opening_outstanding(self):
        payload = {
            'branch': self.branch.pk, 'as_of_date': '2026-06-30', 'reference': 'MOB-BAD-2026',
            'lines': [{'account_type': 'loan', 'member': self.member.pk, 'account_no': 'LEGACY-LN-BAD', 'loan_product': self.loan_product.pk, 'disbursed_on': '2026-01-01', 'principal_outstanding': '1000.00', 'interest_outstanding': '50.00', 'schedule': [{'due_date': '2026-07-07', 'principal_due': '900.00', 'interest_due': '50.00'}]}]
        }
        request = self.factory.post('/api/member-opening-balance-batches/', payload, format='json')
        force_authenticate(request, user=self.maker)
        response = MemberOpeningBalanceBatchViewSet.as_view({'post': 'create'})(request)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(MemberOpeningBalanceBatch.objects.filter(reference='MOB-BAD-2026').exists())



from .models import ApprovalCeiling, LoanPurpose, ProductMapping, LoanApplication, LoanProduct
from .views import LoanApplicationViewSet


class LoanApprovalCeilingWorkflowTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        User = get_user_model()
        self.maker = User.objects.create_user(username='loan-maker')
        self.first = User.objects.create_user(username='loan-first-approver')
        self.second = User.objects.create_user(username='loan-second-approver')
        self.over_limit = User.objects.create_user(username='loan-limited-approver')
        organization = Organization.objects.create(name='Loan Approval Test', short_name='LAT')
        self.branch = Branch.objects.create(organization=organization, name='Loan Branch', code='LAT')
        StaffProfile.objects.create(user=self.maker, role='field_officer', branch=self.branch)
        StaffProfile.objects.create(user=self.first, role='manager', branch=self.branch)
        StaffProfile.objects.create(user=self.second, role='admin', branch=self.branch)
        StaffProfile.objects.create(user=self.over_limit, role='manager', branch=self.branch)
        self.member = Member.objects.create(
            branch=self.branch, member_no='LAT-M1', full_name='Approved borrower',
            status='active', approval_status='approved',
        )
        self.product = LoanProduct.objects.create(
            name='Approval Test Loan', code='LAT-LN', annual_interest_rate=10,
            min_amount=100, max_amount=50000, min_periods=1, max_periods=52,
        )
        self.application = LoanApplication.objects.create(
            member=self.member, product=self.product, requested_amount=Decimal('20000.00'),
            requested_periods=10, purpose='Business', applied_by=self.maker,
        )

    def approve_as(self, user, application=None):
        application = application or self.application
        request = self.factory.post(f'/api/loan-applications/{application.pk}/approve/', {'note': 'Reviewed'}, format='json')
        force_authenticate(request, user=user)
        return LoanApplicationViewSet.as_view({'post': 'approve'})(request, pk=application.pk)

    def test_ceiling_enforces_amount_and_requires_two_distinct_approvers(self):
        ApprovalCeiling.objects.create(
            role='manager', loan_product=self.product, maximum_amount=Decimal('25000.00'),
            requires_second_approval=True,
        )
        first_response = self.approve_as(self.first)
        self.assertEqual(first_response.status_code, 200, first_response.data)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'pending_second_approval')
        self.assertEqual(self.application.first_approved_by_id, self.first.pk)

        same_approver = self.approve_as(self.first)
        self.assertEqual(same_approver.status_code, 400)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'pending_second_approval')

        second_response = self.approve_as(self.second)
        self.assertEqual(second_response.status_code, 200, second_response.data)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'approved')
        self.assertEqual(self.application.second_approved_by_id, self.second.pk)

    def test_approver_cannot_exceed_configured_ceiling(self):
        ApprovalCeiling.objects.create(
            role='manager', loan_product=self.product, maximum_amount=Decimal('10000.00'),
            requires_second_approval=False,
        )
        response = self.approve_as(self.first)
        self.assertEqual(response.status_code, 400)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'submitted')

    def test_more_specific_product_ceiling_overrides_general_ceiling(self):
        ApprovalCeiling.objects.create(
            role='manager', maximum_amount=Decimal('10000.00'), requires_second_approval=False,
        )
        ApprovalCeiling.objects.create(
            role='manager', loan_product=self.product, maximum_amount=Decimal('25000.00'),
            requires_second_approval=False,
        )
        response = self.approve_as(self.first)
        self.assertEqual(response.status_code, 200, response.data)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'approved')


from .models import LoanAccount, Installment, Repayment, SavingsAccount, SavingsTransaction, LoanProduct, SavingsProduct
from .views import LoanAccountViewSet, SavingsAccountViewSet, RecoveryFollowUpViewSet, LoanRescheduleRequestViewSet, CollectionTargetViewSet, RecoveryPerformanceReportView, PortfolioRiskReportView


class CollectionValidationTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        User = get_user_model()
        self.user = User.objects.create_user(username='collection-test-user')
        StaffProfile.objects.create(user=self.user, role='admin', branch=None)
        organization = Organization.objects.create(name='Collection Test', short_name='CT')
        self.branch = Branch.objects.create(organization=organization, name='Collection Branch', code='CT')
        self.member = Member.objects.create(
            branch=self.branch, member_no='CT-M1', full_name='Collection Member',
            status='active', approval_status='approved',
        )
        self.loan_product = LoanProduct.objects.create(
            name='Collection Loan', code='CT-LN', annual_interest_rate=0,
            min_amount=100, max_amount=50000, min_periods=1, max_periods=52,
        )
        self.application = LoanApplication.objects.create(
            member=self.member, product=self.loan_product, requested_amount=Decimal('1000.00'),
            requested_periods=1, purpose='Test', applied_by=self.user, status='disbursed',
        )
        self.loan = LoanAccount.objects.create(
            application=self.application, account_no='CT-LN-0001', principal_amount=Decimal('1000.00'),
            total_interest=Decimal('0.00'), disbursed_on=date(2026, 11, 1),
        )
        self.installment = Installment.objects.create(
            loan=self.loan, number=1, due_date=date(2026, 11, 8),
            principal_due=Decimal('1000.00'), interest_due=Decimal('0.00'),
        )
        self.savings_product = SavingsProduct.objects.create(
            name='Collection Savings', code='CT-SV', annual_interest_rate=0,
            minimum_balance=0, is_withdrawable=True,
        )
        self.savings = SavingsAccount.objects.create(
            member=self.member, product=self.savings_product, account_no='CT-SV-0001',
            opened_on=date(2026, 11, 1),
        )

    def test_duplicate_loan_receipt_is_rejected_before_second_posting(self):
        Repayment.objects.create(
            loan=self.loan, receipt_no='CT-R-001', amount=Decimal('10.00'),
            received_on=date(2026, 11, 20), payment_channel='cash', received_by=self.user,
        )
        request = self.factory.post('/api/loan-accounts/1/collect/', {
            'receipt_no':'CT-R-001','amount':'10.00','received_on':'2026-11-20','payment_channel':'cash'
        }, format='json')
        force_authenticate(request, user=self.user)
        response = LoanAccountViewSet.as_view({'post':'collect'})(request, pk=self.loan.pk)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Repayment.objects.filter(receipt_no='CT-R-001').count(), 1)

    def test_duplicate_savings_transaction_is_rejected(self):
        SavingsTransaction.objects.create(
            account=self.savings, transaction_no='CT-S-001', transaction_type='deposit',
            amount=Decimal('10.00'), transaction_date=date(2026, 11, 20),
            channel='cash', received_by=self.user,
        )
        request = self.factory.post('/api/savings-accounts/1/transact/', {
            'transaction_no':'CT-S-001','transaction_type':'deposit','amount':'10.00',
            'transaction_date':'2026-11-20','channel':'cash'
        }, format='json')
        force_authenticate(request, user=self.user)
        response = SavingsAccountViewSet.as_view({'post':'transact'})(request, pk=self.savings.pk)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(SavingsTransaction.objects.filter(transaction_no='CT-S-001').count(), 1)

    def test_future_collection_date_is_rejected(self):
        future = date(2099, 1, 1)
        request = self.factory.post('/api/loan-accounts/1/collect/', {
            'receipt_no':'CT-R-FUTURE','amount':'10.00','received_on':future.isoformat(),'payment_channel':'bank'
        }, format='json')
        force_authenticate(request, user=self.user)
        response = LoanAccountViewSet.as_view({'post':'collect'})(request, pk=self.loan.pk)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Repayment.objects.filter(receipt_no='CT-R-FUTURE').exists())


from django.utils import timezone
from .models import LoanProduct, LoanApplication, LoanAccount, Installment, LoanAdvanceReceipt
from .views import LoanAdvanceReceiptViewSet, LoanRebateViewSet, LoanWriteOffViewSet
from .models import LoanRebate, LoanWriteOff


class LoanAdvanceWorkflowTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        User = get_user_model()
        self.user = User.objects.create_user(username='loan-advance-admin')
        organization = Organization.objects.create(name='Advance Test', short_name='ADV')
        self.branch = Branch.objects.create(organization=organization, name='Advance Branch', code='ADV')
        StaffProfile.objects.create(user=self.user, role='admin', branch=None)
        self.member = Member.objects.create(
            branch=self.branch, member_no='ADV-M1', full_name='Advance Member',
            status='active', approval_status='approved',
        )
        product = LoanProduct.objects.create(
            name='Advance Loan', code='ADV-LN', annual_interest_rate=0,
            min_amount=100, max_amount=50000, min_periods=1, max_periods=52,
        )
        application = LoanApplication.objects.create(
            member=self.member, product=product, requested_amount=Decimal('1000.00'),
            requested_periods=2, purpose='Test advance', applied_by=self.user, status='disbursed',
        )
        self.loan_account = LoanAccount.objects.create(
            application=application, account_no='ADV-LA-001',
            principal_amount=Decimal('1000.00'), total_interest=Decimal('100.00'),
            disbursed_on=timezone.localdate() - timedelta(days=7),
        )
        Installment.objects.create(
            loan=self.loan_account, number=1, due_date=timezone.localdate() + timezone.timedelta(days=7),
            principal_due=Decimal('500.00'), interest_due=Decimal('50.00'),
        )
        Installment.objects.create(
            loan=self.loan_account, number=2, due_date=timezone.localdate() + timedelta(days=14),
            principal_due=Decimal('500.00'), interest_due=Decimal('50.00'),
        )
        cash = ChartOfAccount.objects.create(code='ADV-CASH', name='Advance Cash', account_type='asset')
        bank = ChartOfAccount.objects.create(code='ADV-BANK', name='Advance Bank', account_type='asset')
        mobile = ChartOfAccount.objects.create(code='ADV-MOB', name='Advance Mobile', account_type='asset')
        loan = ChartOfAccount.objects.create(code='ADV-REC', name='Advance Loan Receivable', account_type='asset')
        interest = ChartOfAccount.objects.create(code='ADV-INT', name='Advance Interest Income', account_type='income')
        savings = ChartOfAccount.objects.create(code='ADV-SAV', name='Advance Savings Liability', account_type='liability')
        advance_liability = ChartOfAccount.objects.create(code='ADV-LIAB', name='Loan Advance Liability', account_type='liability')
        AccountingSettings.objects.create(
            cash_account=cash, bank_account=bank, mobile_money_account=mobile,
            other_receipts_account=mobile, loan_receivable_account=loan,
            loan_interest_income_account=interest, member_savings_liability_account=savings,
            loan_advance_liability_account=advance_liability,
        )

    def test_advance_receipt_is_liability_then_applies_to_future_installments(self):
        today = timezone.localdate()
        request = self.factory.post('/api/loan-advance-receipts/', {
            'loan': self.loan_account.pk, 'receipt_no':'ADV-R-001',
            'amount':'100.00', 'received_on':today.isoformat(), 'payment_channel':'bank',
        }, format='json')
        force_authenticate(request, user=self.user)
        response = LoanAdvanceReceiptViewSet.as_view({'post':'create'})(request)
        self.assertEqual(response.status_code, 201, response.data)
        receipt = LoanAdvanceReceipt.objects.get(receipt_no='ADV-R-001')
        self.assertEqual(receipt.available_balance, Decimal('100.00'))
        self.assertEqual(JournalEntry.objects.filter(source_reference=f'loan_advance_receipt:{receipt.pk}').count(), 1)

        apply_request = self.factory.post(f'/api/loan-advance-receipts/{receipt.pk}/apply/', {
            'amount':'60.00', 'adjusted_on':today.isoformat(),
        }, format='json')
        force_authenticate(apply_request, user=self.user)
        apply_response = LoanAdvanceReceiptViewSet.as_view({'post':'apply'})(apply_request, pk=receipt.pk)
        self.assertEqual(apply_response.status_code, 200, apply_response.data)
        receipt.refresh_from_db()
        first = self.loan_account.installments.get(number=1)
        self.assertEqual(receipt.available_balance, Decimal('40.00'))
        self.assertEqual(first.interest_paid, Decimal('50.00'))
        self.assertEqual(first.principal_paid, Decimal('10.00'))
        self.assertEqual(receipt.adjustments.count(), 1)
        self.assertEqual(JournalEntry.objects.filter(source_reference__startswith=f'loan_advance_apply:{receipt.pk}:').count(), 1)

    def test_advance_cannot_be_applied_above_unapplied_balance(self):
        today = timezone.localdate()
        receipt = LoanAdvanceReceipt.objects.create(
            loan=self.loan_account, receipt_no='ADV-R-002', amount=Decimal('40.00'),
            received_on=today, payment_channel='bank', received_by=self.user,
        )
        # The liability receipt must be journaled before it can be applied.
        from .accounting import post_operational_journal
        post_operational_journal(
            source_reference=f'loan_advance_receipt:{receipt.pk}', voucher_no=f'ADV-LA-{receipt.pk}',
            entry_date=today, narration='Test advance receipt', branch=self.branch, actor=self.user,
            debit_items=[('bank_account', receipt.amount)],
            credit_items=[('loan_advance_liability_account', receipt.amount)],
        )
        request = self.factory.post(f'/api/loan-advance-receipts/{receipt.pk}/apply/', {
            'amount':'50.00', 'adjusted_on':today.isoformat(),
        }, format='json')
        force_authenticate(request, user=self.user)
        response = LoanAdvanceReceiptViewSet.as_view({'post':'apply'})(request, pk=receipt.pk)
        self.assertEqual(response.status_code, 400)
        receipt.refresh_from_db()
        self.assertEqual(receipt.available_balance, Decimal('40.00'))
        self.assertEqual(receipt.adjustments.count(), 0)


class LoanRebateWriteOffTests(LoanAdvanceWorkflowTests):
    def setUp(self):
        super().setUp()
        User = get_user_model()
        self.reviewer = User.objects.create_user(username='loan-adjustment-reviewer')
        StaffProfile.objects.create(user=self.reviewer, role='admin', branch=None)

    def test_rebate_requires_independent_approval_and_waives_only_unpaid_interest(self):
        today = timezone.localdate()
        create_request = self.factory.post('/api/loan-rebates/', {
            'loan': self.loan_account.pk, 'reference':'ADV-REB-001',
            'amount':'30.00', 'reason':'Approved hardship relief',
            'effective_on':today.isoformat(),
        }, format='json')
        force_authenticate(create_request, user=self.user)
        created = LoanRebateViewSet.as_view({'post':'create'})(create_request)
        self.assertEqual(created.status_code, 201, created.data)
        rebate_id = created.data['id']

        self_approval = self.factory.post(f'/api/loan-rebates/{rebate_id}/approve/', {}, format='json')
        force_authenticate(self_approval, user=self.user)
        denied = LoanRebateViewSet.as_view({'post':'approve'})(self_approval, pk=rebate_id)
        self.assertEqual(denied.status_code, 400)

        approval = self.factory.post(f'/api/loan-rebates/{rebate_id}/approve/', {}, format='json')
        force_authenticate(approval, user=self.reviewer)
        approved = LoanRebateViewSet.as_view({'post':'approve'})(approval, pk=rebate_id)
        self.assertEqual(approved.status_code, 200, approved.data)
        rebate = LoanRebate.objects.get(pk=rebate_id)
        first = self.loan_account.installments.get(number=1)
        self.assertEqual(rebate.status, 'approved')
        self.assertEqual(first.interest_due, Decimal('20.00'))
        self.assertEqual(rebate.allocations.aggregate(total=Sum('amount'))['total'], Decimal('30.00'))
        self.assertFalse(JournalEntry.objects.filter(source_reference=f'loan_rebate:{rebate_id}').exists())

    def test_writeoff_requires_independent_approval_and_posts_expense_journal(self):
        expense = ChartOfAccount.objects.create(
            code='ADV-WOFF-EXP', name='Loan Write-off Expense', account_type='expense',
        )
        settings_row = AccountingSettings.objects.get(pk=1)
        settings_row.loan_writeoff_expense_account = expense
        settings_row.save(update_fields=['loan_writeoff_expense_account','updated_at'])
        today = timezone.localdate()
        create_request = self.factory.post('/api/loan-writeoffs/', {
            'loan': self.loan_account.pk, 'reference':'ADV-WO-001',
            'principal_amount':'100.00', 'reason':'Documented unrecoverable principal',
            'effective_on':today.isoformat(),
        }, format='json')
        force_authenticate(create_request, user=self.user)
        created = LoanWriteOffViewSet.as_view({'post':'create'})(create_request)
        self.assertEqual(created.status_code, 201, created.data)
        writeoff_id = created.data['id']

        approval = self.factory.post(f'/api/loan-writeoffs/{writeoff_id}/approve/', {}, format='json')
        force_authenticate(approval, user=self.reviewer)
        approved = LoanWriteOffViewSet.as_view({'post':'approve'})(approval, pk=writeoff_id)
        self.assertEqual(approved.status_code, 200, approved.data)
        writeoff = LoanWriteOff.objects.get(pk=writeoff_id)
        self.assertEqual(writeoff.status, 'approved')
        self.assertIsNotNone(writeoff.journal_entry_id)
        first = self.loan_account.installments.get(number=1)
        self.assertEqual(first.principal_due, Decimal('400.00'))
        lines = list(writeoff.journal_entry.lines.select_related('account').order_by('id'))
        self.assertEqual(sum((line.debit for line in lines), Decimal('0.00')), Decimal('100.00'))
        self.assertEqual(sum((line.credit for line in lines), Decimal('0.00')), Decimal('100.00'))
        self.assertEqual(lines[0].account_id, expense.pk)


from .models import Repayment, RepaymentAllocation, SavingsProduct, SavingsAccount, SavingsTransaction, TransactionReversal, Installment, RecoveryFollowUp, LoanRescheduleRequest, CollectionTarget
from .views import LoanAccountViewSet, SavingsAccountViewSet


class SourceTransactionReversalTests(LoanAdvanceWorkflowTests):
    def setUp(self):
        super().setUp()
        self.reviewer = get_user_model().objects.create_user(username='transaction-reversal-reviewer')
        StaffProfile.objects.create(user=self.reviewer, role='accountant', branch=self.branch)

    def test_repayment_reversal_restores_installment_and_reverses_gl(self):
        today = timezone.localdate()
        installment = self.loan_account.installments.get(number=1)
        installment.principal_paid = Decimal('80.00')
        installment.interest_paid = Decimal('20.00')
        installment.status = 'partial'
        installment.save()
        repayment = Repayment.objects.create(
            loan=self.loan_account, receipt_no='REV-LOAN-001', amount=Decimal('100.00'),
            received_on=today, payment_channel='bank', received_by=self.user,
        )
        RepaymentAllocation.objects.create(
            repayment=repayment, installment=installment,
            principal_amount=Decimal('80.00'), interest_amount=Decimal('20.00'),
        )
        post_operational_journal(
            source_reference=f'loan_repayment:{repayment.pk}', voucher_no=f'REV-ORIG-{repayment.pk}',
            entry_date=today, narration='Original repayment', branch=self.branch, actor=self.user,
            debit_items=[('bank_account', Decimal('100.00'))],
            credit_items=[('loan_receivable_account', Decimal('80.00')), ('loan_interest_income_account', Decimal('20.00'))],
        )
        request = self.factory.post(f'/api/loan-accounts/{self.loan_account.pk}/reverse_repayment/', {
            'repayment_id': repayment.pk, 'reason':'Duplicate receipt correction',
        }, format='json')
        force_authenticate(request, user=self.reviewer)
        response = LoanAccountViewSet.as_view({'post':'reverse_repayment'})(request, pk=self.loan_account.pk)
        self.assertEqual(response.status_code, 201, response.data)
        installment.refresh_from_db()
        self.assertEqual(installment.principal_paid, Decimal('0.00'))
        self.assertEqual(installment.interest_paid, Decimal('0.00'))
        self.assertEqual(installment.status, 'pending')
        reversal = TransactionReversal.objects.get(repayment=repayment)
        self.assertEqual(reversal.reversal_journal.reversal_of.source_reference, f'loan_repayment:{repayment.pk}')
        self.assertEqual(reversal.reversal_journal.lines.aggregate(total=Sum('debit'))['total'], Decimal('100.00'))

    def test_savings_deposit_reversal_creates_compensating_transaction_and_gl(self):
        product = SavingsProduct.objects.create(name='Reversal Savings', code='REV-SAV', minimum_balance=Decimal('0.00'))
        account = SavingsAccount.objects.create(
            member=self.member, product=product, account_no='REV-SAV-001', opened_on=timezone.localdate(),
        )
        original = SavingsTransaction.objects.create(
            account=account, transaction_no='REV-SAV-TX-001', transaction_type='deposit',
            amount=Decimal('100.00'), transaction_date=timezone.localdate(),
            channel='bank', received_by=self.user,
        )
        post_operational_journal(
            source_reference=f'savings_transaction:{original.pk}', voucher_no=f'REV-SV-ORIG-{original.pk}',
            entry_date=timezone.localdate(), narration='Original savings deposit',
            branch=self.branch, actor=self.user,
            debit_items=[('bank_account', Decimal('100.00'))],
            credit_items=[('member_savings_liability_account', Decimal('100.00'))],
        )
        request = self.factory.post(f'/api/savings-accounts/{account.pk}/reverse_transaction/', {
            'transaction_id': original.pk, 'reason':'Incorrect savings deposit',
        }, format='json')
        force_authenticate(request, user=self.reviewer)
        response = SavingsAccountViewSet.as_view({'post':'reverse_transaction'})(request, pk=account.pk)
        self.assertEqual(response.status_code, 201, response.data)
        account.refresh_from_db()
        self.assertEqual(account.balance, Decimal('0.00'))
        reversal = TransactionReversal.objects.get(savings_transaction=original)
        self.assertEqual(reversal.reversal_journal.reversal_of.source_reference, f'savings_transaction:{original.pk}')
        self.assertTrue(SavingsTransaction.objects.filter(
            account=account, transaction_no=f'REV-SV-{original.pk:08d}', transaction_type='withdrawal',
        ).exists())

    def test_transaction_creator_cannot_reverse_own_repayment(self):
        today = timezone.localdate()
        installment = self.loan_account.installments.get(number=1)
        installment.principal_paid = Decimal('10.00')
        installment.save(update_fields=['principal_paid'])
        repayment = Repayment.objects.create(
            loan=self.loan_account, receipt_no='REV-SELF-001', amount=Decimal('10.00'),
            received_on=today, payment_channel='bank', received_by=self.user,
        )
        RepaymentAllocation.objects.create(
            repayment=repayment, installment=installment, principal_amount=Decimal('10.00'),
        )
        post_operational_journal(
            source_reference=f'loan_repayment:{repayment.pk}', voucher_no=f'REV-SELF-GL-{repayment.pk}',
            entry_date=today, narration='Original repayment', branch=self.branch, actor=self.user,
            debit_items=[('bank_account', Decimal('10.00'))],
            credit_items=[('loan_receivable_account', Decimal('10.00'))],
        )
        request = self.factory.post(f'/api/loan-accounts/{self.loan_account.pk}/reverse_repayment/', {
            'repayment_id': repayment.pk, 'reason':'Test self reversal block',
        }, format='json')
        force_authenticate(request, user=self.user)
        response = LoanAccountViewSet.as_view({'post':'reverse_repayment'})(request, pk=self.loan_account.pk)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(TransactionReversal.objects.filter(repayment=repayment).exists())


class LoanRecoveryRescheduleTests(LoanAdvanceWorkflowTests):
    def setUp(self):
        super().setUp()
        self.reviewer = get_user_model().objects.create_user(username='reschedule-reviewer')
        StaffProfile.objects.create(user=self.reviewer, role='accountant', branch=self.branch)

    def test_recovery_followup_records_promise_and_next_action(self):
        today = timezone.localdate()
        request = self.factory.post('/api/recovery-followups/', {
            'loan':self.loan_account.pk, 'follow_up_date':today.isoformat(),
            'method':'visit', 'outcome':'promise_to_pay',
            'promise_amount':'150.00', 'promise_date':(today+timedelta(days=3)).isoformat(),
            'next_follow_up_date':(today+timedelta(days=4)).isoformat(),
            'notes':'Member requested a short extension.',
        }, format='json')
        force_authenticate(request, user=self.user)
        response = RecoveryFollowUpViewSet.as_view({'post':'create'})(request)
        self.assertEqual(response.status_code, 201, response.data)
        item = RecoveryFollowUp.objects.get(pk=response.data['id'])
        self.assertEqual(item.officer, self.user)
        self.assertEqual(item.promise_amount, Decimal('150.00'))
        self.assertEqual(item.outcome, 'promise_to_pay')

    def test_reschedule_requires_independent_approval_and_preserves_balances(self):
        today = timezone.localdate()
        request = self.factory.post('/api/loan-reschedules/', {
            'loan':self.loan_account.pk, 'reference':'RS-ADV-001',
            'reason':'Member income cycle changed; move installments to monthly dates.',
            'effective_on':today.isoformat(),
            'proposed_schedule':[
                {'installment_id':self.loan_account.installments.get(number=1).pk,
                 'due_date':(today+timedelta(days=30)).isoformat(),
                 'remaining_principal':'500.00','remaining_interest':'50.00'},
                {'installment_id':self.loan_account.installments.get(number=2).pk,
                 'due_date':(today+timedelta(days=60)).isoformat(),
                 'remaining_principal':'500.00','remaining_interest':'50.00'},
            ],
        }, format='json')
        force_authenticate(request, user=self.user)
        created = LoanRescheduleRequestViewSet.as_view({'post':'create'})(request)
        self.assertEqual(created.status_code, 201, created.data)
        reschedule_id = created.data['id']
        self_approval = self.factory.post(f'/api/loan-reschedules/{reschedule_id}/approve/', {}, format='json')
        force_authenticate(self_approval, user=self.user)
        denied = LoanRescheduleRequestViewSet.as_view({'post':'approve'})(self_approval, pk=reschedule_id)
        self.assertEqual(denied.status_code, 400)
        approval = self.factory.post(f'/api/loan-reschedules/{reschedule_id}/approve/', {}, format='json')
        force_authenticate(approval, user=self.reviewer)
        approved = LoanRescheduleRequestViewSet.as_view({'post':'approve'})(approval, pk=reschedule_id)
        self.assertEqual(approved.status_code, 200, approved.data)
        first = self.loan_account.installments.get(number=1)
        second = self.loan_account.installments.get(number=2)
        self.assertEqual(first.due_date, today+timedelta(days=30))
        self.assertEqual(second.due_date, today+timedelta(days=60))
        self.assertEqual(sum((row.principal_due-row.principal_paid for row in self.loan_account.installments.all()),Decimal('0.00')),Decimal('1000.00'))
        self.assertEqual(sum((row.interest_due-row.interest_paid for row in self.loan_account.installments.all()),Decimal('0.00')),Decimal('100.00'))
        self.assertEqual(LoanRescheduleRequest.objects.get(pk=reschedule_id).status,'approved')

    def test_reschedule_rejects_changed_schedule_before_approval(self):
        today = timezone.localdate()
        first = self.loan_account.installments.get(number=1)
        second = self.loan_account.installments.get(number=2)
        request = self.factory.post('/api/loan-reschedules/', {
            'loan':self.loan_account.pk, 'reference':'RS-ADV-002',
            'reason':'Reschedule due to seasonal income.',
            'effective_on':today.isoformat(),
            'proposed_schedule':[
                {'installment_id':first.pk,'due_date':(today+timedelta(days=30)).isoformat(),'remaining_principal':'500.00','remaining_interest':'50.00'},
                {'installment_id':second.pk,'due_date':(today+timedelta(days=60)).isoformat(),'remaining_principal':'500.00','remaining_interest':'50.00'},
            ],
        }, format='json')
        force_authenticate(request, user=self.user)
        created = LoanRescheduleRequestViewSet.as_view({'post':'create'})(request)
        self.assertEqual(created.status_code, 201, created.data)
        first.principal_paid = Decimal('5.00')
        first.save(update_fields=['principal_paid'])
        approval = self.factory.post(f"/api/loan-reschedules/{created.data['id']}/approve/", {}, format='json')
        force_authenticate(approval, user=self.reviewer)
        response = LoanRescheduleRequestViewSet.as_view({'post':'approve'})(approval, pk=created.data['id'])
        self.assertEqual(response.status_code, 400)
        first.refresh_from_db()
        self.assertEqual(first.due_date,today+timedelta(days=7))


class CollectionTargetPerformanceTests(LoanAdvanceWorkflowTests):
    def setUp(self):
        super().setUp()
        self.officer = get_user_model().objects.create_user(username='collection-officer', first_name='Field', last_name='Officer')
        StaffProfile.objects.create(user=self.officer, role='field_officer', branch=self.branch)

    def test_target_creation_and_recovery_performance_report(self):
        today=timezone.localdate()
        target_request=self.factory.post('/api/collection-targets/', {
            'branch':self.branch.pk,'officer':self.officer.pk,
            'period_start':today.replace(day=1).isoformat(),
            'period_end':today.replace(day=monthrange(today.year,today.month)[1]).isoformat(),
            'loan_collection_target':'1000.00','savings_collection_target':'250.00','member_visit_target':20,
            'notes':'Monthly field collection target.',
        },format='json')
        force_authenticate(target_request,user=self.user)
        target_response=CollectionTargetViewSet.as_view({'post':'create'})(target_request)
        self.assertEqual(target_response.status_code,201,target_response.data)
        Repayment.objects.create(
            loan=self.loan_account,receipt_no='PERF-R-001',amount=Decimal('400.00'),
            received_on=today,payment_channel='cash',received_by=self.officer,
        )
        RecoveryFollowUp.objects.create(
            loan=self.loan_account,follow_up_date=today,method='visit',outcome='contacted',
            officer=self.officer,notes='Visited member.',
        )
        report_request=self.factory.get('/api/reports/recovery-performance/',{
            'date_from':today.replace(day=1).isoformat(),'date_to':today.isoformat(),
        })
        force_authenticate(report_request,user=self.user)
        report=RecoveryPerformanceReportView.as_view()(report_request)
        self.assertEqual(report.status_code,200,report.data)
        row=next(x for x in report.data['officers'] if x['officer_id']==self.officer.pk)
        self.assertEqual(row['loan_collection_target'],Decimal('1000.00'))
        self.assertEqual(row['loan_collection_actual'],Decimal('400.00'))
        self.assertEqual(row['loan_target_achievement_percent'],Decimal('40.00'))
        self.assertEqual(row['member_visits_completed'],1)

    def test_target_cannot_assign_officer_from_another_branch(self):
        other_branch=Branch.objects.create(organization=self.branch.organization,name='Other Branch',code='OTHER')
        other=get_user_model().objects.create_user(username='other-branch-officer')
        StaffProfile.objects.create(user=other,role='field_officer',branch=other_branch)
        today=timezone.localdate()
        request=self.factory.post('/api/collection-targets/',{
            'branch':self.branch.pk,'officer':other.pk,
            'period_start':today.isoformat(),'period_end':today.isoformat(),
            'loan_collection_target':'0.00','savings_collection_target':'0.00','member_visit_target':0,
        },format='json')
        force_authenticate(request,user=self.user)
        response=CollectionTargetViewSet.as_view({'post':'create'})(request)
        self.assertEqual(response.status_code,400)


class PortfolioRiskReportTests(LoanAdvanceWorkflowTests):
    def test_par_uses_full_loan_principal_for_any_overdue_installment(self):
        today=timezone.localdate()
        first=self.loan_account.installments.get(number=1)
        first.due_date=today-timedelta(days=45)
        first.save(update_fields=['due_date'])
        request=self.factory.get('/api/reports/portfolio-risk/',{'as_of':today.isoformat(),'include_loans':'true'})
        force_authenticate(request,user=self.user)
        response=PortfolioRiskReportView.as_view()(request)
        self.assertEqual(response.status_code,200,response.data)
        data=response.data
        self.assertEqual(data['portfolio']['gross_principal_outstanding'],Decimal('1000.00'))
        self.assertEqual(data['portfolio']['overdue_total'],Decimal('550.00'))
        self.assertEqual(data['par']['par30']['principal_at_risk'],Decimal('1000.00'))
        self.assertEqual(data['par']['par30']['percentage'],Decimal('100.00'))
        self.assertEqual(data['par']['par60']['percentage'],Decimal('0.00'))
        self.assertEqual(data['risk_classification']['30_59_days']['loan_count'],1)
        self.assertEqual(data['loans'][0]['days_past_due'],45)
        self.assertEqual(data['loans'][0]['risk_classification'],'30_59_days')

    def test_current_loan_is_not_in_par_and_invalid_as_of_is_rejected(self):
        today=timezone.localdate()
        request=self.factory.get('/api/reports/portfolio-risk/',{'as_of':today.isoformat()})
        force_authenticate(request,user=self.user)
        response=PortfolioRiskReportView.as_view()(request)
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['par']['par1']['loan_count'],0)
        self.assertEqual(response.data['risk_classification']['current']['loan_count'],1)
        invalid=self.factory.get('/api/reports/portfolio-risk/',{'as_of':'not-a-date'})
        force_authenticate(invalid,user=self.user)
        rejected=PortfolioRiskReportView.as_view()(invalid)
        self.assertEqual(rejected.status_code,400)


class LoanProvisioningPhase129Tests(TestCase):
    def setUp(self):
        from rest_framework.test import APIRequestFactory, force_authenticate
        from .models import LoanProduct, LoanApplication, LoanAccount, Installment, LoanProvisionPolicy, LoanProvisionRun, LoanProvisionLine
        from .views import LoanProvisioningView
        self.factory=APIRequestFactory()
        self.view=LoanProvisioningView.as_view()
        self.policy_model=LoanProvisionPolicy
        self.run_model=LoanProvisionRun
        self.line_model=LoanProvisionLine
        self.creator=get_user_model().objects.create_user(username='provision-creator')
        self.approver=get_user_model().objects.create_user(username='provision-approver')
        org=Organization.objects.create(name='Provision Test',short_name='PRV')
        self.branch=Branch.objects.create(organization=org,name='Provision Branch',code='PRV')
        StaffProfile.objects.create(user=self.creator,role='admin',branch=None)
        StaffProfile.objects.create(user=self.approver,role='accountant',branch=self.branch)
        member=Member.objects.create(branch=self.branch,member_no='PRV-M-1',full_name='Test Member',approval_status='approved')
        product=LoanProduct.objects.create(name='Provision Loan',code='PRV-L',annual_interest_rate=Decimal('12'),max_amount=Decimal('10000'))
        application=LoanApplication.objects.create(member=member,product=product,requested_amount=Decimal('1000'),requested_periods=10,purpose='Test',applied_by=self.creator,status='disbursed')
        self.loan=LoanAccount.objects.create(application=application,account_no='PRV-A-1',principal_amount=Decimal('1000'),total_interest=Decimal('100'),disbursed_on=date(2026,1,1))
        Installment.objects.create(loan=self.loan,number=1,due_date=date(2026,10,14),principal_due=Decimal('1000'),interest_due=Decimal('100'))

    def call_api(self,user,method,data=None,**kwargs):
        request=getattr(self.factory,method)('/api/provisioning/',data or {},format='json')
        force_authenticate(request,user=user)
        return self.view(request,**kwargs)

    def test_policy_requires_independent_approval_and_run_is_idempotent(self):
        policy_response=self.call_api(self.creator,'post',{
            'name':'SBPS internal test policy','reference':'PRV-POL-1','effective_from':'2026-01-01',
            'rules':[{'min_dpd':0,'max_dpd':29,'rate_percent':'1.00'},{'min_dpd':30,'max_dpd':None,'rate_percent':'5.00'}]
        })
        self.assertEqual(policy_response.status_code,201)
        policy_id=policy_response.data['id']
        self.assertEqual(policy_response.data['status'],'pending')
        self.assertEqual(self.call_api(self.creator,'post',{'action':'approve'},policy_id=policy_id).status_code,400)
        approved=self.call_api(self.approver,'post',{'action':'approve'},policy_id=policy_id)
        self.assertEqual(approved.status_code,200)
        first=self.call_api(self.approver,'post',{'action':'run','policy_id':policy_id,'as_of':'2026-11-28','branch_id':self.branch.id})
        second=self.call_api(self.approver,'post',{'action':'run','policy_id':policy_id,'as_of':'2026-11-28','branch_id':self.branch.id})
        self.assertEqual(first.status_code,201)
        self.assertEqual(second.status_code,200)
        self.assertEqual(first.data['id'],second.data['id'])
        self.assertEqual(first.data['loan_count'],1)
        self.assertEqual(Decimal(first.data['required_provision']),Decimal('50.00'))
        self.assertEqual(first.data['lines'][0]['days_past_due'],45)
        self.assertEqual(self.run_model.objects.count(),1)
        self.assertEqual(self.line_model.objects.count(),1)

    def test_creator_cannot_approve_own_policy(self):
        response=self.call_api(self.creator,'post',{
            'name':'No self approval','reference':'PRV-POL-2','effective_from':'2026-01-01',
            'rules':[{'min_dpd':0,'max_dpd':None,'rate_percent':'2'}]
        })
        result=self.call_api(self.creator,'post',{'action':'approve'},policy_id=response.data['id'])
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.policy_model.objects.get(pk=response.data['id']).status,'pending')


class LoanInsuranceWorkflowTests(LoanAdvanceWorkflowTests):
    def test_insurance_enrollment_claim_approval_and_payment_controls(self):
        from .models import LoanInsuranceProduct, LoanInsuranceEnrollment, LoanInsuranceClaim
        from .views import LoanInsuranceView
        from rest_framework.test import APIRequestFactory, force_authenticate
        factory=APIRequestFactory()
        view=LoanInsuranceView.as_view()
        product=LoanInsuranceProduct.objects.create(code='TEST-COVER',name='Test Cover',provider_name='Test Insurer',coverage_amount=Decimal('5000'),premium_amount=Decimal('100'),created_by=self.user)
        enrollment=LoanInsuranceEnrollment.objects.create(loan=self.loan_account,product=product,policy_number='TEST-POL-1',coverage_amount=product.coverage_amount,premium_amount=product.premium_amount,start_date=self.loan_account.disbursed_on,end_date=self.loan_account.disbursed_on+timedelta(days=365),enrolled_by=self.user)
        submitter=get_user_model().objects.create_user(username='insurance-submitter')
        reviewer=get_user_model().objects.create_user(username='insurance-reviewer')
        payer=get_user_model().objects.create_user(username='insurance-payer')
        StaffProfile.objects.create(user=submitter,role='field_officer',branch=self.branch)
        StaffProfile.objects.create(user=reviewer,role='accountant',branch=self.branch)
        StaffProfile.objects.create(user=payer,role='admin',branch=None)
        incident=enrollment.start_date+timedelta(days=10)
        req=factory.post('/api/insurance/claims/',{'enrollment_id':enrollment.id,'reference':'TEST-CLM-1','claim_type':'medical','incident_date':incident.isoformat(),'claim_amount':'1200','description':'Test claim'},format='json')
        force_authenticate(req,user=submitter)
        created=view(req,resource='claims')
        self.assertEqual(created.status_code,201,created.data)
        claim_id=created.data['id']
        self.assertEqual(LoanInsuranceClaim.objects.get(pk=claim_id).status,'submitted')
        req=factory.post('/api/insurance/claims/1/',{'action':'approve','approved_amount':'1000'},format='json')
        force_authenticate(req,user=reviewer)
        approved=view(req,resource='claims',record_id=claim_id)
        self.assertEqual(approved.status_code,200,approved.data)
        req=factory.post('/api/insurance/claims/1/',{'action':'pay','payment_reference':'BANK-REF-1'},format='json')
        force_authenticate(req,user=payer)
        paid=view(req,resource='claims',record_id=claim_id)
        self.assertEqual(paid.status_code,200,paid.data)
        self.assertEqual(paid.data['status'],'paid')
        self.assertEqual(Decimal(paid.data['paid_amount']),Decimal('1000'))
        self.assertEqual(LoanInsuranceClaim.objects.get(pk=claim_id).payment_reference,'BANK-REF-1')

from .models import SavingsScheme, SavingsMaturityQuote, SavingsProduct, SavingsAccount, SavingsTransaction
from .views import SavingsSchemeViewSet, SavingsMaturityQuoteViewSet


class SavingsMaturityWorkflowTests(TestCase):
    def setUp(self):
        self.factory=APIRequestFactory()
        self.org=Organization.objects.create(name='DPS Test',short_name='DPST')
        self.branch=Branch.objects.create(organization=self.org,name='DPS Branch',code='DPST')
        User=get_user_model()
        self.maker=User.objects.create_user(username='dps-maker')
        self.checker=User.objects.create_user(username='dps-checker')
        self.payer=User.objects.create_user(username='dps-payer')
        from .models import StaffProfile
        for user in (self.maker,self.checker,self.payer):
            StaffProfile.objects.create(user=user,role='accountant',branch=self.branch)
        self.member=Member.objects.create(branch=self.branch,member_no='DPS-M-001',full_name='DPS Member',status='active',approval_status='approved')
        self.product=SavingsProduct.objects.create(name='DPS Product',code='DPS-P',annual_interest_rate=Decimal('12.0000'),minimum_balance=0,is_withdrawable=True)
        self.account=SavingsAccount.objects.create(member=self.member,product=self.product,account_no='DPS-A-001',opened_on=date(2025,1,1))
        self.scheme=SavingsScheme.objects.create(account=self.account,installment_amount=Decimal('1000.00'),frequency='monthly',installment_count=1,start_date=date(2025,1,1),annual_interest_rate=Decimal('12.0000'),created_by=self.maker)
        SavingsTransaction.objects.create(account=self.account,transaction_no='DPS-CONTRIB-1',transaction_type='deposit',amount=Decimal('1000.00'),transaction_date=date(2025,1,1),channel='cash',received_by=self.maker)
        self.cash=ChartOfAccount.objects.create(code='DPS-CASH',name='DPS Cash',account_type='asset')
        self.bank=ChartOfAccount.objects.create(code='DPS-BANK',name='DPS Bank',account_type='asset')
        self.mobile=ChartOfAccount.objects.create(code='DPS-MOBILE',name='DPS Mobile',account_type='asset')
        self.savings_gl=ChartOfAccount.objects.create(code='DPS-SAV-LIAB',name='DPS Savings Liability',account_type='liability')
        self.interest_expense=ChartOfAccount.objects.create(code='DPS-INT-EXP',name='DPS Interest Expense',account_type='expense')
        self.loan=ChartOfAccount.objects.create(code='DPS-LOAN',name='DPS Loan Receivable',account_type='asset')
        self.loan_income=ChartOfAccount.objects.create(code='DPS-LOAN-INC',name='DPS Loan Income',account_type='income')
        AccountingSettings.objects.create(cash_account=self.cash,bank_account=self.bank,mobile_money_account=self.mobile,other_receipts_account=self.mobile,loan_receivable_account=self.loan,loan_interest_income_account=self.loan_income,member_savings_liability_account=self.savings_gl,savings_interest_expense_account=self.interest_expense)

    def test_daily_weighted_interest_requires_independent_approval_and_posts_payout(self):
        request=self.factory.post('/api/savings-schemes/1/quote/',{'quote_date':'2025-02-01'},format='json')
        force_authenticate(request,user=self.maker)
        response=SavingsSchemeViewSet.as_view({'post':'quote'})(request,pk=self.scheme.pk)
        self.assertEqual(response.status_code,201,response.data)
        quote=SavingsMaturityQuote.objects.get(scheme=self.scheme)
        self.assertEqual(quote.principal_amount,Decimal('1000.00'))
        self.assertEqual(quote.accrued_interest,Decimal('10.19'))
        self.assertEqual(quote.maturity_amount,Decimal('1010.19'))

        request=self.factory.post(f'/api/savings-maturity-quotes/{quote.pk}/approve/')
        force_authenticate(request,user=self.maker)
        response=SavingsMaturityQuoteViewSet.as_view({'post':'approve'})(request,pk=quote.pk)
        self.assertEqual(response.status_code,400)

        request=self.factory.post(f'/api/savings-maturity-quotes/{quote.pk}/approve/')
        force_authenticate(request,user=self.checker)
        response=SavingsMaturityQuoteViewSet.as_view({'post':'approve'})(request,pk=quote.pk)
        self.assertEqual(response.status_code,200,response.data)

        request=self.factory.post(f'/api/savings-maturity-quotes/{quote.pk}/pay/',{'channel':'bank'},format='json')
        force_authenticate(request,user=self.payer)
        response=SavingsMaturityQuoteViewSet.as_view({'post':'pay'})(request,pk=quote.pk)
        self.assertEqual(response.status_code,201,response.data)
        quote.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual(quote.status,'paid')
        self.assertEqual(quote.scheme.status,'matured')
        self.assertEqual(self.account.balance,Decimal('0.00'))
        self.assertEqual(JournalEntry.objects.filter(source_reference__in=[f'savings_maturity_interest:{quote.pk}',f'savings_maturity_payout:{quote.pk}']).count(),2)


from rest_framework.test import APIClient


class HealthEndpointTests(TestCase):
    def test_health_endpoint_confirms_database_readiness(self):
        response = APIClient().get('/api/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'ok')
        self.assertEqual(response.data['database'], 'ok')


from types import SimpleNamespace
from rest_framework.test import APIRequestFactory
from .permissions import SBPSPermission, staff_branch


class StaffAccessHardeningTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='access-hardening-officer')
        organization = Organization.objects.create(name='Access Test Org', short_name='ACCESS')
        self.branch = Branch.objects.create(organization=organization, name='Access Branch', code='ACCESS')
        self.profile = StaffProfile.objects.create(
            user=self.user, branch=self.branch, role='field_officer',
            employment_status='active', is_active=True,
        )
        self.factory = APIRequestFactory()
        self.view = SimpleNamespace(action='list', queryset=Member.objects.all())

    def test_resigned_staff_are_denied_even_if_is_active_flag_was_not_cleared(self):
        self.profile.employment_status = 'resigned'
        self.profile.save(update_fields=['employment_status'])
        request = self.factory.get('/api/members/')
        request.user = self.user

        self.assertFalse(SBPSPermission().has_permission(request, self.view))
        self.assertIs(staff_branch(self.user), False)

    def test_inactive_employment_status_is_denied(self):
        self.profile.employment_status = 'inactive'
        self.profile.save(update_fields=['employment_status'])
        request = self.factory.get('/api/members/')
        request.user = self.user

        self.assertFalse(SBPSPermission().has_permission(request, self.view))

    def test_unknown_custom_write_action_is_denied_to_read_only_role(self):
        request = self.factory.post('/api/members/unclassified-action/', {}, format='json')
        request.user = self.user
        view = SimpleNamespace(action='unclassified_action', queryset=Member.objects.all())

        self.assertFalse(SBPSPermission().has_permission(request, view))

    def test_active_staff_can_read_assigned_branch_resources(self):
        request = self.factory.get('/api/members/')
        request.user = self.user

        self.assertTrue(SBPSPermission().has_permission(request, self.view))
        self.assertEqual(staff_branch(self.user), self.branch.pk)


from .views import LoanProvisioningView, LoanInsuranceView, report_branch_id


class SpecializedFinancialViewAccessTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='special-finance-access-officer')
        organization = Organization.objects.create(name='Special Finance Test', short_name='SPECIAL')
        branch = Branch.objects.create(organization=organization, name='Special Branch', code='SPECIAL')
        self.profile = StaffProfile.objects.create(
            user=self.user, branch=branch, role='accountant',
            employment_status='active', is_active=True,
        )

    def test_provisioning_view_rejects_resigned_staff(self):
        self.profile.employment_status = 'resigned'
        self.profile.save(update_fields=['employment_status'])
        self.assertIsNone(LoanProvisioningView()._role(self.user))
        self.assertIs(LoanProvisioningView()._branch(self.user), False)

    def test_insurance_view_rejects_resigned_staff(self):
        self.profile.employment_status = 'resigned'
        self.profile.save(update_fields=['employment_status'])
        self.assertIsNone(LoanInsuranceView()._role(self.user))
        self.assertIs(LoanInsuranceView()._branch(self.user), False)

    def test_report_branch_helper_rejects_resigned_staff(self):
        from rest_framework.exceptions import ValidationError
        self.profile.employment_status = 'resigned'
        self.profile.save(update_fields=['employment_status'])
        request = APIRequestFactory().get('/api/reports/trial-balance/')
        request.user = self.user
        with self.assertRaises(ValidationError):
            report_branch_id(request)
