from django.contrib.auth import get_user_model
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction, connection
from django.shortcuts import get_object_or_404
from django.db.models import Sum, Count, Q
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from .permissions import SBPSPermission, scope_queryset
from .audit import record_audit

from .accounting import post_operational_journal
from .models import SavingsScheme, SavingsMaturityQuote, Organization, Branch, StaffProfile, Samity, Member, LoanProduct, LoanApplication, LoanAccount, Installment, Repayment, RepaymentAllocation, TellerClose, AccountingSettings, FieldCollectionSheet, SavingsAccount, SavingsTransaction, ChartOfAccount, JournalLine, BankStatementLine, Designation, Investor, LoanPurpose, Holiday, ProcessConfig, ApprovalCeiling, ProductMapping, AccountMapping, ApplicationSetting, FamilyGraceRule, WorkingAreaLog, MemberGroup, MemberCategory, MemberDetail, MemberPassbookStock, MemberPassbook, MemberOpeningBalanceBatch, MemberOpeningBalanceLine, LoanAdvanceReceipt, LoanAdvanceAdjustment, LoanRebate, LoanRebateAllocation, LoanWriteOff, LoanWriteOffAllocation, TransactionReversal, RecoveryFollowUp, LoanRescheduleRequest, CollectionTarget, LoanProvisionPolicy, LoanProvisionRun, LoanProvisionLine
from .serializers import SavingsSchemeSerializer, SavingsMaturityQuoteSerializer, BranchSerializer, SamitySerializer, MemberSerializer, LoanProductSerializer, LoanApplicationSerializer, LoanAccountSerializer, RepaymentInputSerializer, TellerCloseSerializer, FieldCollectionSheetSerializer, FieldCollectionSubmitSerializer, FieldCollectionVerifySerializer, BankStatementLineSerializer, DesignationSerializer, InvestorSerializer, LoanPurposeSerializer, HolidaySerializer, ProcessConfigSerializer, ApprovalCeilingSerializer, ProductMappingSerializer, AccountMappingSerializer, ApplicationSettingSerializer, FamilyGraceRuleSerializer, StaffProfileSerializer, WorkingAreaLogSerializer, MemberGroupSerializer, MemberCategorySerializer, MemberDetailSerializer, MemberPassbookStockSerializer, MemberPassbookSerializer, OnlyMemberInfoSerializer, MemberOpeningBalanceBatchSerializer, LoanAdvanceReceiptSerializer, LoanAdvanceApplySerializer, LoanRebateCreateSerializer, LoanWriteOffCreateSerializer, LoanRebateSerializer, LoanWriteOffSerializer, RecoveryFollowUpSerializer, LoanRescheduleCreateSerializer, LoanRescheduleRequestSerializer, CollectionTargetSerializer

CENT = Decimal('0.01')
def money(value): return value.quantize(CENT, rounding=ROUND_HALF_UP)
def add_months(day, months):
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, monthrange(year, month)[1]))


def ensure_collection_sheet_open(user, samity, business_date):
    if samity is None:
        return
    Samity.objects.select_for_update().get(pk=samity.pk)
    if FieldCollectionSheet.objects.filter(
        field_officer=user, samity=samity, business_date=business_date,
        status__in=['submitted', 'verified'],
    ).exists():
        raise ValidationError('This samity collection sheet has already been submitted. New cash collections for this date are locked.')

def make_schedule(loan, product, periods, start_date):
    principal = loan.principal_amount
    annual = product.annual_interest_rate / Decimal('100')
    per_rate = annual / (Decimal('12') if product.frequency == 'monthly' else Decimal('52'))
    if product.interest_method == 'flat':
        years = Decimal(periods) / (Decimal('12') if product.frequency == 'monthly' else Decimal('52'))
        total_interest = money(principal * annual * years)
        regular_interest = money(total_interest / periods)
        regular_principal = money(principal / periods)
        remaining = principal
        for n in range(1, periods + 1):
            p = remaining if n == periods else regular_principal
            i = total_interest - regular_interest * (periods - 1) if n == periods else regular_interest
            remaining -= p
            due = add_months(start_date, n) if product.frequency == 'monthly' else start_date + timedelta(weeks=n)
            Installment.objects.create(loan=loan, number=n, due_date=due, principal_due=p, interest_due=i)
    else:
        if per_rate == 0:
            payment = money(principal / periods)
        else:
            factor = (Decimal('1') + per_rate) ** periods
            payment = money(principal * per_rate * factor / (factor - Decimal('1')))
        remaining = principal
        total_interest = Decimal('0')
        for n in range(1, periods + 1):
            interest = money(remaining * per_rate)
            principal_part = remaining if n == periods else min(remaining, payment - interest)
            principal_part = money(principal_part)
            if n == periods: principal_part = remaining
            total_interest += interest
            remaining -= principal_part
            due = add_months(start_date, n) if product.frequency == 'monthly' else start_date + timedelta(weeks=n)
            Installment.objects.create(loan=loan, number=n, due_date=due, principal_due=principal_part, interest_due=interest)
    return money(total_interest)

class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
                cursor.fetchone()
        except Exception:
            return Response({'service': 'SBPS Microfinance API', 'status': 'unavailable'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({'service': 'SBPS Microfinance API', 'status': 'ok', 'phase': 'loan-management', 'database': 'ok'})

class BranchViewSet(viewsets.ModelViewSet):
    queryset = Branch.objects.filter(is_active=True).order_by('name')
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, relation='id')
    serializer_class = BranchSerializer
    permission_classes = [SBPSPermission]

class SamityViewSet(viewsets.ModelViewSet):
    queryset = Samity.objects.select_related('branch').order_by('name')
    serializer_class = SamitySerializer
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user)
    permission_classes = [SBPSPermission]

class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.select_related('branch', 'samity', 'group', 'category', 'created_by', 'approved_by').order_by('member_no')
    serializer_class = MemberSerializer
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user)
    permission_classes = [SBPSPermission]
    search_fields = ['member_no', 'full_name', 'phone', 'national_id']
    filterset_fields = ['branch', 'samity', 'group', 'category', 'status', 'gender', 'approval_status']
    def perform_create(self, serializer):
        member = serializer.save(created_by=self.request.user)
        record_audit(self.request.user, 'member.created', member, {'member_no': member.member_no, 'branch_id': member.branch_id})
    def perform_update(self, serializer):
        member = serializer.save()
        record_audit(self.request.user, 'member.updated', member, {'member_no': member.member_no})
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        member = Member.objects.select_for_update().get(pk=self.get_object().pk)
        if member.created_by_id == request.user.id:
            raise ValidationError('The employee who registered this member cannot approve the same member.')
        if member.approval_status != 'pending':
            raise ValidationError('Only pending member registrations can be approved.')
        member.approval_status = 'approved'
        member.approved_by = request.user
        member.approved_at = timezone.now()
        member.rejection_reason = ''
        member.save(update_fields=['approval_status', 'approved_by', 'approved_at', 'rejection_reason'])
        record_audit(request.user, 'member.approved', member, {'member_no': member.member_no})
        return Response(self.get_serializer(member).data)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        member = Member.objects.select_for_update().get(pk=self.get_object().pk)
        if member.created_by_id == request.user.id:
            raise ValidationError('The employee who registered this member cannot reject the same member.')
        if member.approval_status != 'pending':
            raise ValidationError('Only pending member registrations can be rejected.')
        reason = str(request.data.get('reason', '')).strip()
        if not reason:
            raise ValidationError({'reason': 'A rejection reason is required.'})
        member.approval_status = 'rejected'
        member.approved_by = request.user
        member.approved_at = timezone.now()
        member.rejection_reason = reason
        member.save(update_fields=['approval_status', 'approved_by', 'approved_at', 'rejection_reason'])
        record_audit(request.user, 'member.rejected', member, {'member_no': member.member_no})
        return Response(self.get_serializer(member).data)

class LoanProductViewSet(viewsets.ModelViewSet):
    queryset = LoanProduct.objects.order_by('name')
    serializer_class = LoanProductSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['is_active','frequency','interest_method']
    search_fields = ['code','name']

class LoanApplicationViewSet(viewsets.ModelViewSet):
    queryset = LoanApplication.objects.select_related('member','product').order_by('-created_at')
    serializer_class = LoanApplicationSerializer
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, 'member__branch_id')
    permission_classes = [SBPSPermission]
    filterset_fields = ['status','member','product']
    search_fields = ['member__member_no','member__full_name']

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        application = LoanApplication.objects.select_for_update().select_related('product').get(pk=self.get_object().pk)
        if application.applied_by_id == request.user.id:
            raise ValidationError('The applicant who created this application cannot approve it.')
        if application.status not in ('submitted', 'pending_second_approval'):
            raise ValidationError('Only submitted or second-approval-pending applications can be approved.')

        profile = getattr(request.user, 'staffprofile', None)
        approver_role = 'admin' if request.user.is_superuser else (profile.role if profile else None)
        designation_id = profile.designation_id if profile else None
        if not approver_role:
            raise ValidationError('An active staff role is required to approve a loan.')

        # Resolve the most specific active ceiling for this approver, designation and product.
        ceilings = list(ApprovalCeiling.objects.filter(
            is_active=True, role=approver_role,
        ).filter(
            Q(loan_product=application.product) | Q(loan_product__isnull=True),
        ).filter(
            Q(designation_id=designation_id) | Q(designation__isnull=True),
        ))
        ceilings.sort(key=lambda row: (
            row.loan_product_id is not None,
            row.designation_id is not None,
        ), reverse=True)
        ceiling = ceilings[0] if ceilings else None
        if ceiling and application.requested_amount > ceiling.maximum_amount:
            raise ValidationError({
                'requested_amount': f'This approver is limited to {money(ceiling.maximum_amount)} for the selected loan product.'
            })

        now = timezone.now()
        note = str(request.data.get('note', '')).strip()[:2000]
        if application.status == 'submitted':
            application.first_approved_by = request.user
            application.first_approved_at = now
            if ceiling and ceiling.requires_second_approval:
                application.status = 'pending_second_approval'
                event = 'loan_application.first_approved'
            else:
                application.status = 'approved'
                event = 'loan_application.approved'
        else:
            if application.first_approved_by_id == request.user.id:
                raise ValidationError('A different authorized staff member must provide the second approval.')
            application.second_approved_by = request.user
            application.second_approved_at = now
            application.status = 'approved'
            event = 'loan_application.second_approved'

        application.reviewed_by = request.user
        application.reviewed_at = now
        if note:
            application.review_note = note
        application.save(update_fields=[
            'status', 'first_approved_by', 'first_approved_at',
            'second_approved_by', 'second_approved_at',
            'reviewed_by', 'reviewed_at', 'review_note',
        ])
        record_audit(request.user, event, application, {
            'requested_amount': str(application.requested_amount),
            'ceiling_id': ceiling.pk if ceiling else None,
            'requires_second_approval': bool(ceiling and ceiling.requires_second_approval),
        })
        return Response(self.get_serializer(application).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        application = LoanApplication.objects.select_for_update().get(pk=self.get_object().pk)
        if application.applied_by_id == request.user.id:
            raise ValidationError('The applicant who created this application cannot reject it.')
        if application.status != 'submitted':
            raise ValidationError('Only submitted applications can be rejected.')
        note = str(request.data.get('note','')).strip()
        if not note: raise ValidationError({'note':'A rejection reason is required.'})
        application.status = 'rejected'
        record_audit(request.user, 'loan_application.rejected', application, {'review_note': note[:2000]})
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.review_note = note[:2000]
        application.save(update_fields=['status','reviewed_by','reviewed_at','review_note'])
        return Response(self.get_serializer(application).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def disburse(self, request, pk=None):
        application = LoanApplication.objects.select_for_update().select_related('product').get(pk=self.get_object().pk)
        if application.status != 'approved':
            raise ValidationError('Only approved applications can be disbursed.')
        from django.utils.dateparse import parse_date
        disbursed_on = parse_date(str(request.data.get('disbursed_on', timezone.localdate())))
        if not disbursed_on: raise ValidationError({'disbursed_on':'Use YYYY-MM-DD.'})
        account = LoanAccount.objects.create(application=application,account_no=f"SBPS-LN-{application.pk:08d}",principal_amount=application.requested_amount,total_interest=Decimal('0.00'),disbursed_on=disbursed_on)
        total_interest = make_schedule(account, application.product, application.requested_periods, disbursed_on)
        account.total_interest = total_interest
        account.save(update_fields=['total_interest'])
        post_operational_journal(
            source_reference=f'loan_disbursement:{account.pk}', voucher_no=f'LD-{account.pk:08d}',
            entry_date=disbursed_on, narration=f'Loan disbursement {account.account_no}', branch=application.member.branch,
            actor=request.user, debit_items=[('loan_receivable_account', account.principal_amount)], credit_items=[('cash_account', account.principal_amount)],
        )
        application.status = 'disbursed'
        record_audit(request.user, 'loan.disbursed', account, {'account_no': account.account_no, 'principal_amount': str(account.principal_amount)})
        application.save(update_fields=['status'])
        return Response(LoanAccountSerializer(account).data, status=status.HTTP_201_CREATED)

def create_source_reversal_journal(*, source_reference, voucher_no, narration, actor, branch):
    original = JournalEntry.objects.select_for_update().filter(source_reference=source_reference).first()
    if not original or original.status != 'posted':
        raise ValidationError({'accounting': 'The original posted operational journal was not found.'})
    if JournalEntry.objects.filter(reversal_of=original).exists():
        raise ValidationError({'accounting': 'The original journal has already been reversed.'})
    if original.created_by_id == actor.id or original.posted_by_id == actor.id:
        raise ValidationError('Maker-checker rule: the original transaction maker cannot reverse it.')
    lines = list(original.lines.select_related('account').all())
    if len(lines) < 2:
        raise ValidationError({'accounting': 'The original journal does not contain valid lines.'})
    reversal = JournalEntry.objects.create(
        branch=branch, voucher_no=voucher_no, source_reference=f'transaction_reversal:{source_reference}',
        reversal_of=original, entry_date=timezone.localdate(),
        narration=narration[:2000], status='posted', created_by=actor,
        posted_by=actor, posted_at=timezone.now(),
    )
    JournalLine.objects.bulk_create([
        JournalLine(entry=reversal, account=line.account, debit=line.credit, credit=line.debit,
                    description=f'Reversal: {line.description or original.voucher_no}'[:255])
        for line in lines
    ])
    return reversal


class LoanAccountViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LoanAccount.objects.select_related('application__member','application__product').prefetch_related('installments').order_by('-created_at')
    serializer_class = LoanAccountSerializer
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, 'application__member__branch_id')
    permission_classes = [SBPSPermission]
    search_fields = ['account_no','application__member__member_no','application__member__full_name']
    filterset_fields = ['status','application__member','application__member__branch']

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def collect(self, request, pk=None):
        loan = LoanAccount.objects.select_for_update().get(pk=self.get_object().pk)
        if loan.status != 'active': raise ValidationError('This loan account is not active.')
        serializer = RepaymentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if Repayment.objects.filter(receipt_no=data['receipt_no']).exists():
            raise ValidationError({'receipt_no': 'This receipt number has already been used.'})
        if data['received_on'] < loan.disbursed_on or data['received_on'] > timezone.localdate():
            raise ValidationError({'received_on': 'Collection date must be on or after disbursement and cannot be in the future.'})
        installments = list(Installment.objects.select_for_update().filter(loan=loan).exclude(status='paid').order_by('due_date','number'))
        outstanding = sum((item.outstanding for item in installments), Decimal('0.00'))
        if data['amount'] > outstanding:
            raise ValidationError({'amount':f"Payment exceeds outstanding balance {money(outstanding)}."})
        if data['payment_channel'] == 'cash':
            ensure_collection_sheet_open(request.user, loan.application.member.samity, data['received_on'])
        repayment = Repayment.objects.create(loan=loan, received_by=request.user, **data)
        remaining = data['amount']
        for item in installments:
            if remaining <= 0: break
            interest_part = min(remaining, item.interest_due - item.interest_paid)
            remaining -= interest_part
            principal_part = min(remaining, item.principal_due - item.principal_paid)
            remaining -= principal_part
            item.interest_paid += interest_part
            item.principal_paid += principal_part
            item.status = 'paid' if item.outstanding == 0 else 'partial'
            item.save(update_fields=['interest_paid','principal_paid','status'])
            if interest_part or principal_part:
                RepaymentAllocation.objects.create(repayment=repayment,installment=item,principal_amount=principal_part,interest_amount=interest_part)
        if not Installment.objects.filter(loan=loan).exclude(status='paid').exists():
            loan.status = 'closed'
            loan.save(update_fields=['status'])
        principal_paid = sum((a.principal_amount for a in repayment.allocations.all()), Decimal('0.00'))
        interest_paid = sum((a.interest_amount for a in repayment.allocations.all()), Decimal('0.00'))
        channel_account = {'cash':'cash_account', 'bank':'bank_account', 'bkash':'mobile_money_account', 'nagad':'mobile_money_account', 'other':'other_receipts_account'}[repayment.payment_channel]
        debit_items = [(channel_account, repayment.amount)]
        credit_items = []
        if principal_paid: credit_items.append(('loan_receivable_account', principal_paid))
        if interest_paid: credit_items.append(('loan_interest_income_account', interest_paid))
        post_operational_journal(
            source_reference=f'loan_repayment:{repayment.pk}', voucher_no=f'LR-{repayment.pk:08d}',
            entry_date=repayment.received_on, narration=f'Loan repayment {repayment.receipt_no}', branch=loan.application.member.branch,
            actor=request.user, debit_items=debit_items, credit_items=credit_items,
        )
        record_audit(request.user, 'loan.repayment_collected', repayment, {'amount': str(repayment.amount), 'loan_account': loan.account_no})
        return Response({'receipt_no':repayment.receipt_no,'loan_account':loan.account_no,'amount':repayment.amount,'received_on':repayment.received_on,'allocations':[{'installment':a.installment.number,'principal':a.principal_amount,'interest':a.interest_amount} for a in repayment.allocations.select_related('installment')]},status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reverse_repayment(self, request, pk=None):
        loan = LoanAccount.objects.select_for_update().select_related('application__member').get(pk=self.get_object().pk)
        repayment_id = request.data.get('repayment_id')
        reason = str(request.data.get('reason', '')).strip()
        if not repayment_id or not reason:
            raise ValidationError({'detail': 'repayment_id and a non-empty reason are required.'})
        repayment = get_object_or_404(Repayment.objects.select_for_update(), pk=repayment_id, loan=loan)
        if hasattr(repayment, 'transaction_reversal'):
            raise ValidationError('This repayment has already been reversed.')
        if repayment.received_by_id == request.user.id:
            raise ValidationError('Maker-checker rule: the original receipt creator cannot reverse it.')
        allocations = list(repayment.allocations.select_for_update().select_related('installment'))
        if not allocations:
            raise ValidationError('The repayment has no installment allocations to reverse.')
        for allocation in allocations:
            installment = Installment.objects.select_for_update().get(pk=allocation.installment_id)
            if installment.principal_paid < allocation.principal_amount or installment.interest_paid < allocation.interest_amount:
                raise ValidationError('The current installment balances no longer support reversing this receipt.')
            installment.principal_paid -= allocation.principal_amount
            installment.interest_paid -= allocation.interest_amount
            installment.status = 'paid' if installment.outstanding == 0 else ('partial' if installment.principal_paid or installment.interest_paid else 'pending')
            installment.save(update_fields=['principal_paid', 'interest_paid', 'status'])
        if loan.status == 'closed':
            loan.status = 'active'
            loan.save(update_fields=['status'])
        journal = create_source_reversal_journal(
            source_reference=f'loan_repayment:{repayment.pk}',
            voucher_no=f'TR-RP-{repayment.pk:08d}',
            narration=f'Reversal of loan receipt {repayment.receipt_no}: {reason}',
            actor=request.user, branch=loan.application.member.branch,
        )
        reversal = TransactionReversal.objects.create(
            repayment=repayment, reason=reason, reversed_by=request.user, reversal_journal=journal,
        )
        record_audit(request.user, 'loan.repayment_reversed', reversal, {
            'repayment_id': repayment.pk, 'receipt_no': repayment.receipt_no, 'reason': reason,
        })
        return Response({'reversed_receipt': repayment.receipt_no, 'reversal_journal': journal.voucher_no, 'loan_status': loan.status}, status=status.HTTP_201_CREATED)


from .models import SavingsProduct, SavingsAccount, SavingsTransaction, ChartOfAccount, JournalEntry
from .serializers import SavingsProductSerializer, SavingsAccountSerializer, SavingsPostingSerializer, ChartOfAccountSerializer, JournalEntrySerializer

class LoanAdvanceReceiptViewSet(viewsets.ModelViewSet):
    # These records are append-only: allow listing, retrieval and controlled creation/actions only.
    http_method_names = ['get', 'post', 'head', 'options']
    queryset = LoanAdvanceReceipt.objects.select_related('loan__application__member','received_by').prefetch_related('adjustments').order_by('-received_on','-created_at')
    serializer_class = LoanAdvanceReceiptSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['loan','received_on','payment_channel']
    search_fields = ['receipt_no','loan__account_no','loan__application__member__member_no']

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='loan__application__member__branch_id')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        loan = LoanAccount.objects.select_for_update().select_related('application__member').get(pk=data['loan'].pk)
        if loan.status != 'active':
            raise ValidationError({'loan':'Advance receipts require an active loan account.'})
        if LoanAdvanceReceipt.objects.filter(receipt_no=data['receipt_no']).exists():
            raise ValidationError({'receipt_no':'This receipt number has already been used.'})
        if data['payment_channel'] == 'cash':
            ensure_collection_sheet_open(request.user, loan.application.member.samity, data['received_on'])
        data.pop('loan', None)
        receipt = LoanAdvanceReceipt.objects.create(**data, loan=loan, received_by=request.user)
        channel_account = {'cash':'cash_account','bank':'bank_account','bkash':'mobile_money_account','nagad':'mobile_money_account','other':'other_receipts_account'}[receipt.payment_channel]
        post_operational_journal(
            source_reference=f'loan_advance_receipt:{receipt.pk}', voucher_no=f'LA-{receipt.pk:08d}',
            entry_date=receipt.received_on, narration=f'Loan advance receipt {receipt.receipt_no}',
            branch=loan.application.member.branch, actor=request.user,
            debit_items=[(channel_account, receipt.amount)],
            credit_items=[('loan_advance_liability_account', receipt.amount)],
        )
        record_audit(request.user, 'loan.advance_received', receipt, {'amount':str(receipt.amount),'loan_account':loan.account_no})
        return Response(self.get_serializer(receipt).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def apply(self, request, pk=None):
        receipt = LoanAdvanceReceipt.objects.select_for_update().select_related('loan__application__member').get(pk=self.get_object().pk)
        loan = LoanAccount.objects.select_for_update().get(pk=receipt.loan_id)
        data_serializer = LoanAdvanceApplySerializer(data=request.data)
        data_serializer.is_valid(raise_exception=True)
        data = data_serializer.validated_data
        adjusted_on = data['adjusted_on']
        if loan.status != 'active':
            raise ValidationError({'loan':'Advance cannot be applied to a closed loan.'})
        if adjusted_on < receipt.received_on or adjusted_on > timezone.localdate():
            raise ValidationError({'adjusted_on':'Adjustment date must be on/after receipt and cannot be in the future.'})
        available = receipt.amount - (receipt.adjustments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'))
        if data['amount'] > available:
            raise ValidationError({'amount':f'Adjustment exceeds unapplied advance balance {money(available)}.'})
        installments = list(Installment.objects.select_for_update().filter(
            loan=loan, due_date__gte=adjusted_on
        ).exclude(status='paid').order_by('due_date','number'))
        outstanding = sum((item.outstanding for item in installments), Decimal('0.00'))
        if data['amount'] > outstanding:
            raise ValidationError({'amount':f'Adjustment exceeds future installment balance {money(outstanding)}.'})
        remaining = data['amount']
        principal_total = Decimal('0.00')
        interest_total = Decimal('0.00')
        created = []
        for item in installments:
            if remaining <= 0: break
            interest_part = min(remaining, item.interest_due - item.interest_paid)
            remaining -= interest_part
            principal_part = min(remaining, item.principal_due - item.principal_paid)
            remaining -= principal_part
            if not interest_part and not principal_part: continue
            item.interest_paid += interest_part
            item.principal_paid += principal_part
            item.status = 'paid' if item.outstanding == 0 else 'partial'
            item.save(update_fields=['interest_paid','principal_paid','status'])
            amount = interest_part + principal_part
            adjustment = LoanAdvanceAdjustment.objects.create(
                receipt=receipt, installment=item, amount=amount,
                principal_amount=principal_part, interest_amount=interest_part,
                adjusted_on=adjusted_on, created_by=request.user,
            )
            created.append(adjustment)
            principal_total += principal_part
            interest_total += interest_part
        if remaining != 0:
            raise ValidationError('The advance could not be fully allocated. No changes were saved.')
        count = LoanAdvanceAdjustment.objects.filter(receipt=receipt).count()
        post_operational_journal(
            source_reference=f'loan_advance_apply:{receipt.pk}:{count}',
            voucher_no=f'LAA-{receipt.pk:06d}-{count:04d}',
            entry_date=adjusted_on, narration=f'Apply loan advance {receipt.receipt_no}',
            branch=loan.application.member.branch, actor=request.user,
            debit_items=[('loan_advance_liability_account', data['amount'])],
            credit_items=([('loan_receivable_account', principal_total)] if principal_total else []) + ([('loan_interest_income_account', interest_total)] if interest_total else []),
        )
        if not Installment.objects.filter(loan=loan).exclude(status='paid').exists():
            loan.status = 'closed'
            loan.save(update_fields=['status'])
        record_audit(request.user, 'loan.advance_applied', receipt, {
            'amount':str(data['amount']), 'adjusted_on':adjusted_on.isoformat(),
            'principal':str(principal_total), 'interest':str(interest_total),
            'adjustment_ids':[item.pk for item in created],
        })
        receipt.refresh_from_db()
        return Response({
            'receipt_no':receipt.receipt_no, 'applied_amount':data['amount'],
            'available_balance':receipt.available_balance,
            'principal_applied':principal_total, 'interest_applied':interest_total,
            'allocations':[{'installment':item.installment.number,'amount':item.amount,'principal':item.principal_amount,'interest':item.interest_amount} for item in created],
        }, status=status.HTTP_200_OK)


class LoanRebateViewSet(viewsets.ModelViewSet):
    # These records are append-only: allow listing, retrieval and controlled creation/actions only.
    http_method_names = ['get', 'post', 'head', 'options']
    queryset = LoanRebate.objects.select_related('loan__application__member','requested_by','approved_by').prefetch_related('allocations').order_by('-requested_at')
    serializer_class = LoanRebateSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['loan','status','effective_on']
    search_fields = ['reference','loan__account_no','loan__application__member__member_no']

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='loan__application__member__branch_id')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        form = LoanRebateCreateSerializer(data=request.data, context={'request':request})
        form.is_valid(raise_exception=True)
        data = form.validated_data
        loan = LoanAccount.objects.select_for_update().select_related('application__member').get(pk=data['loan'].pk)
        if LoanRebate.objects.filter(reference=data['reference']).exists():
            raise ValidationError({'reference':'This adjustment reference is already used.'})
        pending = LoanRebate.objects.filter(loan=loan, status='pending').exists()
        if pending: raise ValidationError({'loan':'Resolve the existing pending rebate request before creating another.'})
        rebate = LoanRebate.objects.create(
            loan=loan, reference=data['reference'], amount=data['amount'], reason=data['reason'],
            effective_on=data['effective_on'], requested_by=request.user,
        )
        record_audit(request.user, 'loan.rebate_requested', rebate, {'amount':str(rebate.amount),'reason':rebate.reason})
        return Response(self.get_serializer(rebate).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        rebate = LoanRebate.objects.select_for_update().select_related('loan__application__member').get(pk=self.get_object().pk)
        if rebate.status != 'pending': raise ValidationError('Only pending rebate requests can be approved.')
        if rebate.requested_by_id == request.user.id: raise ValidationError('The requester cannot approve their own rebate.')
        loan = LoanAccount.objects.select_for_update().get(pk=rebate.loan_id)
        installments = list(Installment.objects.select_for_update().filter(loan=loan).exclude(status='paid').order_by('due_date','number'))
        available = sum((row.interest_due - row.interest_paid for row in installments), Decimal('0.00'))
        if rebate.amount > available:
            raise ValidationError({'amount':f'Rebate exceeds unpaid scheduled interest {money(available)}.'})
        remaining = rebate.amount
        for row in installments:
            if remaining <= 0: break
            waived = min(remaining, row.interest_due - row.interest_paid)
            if waived <= 0: continue
            row.interest_due -= waived
            row.status = 'paid' if row.outstanding == 0 else ('partial' if row.principal_paid or row.interest_paid else 'pending')
            row.save(update_fields=['interest_due','status'])
            LoanRebateAllocation.objects.create(rebate=rebate, installment=row, amount=waived)
            remaining -= waived
        if remaining:
            raise ValidationError('Rebate allocation failed; no changes were saved.')
        rebate.status='approved'; rebate.approved_by=request.user; rebate.approved_at=timezone.now()
        rebate.save(update_fields=['status','approved_by','approved_at'])
        if not Installment.objects.filter(loan=loan).exclude(status='paid').exists():
            loan.status='closed'; loan.save(update_fields=['status'])
        record_audit(request.user, 'loan.rebate_approved', rebate, {'amount':str(rebate.amount),'allocations':[{'installment_id':row.installment_id,'amount':str(row.amount)} for row in rebate.allocations.all()]})
        return Response(self.get_serializer(rebate).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        rebate=LoanRebate.objects.select_for_update().get(pk=self.get_object().pk)
        if rebate.status!='pending': raise ValidationError('Only pending rebate requests can be rejected.')
        if rebate.requested_by_id==request.user.id: raise ValidationError('The requester cannot reject their own rebate.')
        reason=str(request.data.get('reason','')).strip()
        if not reason: raise ValidationError({'reason':'A rejection reason is required.'})
        rebate.status='rejected'; rebate.rejected_by=request.user; rebate.rejected_at=timezone.now(); rebate.rejection_reason=reason[:2000]
        rebate.save(update_fields=['status','rejected_by','rejected_at','rejection_reason'])
        record_audit(request.user,'loan.rebate_rejected',rebate,{'reason':rebate.rejection_reason})
        return Response(self.get_serializer(rebate).data)


class LoanWriteOffViewSet(viewsets.ModelViewSet):
    # These records are append-only: allow listing, retrieval and controlled creation/actions only.
    http_method_names = ['get', 'post', 'head', 'options']
    queryset = LoanWriteOff.objects.select_related('loan__application__member','requested_by','approved_by','journal_entry').prefetch_related('allocations').order_by('-requested_at')
    serializer_class = LoanWriteOffSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['loan','status','effective_on']
    search_fields = ['reference','loan__account_no','loan__application__member__member_no']

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='loan__application__member__branch_id')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        form=LoanWriteOffCreateSerializer(data=request.data,context={'request':request})
        form.is_valid(raise_exception=True)
        data=form.validated_data
        loan=LoanAccount.objects.select_for_update().select_related('application__member').get(pk=data['loan'].pk)
        if LoanWriteOff.objects.filter(reference=data['reference']).exists(): raise ValidationError({'reference':'This write-off reference is already used.'})
        if LoanWriteOff.objects.filter(loan=loan,status='pending').exists(): raise ValidationError({'loan':'Resolve the existing pending write-off request first.'})
        writeoff=LoanWriteOff.objects.create(
            loan=loan,reference=data['reference'],principal_amount=data['principal_amount'],
            reason=data['reason'],effective_on=data['effective_on'],requested_by=request.user,
        )
        record_audit(request.user,'loan.writeoff_requested',writeoff,{'principal_amount':str(writeoff.principal_amount),'reason':writeoff.reason})
        return Response(self.get_serializer(writeoff).data,status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        writeoff=LoanWriteOff.objects.select_for_update().select_related('loan__application__member').get(pk=self.get_object().pk)
        if writeoff.status!='pending': raise ValidationError('Only pending write-off requests can be approved.')
        if writeoff.requested_by_id==request.user.id: raise ValidationError('The requester cannot approve their own write-off.')
        loan=LoanAccount.objects.select_for_update().get(pk=writeoff.loan_id)
        installments=list(Installment.objects.select_for_update().filter(loan=loan).exclude(status='paid').order_by('due_date','number'))
        available=sum((row.principal_due-row.principal_paid for row in installments),Decimal('0.00'))
        if writeoff.principal_amount>available:
            raise ValidationError({'principal_amount':f'Write-off exceeds outstanding principal {money(available)}.'})
        remaining=writeoff.principal_amount
        for row in installments:
            if remaining<=0: break
            waived=min(remaining,row.principal_due-row.principal_paid)
            if waived<=0: continue
            row.principal_due-=waived
            row.status='paid' if row.outstanding==0 else ('partial' if row.principal_paid or row.interest_paid else 'pending')
            row.save(update_fields=['principal_due','status'])
            LoanWriteOffAllocation.objects.create(writeoff=writeoff,installment=row,principal_amount=waived)
            remaining-=waived
        if remaining: raise ValidationError('Write-off allocation failed; no changes were saved.')
        journal=post_operational_journal(
            source_reference=f'loan_writeoff:{writeoff.pk}',voucher_no=f'LWO-{writeoff.pk:08d}',
            entry_date=writeoff.effective_on,narration=f'Loan principal write-off {writeoff.reference}',
            branch=loan.application.member.branch,actor=request.user,
            debit_items=[('loan_writeoff_expense_account',writeoff.principal_amount)],
            credit_items=[('loan_receivable_account',writeoff.principal_amount)],
        )
        writeoff.status='approved'; writeoff.approved_by=request.user; writeoff.approved_at=timezone.now(); writeoff.journal_entry=journal
        writeoff.save(update_fields=['status','approved_by','approved_at','journal_entry'])
        if not Installment.objects.filter(loan=loan).exclude(status='paid').exists():
            loan.status='closed'; loan.save(update_fields=['status'])
        record_audit(request.user,'loan.writeoff_approved',writeoff,{'principal_amount':str(writeoff.principal_amount),'journal_entry':journal.voucher_no,'allocations':[{'installment_id':row.installment_id,'principal_amount':str(row.principal_amount)} for row in writeoff.allocations.all()]})
        return Response(self.get_serializer(writeoff).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        writeoff=LoanWriteOff.objects.select_for_update().get(pk=self.get_object().pk)
        if writeoff.status!='pending': raise ValidationError('Only pending write-off requests can be rejected.')
        if writeoff.requested_by_id==request.user.id: raise ValidationError('The requester cannot reject their own write-off.')
        reason=str(request.data.get('reason','')).strip()
        if not reason: raise ValidationError({'reason':'A rejection reason is required.'})
        writeoff.status='rejected'; writeoff.rejected_by=request.user; writeoff.rejected_at=timezone.now(); writeoff.rejection_reason=reason[:2000]
        writeoff.save(update_fields=['status','rejected_by','rejected_at','rejection_reason'])
        record_audit(request.user,'loan.writeoff_rejected',writeoff,{'reason':writeoff.rejection_reason})
        return Response(self.get_serializer(writeoff).data)


class SavingsProductViewSet(viewsets.ModelViewSet):
    queryset = SavingsProduct.objects.order_by('name')
    serializer_class = SavingsProductSerializer
    permission_classes = [SBPSPermission]
    search_fields = ['code','name']
    filterset_fields = ['is_active','is_withdrawable']

class SavingsAccountViewSet(viewsets.ModelViewSet):
    queryset = SavingsAccount.objects.select_related('member','product').prefetch_related('transactions').order_by('account_no')
    serializer_class = SavingsAccountSerializer
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, 'member__branch_id')
    permission_classes = [SBPSPermission]
    search_fields = ['account_no','member__member_no','member__full_name']
    filterset_fields = ['status','member','product']

    def perform_create(self, serializer):
        member = serializer.validated_data['member']
        product = serializer.validated_data['product']
        if member.status != 'active':
            raise ValidationError('Only active members can open savings accounts.')
        if not product.is_active:
            raise ValidationError('This savings product is inactive.')
        serializer.save()

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def transact(self, request, pk=None):
        account = SavingsAccount.objects.select_for_update().select_related('product').get(pk=self.get_object().pk)
        if account.status != 'active':
            raise ValidationError('This savings account is not active.')
        data_serializer = SavingsPostingSerializer(data=request.data)
        data_serializer.is_valid(raise_exception=True)
        data = data_serializer.validated_data
        if SavingsTransaction.objects.filter(transaction_no=data['transaction_no']).exists():
            raise ValidationError({'transaction_no': 'This transaction number has already been used.'})
        if data['transaction_date'] < account.opened_on or data['transaction_date'] > timezone.localdate():
            raise ValidationError({'transaction_date': 'Transaction date must be on or after account opening and cannot be in the future.'})
        if data['transaction_type'] == 'withdrawal':
            if not account.product.is_withdrawable:
                raise ValidationError('Withdrawals are not allowed for this savings product.')
            if data['amount'] > account.balance:
                raise ValidationError({'amount':f'Insufficient savings balance. Available: {account.balance}.'})
            if account.balance - data['amount'] < account.product.minimum_balance:
                raise ValidationError({'amount':f'Withdrawal would breach the minimum balance of {account.product.minimum_balance}.'})
        if data['transaction_type'] == 'deposit' and data['channel'] == 'cash':
            ensure_collection_sheet_open(request.user, account.member.samity, data['transaction_date'])
        txn = SavingsTransaction.objects.create(account=account, received_by=request.user, **data)
        channel_account = {'cash':'cash_account', 'bank':'bank_account', 'bkash':'mobile_money_account', 'nagad':'mobile_money_account', 'other':'other_receipts_account'}[txn.channel]
        if txn.transaction_type == 'deposit':
            debit_items, credit_items = [(channel_account, txn.amount)], [('member_savings_liability_account', txn.amount)]
        else:
            debit_items, credit_items = [('member_savings_liability_account', txn.amount)], [(channel_account, txn.amount)]
        post_operational_journal(
            source_reference=f'savings_transaction:{txn.pk}', voucher_no=f'SV-{txn.pk:08d}',
            entry_date=txn.transaction_date, narration=f'Savings {txn.transaction_type} {txn.transaction_no}',
            branch=account.member.branch, actor=request.user, debit_items=debit_items, credit_items=credit_items,
        )
        record_audit(request.user, 'savings.transaction_created', txn, {'transaction_type': txn.transaction_type, 'amount': str(txn.amount)})
        return Response({'transaction_no':txn.transaction_no,'account_no':account.account_no,'transaction_type':txn.transaction_type,'amount':txn.amount,'balance':account.balance,'transaction_date':txn.transaction_date},status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reverse_transaction(self, request, pk=None):
        account = SavingsAccount.objects.select_for_update().select_related('member', 'product').get(pk=self.get_object().pk)
        transaction_id = request.data.get('transaction_id')
        reason = str(request.data.get('reason', '')).strip()
        if not transaction_id or not reason:
            raise ValidationError({'detail': 'transaction_id and a non-empty reason are required.'})
        original = get_object_or_404(SavingsTransaction.objects.select_for_update(), pk=transaction_id, account=account)
        if hasattr(original, 'transaction_reversal'):
            raise ValidationError('This savings transaction has already been reversed.')
        if original.received_by_id == request.user.id:
            raise ValidationError('Maker-checker rule: the original transaction creator cannot reverse it.')
        if account.status != 'active':
            raise ValidationError('Only active savings accounts can be corrected.')
        reverse_type = 'withdrawal' if original.transaction_type == 'deposit' else 'deposit'
        current_balance = account.balance
        if reverse_type == 'withdrawal':
            if current_balance < original.amount or current_balance - original.amount < account.product.minimum_balance:
                raise ValidationError({'balance': 'This reversal would overdraw the savings account or breach its minimum balance.'})
        reversal_txn = SavingsTransaction.objects.create(
            account=account, transaction_no=f'REV-SV-{original.pk:08d}',
            transaction_type=reverse_type, amount=original.amount,
            transaction_date=timezone.localdate(), channel=original.channel,
            reference=f'Reversal of {original.transaction_no}', received_by=request.user,
        )
        journal = create_source_reversal_journal(
            source_reference=f'savings_transaction:{original.pk}',
            voucher_no=f'TR-SV-{original.pk:08d}',
            narration=f'Reversal of savings transaction {original.transaction_no}: {reason}',
            actor=request.user, branch=account.member.branch,
        )
        reversal = TransactionReversal.objects.create(
            savings_transaction=original, reason=reason, reversed_by=request.user, reversal_journal=journal,
        )
        record_audit(request.user, 'savings.transaction_reversed', reversal, {
            'transaction_id': original.pk, 'transaction_no': original.transaction_no,
            'reversal_transaction_no': reversal_txn.transaction_no, 'reason': reason,
        })
        return Response({
            'reversed_transaction': original.transaction_no,
            'reversal_transaction': reversal_txn.transaction_no,
            'reversal_journal': journal.voucher_no, 'balance': account.balance,
        }, status=status.HTTP_201_CREATED)

class SavingsSchemeViewSet(viewsets.ModelViewSet):
    queryset=SavingsScheme.objects.select_related('account__member','account__product','created_by').order_by('-start_date')
    serializer_class=SavingsSchemeSerializer
    permission_classes=[SBPSPermission]
    http_method_names=['get','post','head','options']
    filterset_fields=['status','frequency','account']
    search_fields=['account__account_no','account__member__member_no','account__member__full_name']
    def get_queryset(self): return scope_queryset(super().get_queryset(),self.request.user,'account__member__branch_id')
    def perform_create(self,serializer):
        obj=serializer.save()
        record_audit(self.request.user,'savings.scheme_created',obj,{'account_no':obj.account.account_no,'maturity_date':obj.maturity_date.isoformat(),'rate':str(obj.annual_interest_rate)})
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def quote(self,request,pk=None):
        scheme=SavingsScheme.objects.select_for_update().select_related('account__member').get(pk=self.get_object().pk)
        if scheme.status!='active': raise ValidationError('Only active schemes can be quoted.')
        try: quote_date=date.fromisoformat(request.data.get('quote_date') or timezone.localdate().isoformat())
        except (TypeError,ValueError): raise ValidationError({'quote_date':'Use YYYY-MM-DD.'})
        if quote_date<scheme.maturity_date: raise ValidationError({'quote_date':f'The scheme matures on {scheme.maturity_date}.'})
        if quote_date>timezone.localdate(): raise ValidationError({'quote_date':'Quote date cannot be in the future.'})
        if hasattr(scheme,'maturity_quote'): raise ValidationError('A maturity quote already exists for this scheme.')
        txns=SavingsTransaction.objects.filter(account=scheme.account,transaction_date__gte=scheme.start_date,transaction_date__lte=quote_date).exclude(transaction_type='interest').order_by('transaction_date','pk')
        balance=Decimal('0.00'); weighted=Decimal('0.00'); cursor=scheme.start_date
        for txn in txns:
            weighted+=balance*Decimal((txn.transaction_date-cursor).days)
            balance+=txn.amount if txn.transaction_type=='deposit' else -txn.amount
            if balance<0: raise ValidationError('Transaction history results in a negative principal balance.')
            cursor=txn.transaction_date
        weighted+=balance*Decimal((quote_date-cursor).days)
        principal=balance.quantize(Decimal('0.01'))
        interest=(weighted*scheme.annual_interest_rate/Decimal('100')/Decimal('365')).quantize(Decimal('0.01'))
        if principal<=0: raise ValidationError('No positive principal contributions are available.')
        quote=SavingsMaturityQuote.objects.create(scheme=scheme,quote_date=quote_date,principal_amount=principal,accrued_interest=interest,maturity_amount=principal+interest,created_by=request.user)
        record_audit(request.user,'savings.maturity_quoted',quote,{'principal':str(principal),'interest':str(interest),'maturity_amount':str(quote.maturity_amount)})
        return Response(SavingsMaturityQuoteSerializer(quote).data,status=status.HTTP_201_CREATED)


class SavingsMaturityQuoteViewSet(viewsets.ReadOnlyModelViewSet):
    queryset=SavingsMaturityQuote.objects.select_related('scheme__account__member','created_by','approved_by','paid_by').order_by('-quote_date')
    serializer_class=SavingsMaturityQuoteSerializer
    permission_classes=[SBPSPermission]
    filterset_fields=['status','quote_date','scheme']
    def get_queryset(self): return scope_queryset(super().get_queryset(),self.request.user,'scheme__account__member__branch_id')
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def approve(self,request,pk=None):
        quote=SavingsMaturityQuote.objects.select_for_update().get(pk=self.get_object().pk)
        if quote.status!='pending': raise ValidationError('Only pending quotes can be approved.')
        if quote.created_by_id==request.user.id: raise ValidationError('Quote creator cannot approve their own quote.')
        quote.status='approved'; quote.approved_by=request.user; quote.approved_at=timezone.now()
        quote.save(update_fields=['status','approved_by','approved_at'])
        record_audit(request.user,'savings.maturity_approved',quote,{'amount':str(quote.maturity_amount)})
        return Response(self.get_serializer(quote).data)
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def pay(self,request,pk=None):
        quote=SavingsMaturityQuote.objects.select_for_update().select_related('scheme__account__member').get(pk=self.get_object().pk)
        if quote.status!='approved': raise ValidationError('Only approved quotes can be paid.')
        if request.user.id in (quote.created_by_id,quote.approved_by_id): raise ValidationError('Quote creator and approver cannot record payout.')
        channel=request.data.get('channel','bank')
        channels={'cash':'cash_account','bank':'bank_account','bkash':'mobile_money_account','nagad':'mobile_money_account','other':'other_receipts_account'}
        if channel not in channels: raise ValidationError({'channel':'Select a valid payout channel.'})
        account=SavingsAccount.objects.select_for_update().get(pk=quote.scheme.account_id)
        if account.status!='active' or account.balance!=quote.principal_amount: raise ValidationError('Savings balance changed after quotation or account is inactive. Reconcile and create a fresh quote.')
        interest_txn=None
        if quote.accrued_interest>0:
            interest_txn=SavingsTransaction.objects.create(account=account,transaction_no=f'DPS-INT-{quote.pk:08d}',transaction_type='interest',amount=quote.accrued_interest,transaction_date=quote.quote_date,channel=channel,reference=f'Maturity interest quote {quote.pk}',received_by=request.user)
            post_operational_journal(source_reference=f'savings_maturity_interest:{quote.pk}',voucher_no=f'DPSI-{quote.pk:08d}',entry_date=quote.quote_date,narration=f'DPS maturity interest {account.account_no}',branch=account.member.branch,actor=request.user,debit_items=[('savings_interest_expense_account',quote.accrued_interest)],credit_items=[('member_savings_liability_account',quote.accrued_interest)])
        payout=SavingsTransaction.objects.create(account=account,transaction_no=f'DPS-PAY-{quote.pk:08d}',transaction_type='withdrawal',amount=quote.maturity_amount,transaction_date=quote.quote_date,channel=channel,reference=f'DPS maturity payout quote {quote.pk}',received_by=request.user)
        post_operational_journal(source_reference=f'savings_maturity_payout:{quote.pk}',voucher_no=f'DPSP-{quote.pk:08d}',entry_date=quote.quote_date,narration=f'DPS maturity payout {account.account_no}',branch=account.member.branch,actor=request.user,debit_items=[('member_savings_liability_account',quote.maturity_amount)],credit_items=[(channels[channel],quote.maturity_amount)])
        quote.status='paid'; quote.paid_by=request.user; quote.paid_at=timezone.now(); quote.interest_transaction=interest_txn; quote.payout_transaction=payout
        quote.save(update_fields=['status','paid_by','paid_at','interest_transaction','payout_transaction'])
        quote.scheme.status='matured'; quote.scheme.save(update_fields=['status'])
        record_audit(request.user,'savings.maturity_paid',quote,{'principal':str(quote.principal_amount),'interest':str(quote.accrued_interest),'payout':str(quote.maturity_amount),'channel':channel})
        return Response(self.get_serializer(quote).data,status=status.HTTP_201_CREATED)


class ChartOfAccountViewSet(viewsets.ModelViewSet):
    queryset = ChartOfAccount.objects.select_related('parent').order_by('code')
    serializer_class = ChartOfAccountSerializer
    permission_classes = [SBPSPermission]
    search_fields = ['code','name']
    filterset_fields = ['account_type','is_active','is_control_account']

class JournalEntryViewSet(viewsets.ModelViewSet):
    queryset = JournalEntry.objects.prefetch_related('lines__account').select_related('created_by','posted_by','branch').order_by('-entry_date','-created_at')

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='branch')
    serializer_class = JournalEntrySerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['status','entry_date']
    search_fields = ['voucher_no','narration']

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def post(self, request, pk=None):
        entry = JournalEntry.objects.select_for_update().get(pk=self.get_object().pk)
        if entry.status != 'draft':
            raise ValidationError('Only draft journal entries can be posted.')
        lines = list(entry.lines.select_related('account').all())
        if len(lines) < 2:
            raise ValidationError('A journal entry requires at least two lines.')
        debit_total = sum((line.debit for line in lines), Decimal('0.00'))
        credit_total = sum((line.credit for line in lines), Decimal('0.00'))
        if debit_total <= 0 or debit_total != credit_total:
            raise ValidationError({'totals':f'Journal is not balanced. Debit {debit_total}; credit {credit_total}.'})
        if any(not line.account.is_active for line in lines):
            raise ValidationError('Inactive chart-of-account codes cannot be posted.')
        if entry.created_by_id == request.user.id:
            raise ValidationError('Maker-checker rule: the journal creator cannot post their own entry.')
        entry.status = 'posted'
        entry.posted_by = request.user
        entry.posted_at = timezone.now()
        entry.save(update_fields=['status','posted_by','posted_at'])
        record_audit(request.user, 'journal_entry.posted', entry, {'voucher_no': entry.voucher_no})
        return Response(self.get_serializer(entry).data)


    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reverse(self, request, pk=None):
        original = JournalEntry.objects.select_for_update().get(pk=self.get_object().pk)
        if original.status != 'posted':
            raise ValidationError('Only posted journal entries can be reversed.')
        if original.reversal_of_id:
            raise ValidationError('A reversal journal cannot itself be reversed. Create a separately reviewed correction if required.')
        if JournalEntry.objects.filter(reversal_of=original).exists():
            raise ValidationError('This journal entry has already been reversed.')
        if original.created_by_id == request.user.id or original.posted_by_id == request.user.id:
            raise ValidationError('Maker-checker rule: the original creator or poster cannot reverse this journal.')
        original_lines = list(original.lines.select_related('account').all())
        if len(original_lines) < 2:
            raise ValidationError('The original journal has no valid lines to reverse.')
        reversal = JournalEntry.objects.create(
            branch=original.branch,
            voucher_no=f'RV-{original.pk:08d}',
            source_reference=f'journal_reversal:{original.pk}',
            reversal_of=original,
            entry_date=timezone.localdate(),
            narration=f'Reversal of {original.voucher_no}: {original.narration}'[:2000],
            status='posted',
            created_by=request.user,
            posted_by=request.user,
            posted_at=timezone.now(),
        )
        JournalLine.objects.bulk_create([
            JournalLine(
                entry=reversal,
                account=line.account,
                debit=line.credit,
                credit=line.debit,
                description=f'Reversal: {line.description or original.voucher_no}'[:255],
            )
            for line in original_lines
        ])
        record_audit(request.user, 'journal_entry.reversed', reversal, {
            'original_journal_id': original.pk,
            'original_voucher_no': original.voucher_no,
        })
        return Response(self.get_serializer(reversal).data, status=status.HTTP_201_CREATED)



# Financial reports are based only on posted double-entry journal lines.
from django.db.models import Sum, Q
from django.utils.dateparse import parse_date
from .models import ChartOfAccount, JournalEntry, JournalLine, TellerClose, StaffProfile, SavingsAccount

def report_dates(request):
    date_from = parse_date(request.query_params.get('date_from','1900-01-01'))
    date_to = parse_date(request.query_params.get('date_to',timezone.localdate().isoformat()))
    if not date_from or not date_to or date_from > date_to:
        raise ValidationError({'date_range':'Provide valid date_from and date_to (YYYY-MM-DD), with date_from not after date_to.'})
    return date_from, date_to

def report_branch_id(request):
    user = request.user
    if user.is_superuser:
        requested = request.query_params.get('branch_id')
        return requested or None
    profile = getattr(user, 'staffprofile', None)
    if not profile or not profile.is_active or profile.employment_status != 'active':
        raise ValidationError({'branch_id': 'An active staff profile is required.'})
    if profile.branch_id:
        requested = request.query_params.get('branch_id')
        if requested and str(profile.branch_id) != str(requested):
            raise ValidationError({'branch_id': 'You can only report on your assigned branch.'})
        return profile.branch_id
    requested = request.query_params.get('branch_id')
    if requested:
        return requested
    return None

def posted_lines(date_from, date_to, branch_id=None):
    qs = JournalLine.objects.filter(entry__status='posted',entry__entry_date__gte=date_from,entry__entry_date__lte=date_to)
    if branch_id is not None:
        qs = qs.filter(entry__branch_id=branch_id)
    return qs.select_related('entry','account')

class TrialBalanceReportView(APIView):
    permission_classes = [SBPSPermission]
    def get(self, request):
        date_from,date_to=report_dates(request)
        branch_id=report_branch_id(request)
        accounts=ChartOfAccount.objects.filter(is_active=True).order_by('code')
        cumulative_lines=JournalLine.objects.filter(entry__status='posted',entry__entry_date__lte=date_to)
        if branch_id is not None: cumulative_lines=cumulative_lines.filter(entry__branch_id=branch_id)
        rows=[]
        total_debit=Decimal('0.00'); total_credit=Decimal('0.00')
        for account in accounts:
            totals=cumulative_lines.filter(account=account).aggregate(debit=Sum('debit'),credit=Sum('credit'))
            debit=totals['debit'] or Decimal('0.00'); credit=totals['credit'] or Decimal('0.00')
            balance=debit-credit
            rows.append({'code':account.code,'account':account.name,'type':account.account_type,'debit_balance':max(balance,Decimal('0.00')),'credit_balance':max(-balance,Decimal('0.00'))})
            total_debit += max(balance,Decimal('0.00')); total_credit += max(-balance,Decimal('0.00'))
        return Response({'basis':'cumulative_posted_journal_entries_through_date_to','branch_id':branch_id,'as_of':date_to,'accounts':rows,'total_debit':total_debit,'total_credit':total_credit,'balanced':total_debit==total_credit})

class IncomeExpenditureReportView(APIView):
    permission_classes = [SBPSPermission]
    def get(self,request):
        date_from,date_to=report_dates(request)
        branch_id=report_branch_id(request)
        rows=[]
        income=Decimal('0.00'); expense=Decimal('0.00')
        for account in ChartOfAccount.objects.filter(is_active=True,account_type__in=['income','expense']).order_by('code'):
            totals=posted_lines(date_from,date_to,branch_id).filter(account=account).aggregate(debit=Sum('debit'),credit=Sum('credit'))
            amount=(totals['credit'] or Decimal('0.00'))-(totals['debit'] or Decimal('0.00')) if account.account_type=='income' else (totals['debit'] or Decimal('0.00'))-(totals['credit'] or Decimal('0.00'))
            if account.account_type=='income': income += amount
            else: expense += amount
            rows.append({'code':account.code,'account':account.name,'type':account.account_type,'amount':amount})
        return Response({'basis':'posted_journal_entries_only','branch_id':branch_id,'date_from':date_from,'date_to':date_to,'accounts':rows,'total_income':income,'total_expenditure':expense,'surplus_or_deficit':income-expense})

class BalanceSheetReportView(APIView):
    permission_classes = [SBPSPermission]
    def get(self,request):
        date_from,date_to=report_dates(request)
        branch_id=report_branch_id(request)
        rows=[]; assets=Decimal('0.00'); liabilities=Decimal('0.00'); equity=Decimal('0.00'); income=Decimal('0.00'); expense=Decimal('0.00')
        cumulative_lines=JournalLine.objects.filter(entry__status='posted',entry__entry_date__lte=date_to)
        if branch_id is not None: cumulative_lines=cumulative_lines.filter(entry__branch_id=branch_id)
        for account in ChartOfAccount.objects.filter(is_active=True).order_by('code'):
            totals=cumulative_lines.filter(account=account).aggregate(debit=Sum('debit'),credit=Sum('credit'))
            debit=totals['debit'] or Decimal('0.00'); credit=totals['credit'] or Decimal('0.00')
            if account.account_type=='asset': balance=debit-credit; assets += balance
            elif account.account_type=='liability': balance=credit-debit; liabilities += balance
            elif account.account_type=='equity': balance=credit-debit; equity += balance
            elif account.account_type=='income': balance=credit-debit; income += balance
            else: balance=debit-credit; expense += balance
            rows.append({'code':account.code,'account':account.name,'type':account.account_type,'balance':balance})
        current_surplus=income-expense
        return Response({'basis':'cumulative_posted_journal_entries_through_as_of_date','branch_id':branch_id,'as_of':date_to,'accounts':rows,'total_assets':assets,'total_liabilities':liabilities,'total_equity':equity,'current_period_surplus':current_surplus,'total_liabilities_and_equity':liabilities+equity+current_surplus,'balanced':assets==liabilities+equity+current_surplus})

class AccountLedgerReportView(APIView):
    permission_classes = [SBPSPermission]
    def get(self,request):
        date_from,date_to=report_dates(request)
        branch_id=report_branch_id(request)
        account_id=request.query_params.get('account_id')
        if not account_id: raise ValidationError({'account_id':'This query parameter is required.'})
        try: account=ChartOfAccount.objects.get(pk=account_id)
        except (ChartOfAccount.DoesNotExist,ValueError): raise ValidationError({'account_id':'Unknown chart-of-account ID.'})
        lines=posted_lines(date_from,date_to,branch_id).filter(account=account).order_by('entry__entry_date','entry_id','id')
        running=Decimal('0.00'); rows=[]
        for line in lines:
            running += line.debit-line.credit
            rows.append({'date':line.entry.entry_date,'voucher_no':line.entry.voucher_no,'narration':line.entry.narration,'description':line.description,'debit':line.debit,'credit':line.credit,'running_debit_less_credit':running})
        return Response({'basis':'posted_journal_entries_only','branch_id':branch_id,'account':{'id':account.id,'code':account.code,'name':account.name,'type':account.account_type},'date_from':date_from,'date_to':date_to,'entries':rows,'period_debit':sum((x['debit'] for x in rows),Decimal('0.00')),'period_credit':sum((x['credit'] for x in rows),Decimal('0.00')),'closing_debit_less_credit':running})

class CashbookReportView(AccountLedgerReportView):
    """Cashbook view for a selected cash/bank ledger account; account classification is configured in the COA."""
    def get(self,request):
        response=super().get(request)
        data=response.data
        data['report']='cashbook_or_bankbook'
        data['note']='Select the cash or bank chart-of-account ID. This report shows posted journal movements only.'
        return response


class TellerCloseViewSet(viewsets.ModelViewSet):
    """Immutable daily cash close with system-calculated expected cash and variance."""
    queryset = TellerClose.objects.select_related('branch', 'cash_account', 'closed_by').order_by('-business_date', '-closed_at')
    serializer_class = TellerCloseSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'head', 'options']
    filterset_fields = ['branch', 'business_date', 'cash_account']

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='branch')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        branch = serializer.validated_data['branch']
        business_date = serializer.validated_data['business_date']
        cash_account = serializer.validated_data['cash_account']
        Branch.objects.select_for_update().get(pk=branch.pk)
        if business_date > timezone.localdate():
            raise ValidationError({'business_date': 'A teller close cannot be recorded for a future date.'})
        if not AccountingSettings.objects.filter(pk=1, cash_account=cash_account).exists():
            raise ValidationError({'cash_account': 'Daily teller close must use the cash account configured in Accounting Settings.'})
        if TellerClose.objects.filter(branch=branch, cash_account=cash_account, business_date__gt=business_date).exists():
            raise ValidationError({'business_date': 'A later close already exists. Close dates must be entered in chronological order.'})

        previous = TellerClose.objects.filter(
            branch=branch, cash_account=cash_account, business_date__lt=business_date
        ).order_by('-business_date').first()
        opening = serializer.validated_data['opening_balance']
        if previous and opening != previous.counted_balance:
            raise ValidationError({
                'opening_balance': f'Opening cash must match the previous close ({previous.counted_balance}) dated {previous.business_date}.'
            })

        movement_start = previous.business_date + timedelta(days=1) if previous else business_date
        movement = JournalLine.objects.filter(
            entry__branch=branch,
            entry__status='posted',
            entry__entry_date__gte=movement_start,
            entry__entry_date__lte=business_date,
            account=cash_account,
        ).aggregate(debits=Sum('debit'), credits=Sum('credit'))
        debits = movement['debits'] or Decimal('0.00')
        credits = movement['credits'] or Decimal('0.00')
        expected = opening + debits - credits
        counted = serializer.validated_data['counted_balance']
        close = serializer.save(
            expected_balance=expected,
            variance=counted - expected,
            status='closed',
            closed_by=request.user,
        )
        record_audit(request.user, 'teller_close.completed', close, {
            'branch_id': branch.pk,
            'business_date': str(business_date),
            'cash_account_id': cash_account.pk,
            'expected_balance': str(expected),
            'counted_balance': str(counted),
            'variance': str(counted - expected),
        })
        return Response(self.get_serializer(close).data, status=status.HTTP_201_CREATED)


class BankStatementLineViewSet(viewsets.ModelViewSet):
    """Branch-scoped bank statement import and exact one-to-one GL matching."""
    queryset = BankStatementLine.objects.select_related(
        'branch', 'bank_account', 'matched_journal_line__entry', 'matched_by', 'created_by'
    ).order_by('-transaction_date', '-created_at')
    serializer_class = BankStatementLineSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'head', 'options']
    filterset_fields = ['branch', 'bank_account', 'transaction_date']

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='branch')

    def perform_create(self, serializer):
        line = serializer.save(created_by=self.request.user)
        record_audit(self.request.user, 'bank_statement_line.imported', line, {
            'branch_id': line.branch_id, 'bank_account_id': line.bank_account_id,
            'transaction_date': str(line.transaction_date), 'amount': str(line.amount),
        })

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def match(self, request, pk=None):
        statement = BankStatementLine.objects.select_for_update().get(pk=self.get_object().pk)
        if statement.matched_journal_line_id:
            raise ValidationError('This bank statement line is already matched.')
        try:
            journal_line_id = int(request.data.get('journal_line_id'))
        except (TypeError, ValueError):
            raise ValidationError({'journal_line_id': 'Provide a valid posted journal line ID.'})
        journal_line = get_object_or_404(JournalLine.objects.select_for_update().select_related('entry', 'account'), pk=journal_line_id)
        if journal_line.entry.status != 'posted':
            raise ValidationError('Only posted general-ledger lines can be matched.')
        if journal_line.account_id != statement.bank_account_id:
            raise ValidationError('The journal line must use the same bank account.')
        if journal_line.entry.branch_id != statement.branch_id:
            raise ValidationError('The journal line must belong to the same branch.')
        ledger_amount = journal_line.debit - journal_line.credit
        if ledger_amount != statement.amount:
            raise ValidationError({'amount': f'Statement amount {statement.amount} does not equal ledger movement {ledger_amount}.'})
        statement.matched_journal_line = journal_line
        statement.matched_by = request.user
        statement.matched_at = timezone.now()
        statement.save(update_fields=['matched_journal_line', 'matched_by', 'matched_at'])
        record_audit(request.user, 'bank_statement_line.matched', statement, {
            'journal_line_id': journal_line.pk, 'ledger_amount': str(ledger_amount),
        })
        return Response(self.get_serializer(statement).data)


class FieldCollectionSheetViewSet(viewsets.ModelViewSet):
    queryset = FieldCollectionSheet.objects.select_related('branch', 'samity', 'field_officer', 'verified_by').order_by('-business_date', '-created_at')
    serializer_class = FieldCollectionSheetSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['branch', 'samity', 'business_date', 'status', 'field_officer']
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        profile = getattr(user, 'staffprofile', None)
        if not user.is_superuser and profile and profile.role == 'field_officer':
            qs = qs.filter(field_officer=user)
        return scope_queryset(qs, user, relation='branch')

    def perform_create(self, serializer):
        samity = serializer.validated_data['samity']
        business_date = serializer.validated_data['business_date']
        if business_date > timezone.localdate():
            raise ValidationError({'business_date': 'A collection sheet cannot be created for a future date.'})
        if not samity.is_active:
            raise ValidationError({'samity': 'Inactive samities cannot receive collections.'})
        serializer.save(branch=samity.branch, field_officer=self.request.user)

    def perform_update(self, serializer):
        if self.get_object().status != 'draft':
            raise ValidationError('Only draft collection sheets can be edited.')
        samity = serializer.validated_data.get('samity', self.get_object().samity)
        business_date = serializer.validated_data.get('business_date', self.get_object().business_date)
        if business_date > timezone.localdate():
            raise ValidationError({'business_date': 'A collection sheet cannot be created for a future date.'})
        serializer.save(branch=samity.branch)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def submit(self, request, pk=None):
        sheet = FieldCollectionSheet.objects.select_for_update().select_related('samity', 'branch').get(pk=self.get_object().pk)
        if sheet.status != 'draft':
            raise ValidationError('Only draft collection sheets can be submitted.')
        if sheet.field_officer_id != request.user.id and not request.user.is_superuser:
            raise ValidationError('Only the assigned field officer can submit this sheet.')
        data_serializer = FieldCollectionSubmitSerializer(data=request.data)
        data_serializer.is_valid(raise_exception=True)
        Samity.objects.select_for_update().get(pk=sheet.samity_id)
        if sheet.business_date > timezone.localdate():
            raise ValidationError('A collection sheet cannot be submitted for a future date.')
        repayment_total = Repayment.objects.filter(
            received_by=sheet.field_officer, received_on=sheet.business_date,
            payment_channel='cash', loan__application__member__samity=sheet.samity,
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        savings_total = SavingsTransaction.objects.filter(
            received_by=sheet.field_officer, transaction_date=sheet.business_date,
            transaction_type='deposit', channel='cash', account__member__samity=sheet.samity,
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        total = repayment_total + savings_total
        if total <= 0:
            raise ValidationError('No cash loan repayments or savings deposits were found for this officer, samity and date.')
        sheet.cash_repayment_total = repayment_total
        sheet.cash_savings_deposit_total = savings_total
        sheet.total_cash_collected = total
        sheet.collection_variance = data_serializer.validated_data['cash_handed_over'] - total
        sheet.cash_handed_over = data_serializer.validated_data['cash_handed_over']
        sheet.notes = data_serializer.validated_data.get('notes', sheet.notes)
        sheet.status = 'submitted'
        sheet.submitted_at = timezone.now()
        sheet.save(update_fields=['cash_repayment_total', 'cash_savings_deposit_total', 'total_cash_collected', 'collection_variance', 'cash_handed_over', 'notes', 'status', 'submitted_at'])
        record_audit(request.user, 'field_collection_sheet.submitted', sheet, {
            'samity_id': sheet.samity_id, 'business_date': str(sheet.business_date),
            'total_cash_collected': str(total), 'cash_handed_over': str(sheet.cash_handed_over), 'collection_variance': str(sheet.collection_variance),
        })
        return Response(self.get_serializer(sheet).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def verify(self, request, pk=None):
        sheet = FieldCollectionSheet.objects.select_for_update().get(pk=self.get_object().pk)
        if sheet.status != 'submitted':
            raise ValidationError('Only submitted collection sheets can be verified.')
        if sheet.field_officer_id == request.user.id:
            raise ValidationError('Maker-checker rule: the field officer cannot verify their own handover.')
        data_serializer = FieldCollectionVerifySerializer(data=request.data)
        data_serializer.is_valid(raise_exception=True)
        sheet.cash_received = data_serializer.validated_data['cash_received']
        sheet.handover_variance = sheet.cash_received - sheet.cash_handed_over
        extra_notes = data_serializer.validated_data.get('notes', '')
        if extra_notes:
            sheet.notes = (sheet.notes + '\nCashier: ' + extra_notes).strip()
        sheet.status = 'verified'
        sheet.verified_by = request.user
        sheet.verified_at = timezone.now()
        sheet.save(update_fields=['cash_received', 'handover_variance', 'notes', 'status', 'verified_by', 'verified_at'])
        record_audit(request.user, 'field_collection_sheet.verified', sheet, {
            'cash_handed_over': str(sheet.cash_handed_over), 'cash_received': str(sheet.cash_received),
            'handover_variance': str(sheet.handover_variance),
        })
        return Response(self.get_serializer(sheet).data)


class ApprovalQueueView(APIView):
    """Read-only work queue; approvals remain explicit actions on source records."""
    permission_classes = [SBPSPermission]

    def get(self, request):
        from .models import JournalEntry
        from .serializers import JournalEntrySerializer
        branch_id = None if request.user.is_superuser else request.user.staffprofile.branch_id
        loans = LoanApplication.objects.filter(status='submitted').select_related('member', 'product', 'applied_by').order_by('created_at')
        if branch_id:
            loans = loans.filter(member__branch_id=branch_id)
        journals = JournalEntry.objects.filter(status='draft').select_related('created_by','branch').prefetch_related('lines__account').order_by('entry_date', 'created_at')
        if branch_id: journals = journals.filter(branch_id=branch_id)
        return Response({
            'loan_applications': LoanApplicationSerializer(loans, many=True, context={'request': request}).data,
            'journal_entries': JournalEntrySerializer(journals, many=True, context={'request': request}).data,
            'note': 'Journal approval queue is filtered to the staff member’s assigned branch.'
        })


class OperationalReportView(APIView):
    """First operational report pack; all queries are restricted to the caller's authorized branch."""
    permission_classes = [SBPSPermission]

    def get(self, request, report_key):
        date_from, date_to = report_dates(request)
        branch_id = report_branch_id(request)
        members = Member.objects.select_related('branch', 'samity')
        if branch_id is not None:
            members = members.filter(branch_id=branch_id)
        if request.query_params.get('member_id'):
            members = members.filter(pk=request.query_params['member_id'])
        if request.query_params.get('samity_id'):
            members = members.filter(samity_id=request.query_params['samity_id'])
        if request.query_params.get('member_no'):
            members = members.filter(member_no=request.query_params['member_no'])

        loans = LoanAccount.objects.select_related(
            'application__member__branch', 'application__member__samity', 'application__product'
        ).prefetch_related('installments', 'repayments')
        if branch_id is not None:
            loans = loans.filter(application__member__branch_id=branch_id)
        if request.query_params.get('member_id'):
            loans = loans.filter(application__member_id=request.query_params['member_id'])
        if request.query_params.get('samity_id'):
            loans = loans.filter(application__member__samity_id=request.query_params['samity_id'])
        if request.query_params.get('loan_account_id'):
            loans = loans.filter(pk=request.query_params['loan_account_id'])
        if request.query_params.get('account_no'):
            loans = loans.filter(account_no=request.query_params['account_no'])

        savings = SavingsAccount.objects.select_related('member__branch', 'member__samity', 'product').prefetch_related('transactions')
        if branch_id is not None:
            savings = savings.filter(member__branch_id=branch_id)
        if request.query_params.get('member_id'):
            savings = savings.filter(member_id=request.query_params['member_id'])
        if request.query_params.get('samity_id'):
            savings = savings.filter(member__samity_id=request.query_params['samity_id'])
        if request.query_params.get('account_no'):
            savings = savings.filter(account_no=request.query_params['account_no'])

        def member_row(member):
            return {
                'member_id': member.pk, 'member_no': member.member_no, 'name': member.full_name,
                'guardian_name': member.guardian_name, 'phone': member.phone, 'address': member.address,
                'gender': member.gender, 'joined_on': member.joined_on, 'status': member.status,
                'branch': member.branch.name, 'branch_id': member.branch_id,
                'samity': member.samity.name if member.samity else None,
                'samity_id': member.samity_id,
            }

        def loan_row(loan):
            schedule = list(loan.installments.all())
            principal_due = sum((x.principal_due for x in schedule), Decimal('0.00'))
            principal_paid = sum((x.principal_paid for x in schedule), Decimal('0.00'))
            interest_due = sum((x.interest_due for x in schedule), Decimal('0.00'))
            interest_paid = sum((x.interest_paid for x in schedule), Decimal('0.00'))
            return {
                'loan_account_id': loan.pk, 'account_no': loan.account_no,
                'member': member_row(loan.application.member),
                'product': loan.application.product.name,
                'status': loan.status, 'disbursed_on': loan.disbursed_on,
                'principal_amount': loan.principal_amount, 'total_interest': loan.total_interest,
                'principal_outstanding': principal_due - principal_paid,
                'interest_outstanding': interest_due - interest_paid,
                'total_outstanding': (principal_due - principal_paid) + (interest_due - interest_paid),
            }

        def savings_row(account):
            txns = list(account.transactions.filter(transaction_date__lte=date_to))
            deposits = sum((x.amount for x in txns if x.transaction_type == 'deposit'), Decimal('0.00'))
            withdrawals = sum((x.amount for x in txns if x.transaction_type == 'withdrawal'), Decimal('0.00'))
            interest = sum((x.amount for x in txns if x.transaction_type == 'interest'), Decimal('0.00'))
            return {
                'savings_account_id': account.pk, 'account_no': account.account_no,
                'member': member_row(account.member), 'product': account.product.name,
                'status': account.status, 'opened_on': account.opened_on,
                'deposits': deposits, 'withdrawals': withdrawals, 'interest': interest,
                'balance_as_of': deposits + interest - withdrawals,
            }

        if report_key == 'borrower-ledger':
            rows = []
            for loan in loans:
                row = loan_row(loan)
                repayments = loan.repayments.filter(received_on__gte=date_from, received_on__lte=date_to).order_by('received_on', 'id')
                row['repayments'] = [{
                    'date': r.received_on, 'receipt_no': r.receipt_no, 'amount': r.amount,
                    'channel': r.payment_channel, 'received_by': r.received_by.get_username(),
                    'allocations': [{
                        'installment_no': a.installment.number,
                        'principal': a.principal_amount, 'interest': a.interest_amount,
                    } for a in r.allocations.select_related('installment').all()],
                } for r in repayments]
                rows.append(row)
            return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'branch_id': branch_id, 'rows': rows})

        if report_key == 'repayment-schedule':
            rows = []
            for loan in loans:
                base = loan_row(loan)
                for inst in loan.installments.filter(due_date__gte=date_from, due_date__lte=date_to).order_by('due_date', 'number'):
                    rows.append({
                        **base, 'installment_no': inst.number, 'due_date': inst.due_date,
                        'principal_due': inst.principal_due, 'interest_due': inst.interest_due,
                        'principal_paid': inst.principal_paid, 'interest_paid': inst.interest_paid,
                        'outstanding': inst.outstanding, 'installment_status': inst.status,
                    })
            return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'rows': rows})

        if report_key in ('loan-balance', 'overdue-borrowers', 'paid-off-list', 'member-all-loan-info'):
            rows = [loan_row(loan) for loan in loans]
            if report_key == 'loan-balance':
                rows = [x for x in rows if x['total_outstanding'] > 0]
            elif report_key == 'overdue-borrowers':
                overdue_ids = set(Installment.objects.filter(
                    loan__in=loans, due_date__lt=timezone.localdate()
                ).exclude(status='paid').values_list('loan_id', flat=True))
                rows = [x for x in rows if x['loan_account_id'] in overdue_ids]
            elif report_key == 'paid-off-list':
                rows = [x for x in rows if x['total_outstanding'] == 0]
            return Response({'report': report_key, 'as_of': date_to, 'branch_id': branch_id, 'rows': rows})

        if report_key == 'saving-balance':
            rows = [savings_row(x) for x in savings]
            rows = [x for x in rows if x['balance_as_of'] != 0]
            return Response({'report': report_key, 'as_of': date_to, 'branch_id': branch_id, 'rows': rows})

        if report_key == 'loan-savings-balance':
            loan_rows = [loan_row(x) for x in loans]
            savings_rows = [savings_row(x) for x in savings]
            member_ids = set(x['member']['member_id'] for x in loan_rows + savings_rows)
            return Response({
                'report': report_key, 'as_of': date_to, 'branch_id': branch_id,
                'rows': [{
                    'member': member_row(member),
                    'loan_outstanding': sum((x['total_outstanding'] for x in loan_rows if x['member']['member_id'] == member.pk), Decimal('0.00')),
                    'savings_balance': sum((x['balance_as_of'] for x in savings_rows if x['member']['member_id'] == member.pk), Decimal('0.00')),
                } for member in members.filter(pk__in=member_ids)],
            })

        if report_key == 'borrower-loan-approval-list':
            applications = LoanApplication.objects.select_related('member__branch', 'member__samity', 'product', 'applied_by', 'reviewed_by')
            if branch_id is not None:
                applications = applications.filter(member__branch_id=branch_id)
            applications = applications.filter(created_at__date__gte=date_from, created_at__date__lte=date_to).order_by('-created_at')
            return Response({'report': report_key, 'rows': [{
                'application_id': x.pk, 'member': member_row(x.member), 'product': x.product.name,
                'requested_amount': x.requested_amount, 'requested_periods': x.requested_periods,
                'purpose': x.purpose, 'status': x.status, 'applied_by': x.applied_by.get_username(),
                'reviewed_by': x.reviewed_by.get_username() if x.reviewed_by else None,
                'reviewed_at': x.reviewed_at, 'review_note': x.review_note, 'created_at': x.created_at,
            } for x in applications]})

        if report_key == 'borrower-loan-ledger':
            rows = []
            for loan in loans:
                row = loan_row(loan)
                row['repayments'] = list(loan.repayments.filter(received_on__range=(date_from, date_to)).values(
                    'received_on', 'receipt_no', 'amount', 'payment_channel', 'reference'
                ))
                if row['repayments']:
                    rows.append(row)
            return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'rows': rows})

        if report_key == 'member-savings-ledger':
            rows = []
            for account in savings:
                txns = account.transactions.filter(transaction_date__range=(date_from, date_to)).order_by('transaction_date', 'id')
                running = sum((x.amount if x.transaction_type in ('deposit', 'interest') else -x.amount
                               for x in account.transactions.filter(transaction_date__lt=date_from)), Decimal('0.00'))
                entries = []
                for txn in txns:
                    running += txn.amount if txn.transaction_type in ('deposit', 'interest') else -txn.amount
                    entries.append({
                        'date': txn.transaction_date, 'transaction_no': txn.transaction_no,
                        'type': txn.transaction_type, 'amount': txn.amount, 'channel': txn.channel,
                        'running_balance': running, 'received_by': txn.received_by.get_username(),
                    })
                if entries:
                    rows.append({'account_no': account.account_no, 'member': member_row(account.member), 'product': account.product.name, 'entries': entries, 'closing_balance': running})
            return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'rows': rows})

        if report_key in ('daily-transaction-summary', 'daily-loan-collection', 'daily-saving-collection', 'daily-recoverable-recovery'):
            repays = Repayment.objects.filter(received_on__range=(date_from, date_to), loan__in=loans).select_related('loan__application__member__samity', 'received_by')
            txns = SavingsTransaction.objects.filter(transaction_date__range=(date_from, date_to), account__in=savings).select_related('account__member__samity', 'received_by')
            if report_key == 'daily-loan-collection':
                repays = repays
                txns = txns.none()
            elif report_key == 'daily-saving-collection':
                repays = repays.none()
                txns = txns.filter(transaction_type='deposit')
            elif report_key == 'daily-recoverable-recovery':
                schedule = Installment.objects.filter(loan__in=loans, due_date__range=(date_from, date_to))
                due_total = sum((x.principal_due + x.interest_due for x in schedule), Decimal('0.00'))
                collected = sum((x.amount for x in repays), Decimal('0.00'))
                return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'recoverable_scheduled': due_total, 'recovered': collected, 'difference': due_total - collected})
            by_date = {}
            for x in repays:
                key = x.received_on.isoformat()
                by_date.setdefault(key, {'loan_collection': Decimal('0.00'), 'savings_deposit': Decimal('0.00'), 'transaction_count': 0})
                by_date[key]['loan_collection'] += x.amount
                by_date[key]['transaction_count'] += 1
            for x in txns:
                key = x.transaction_date.isoformat()
                by_date.setdefault(key, {'loan_collection': Decimal('0.00'), 'savings_deposit': Decimal('0.00'), 'transaction_count': 0})
                if x.transaction_type == 'deposit':
                    by_date[key]['savings_deposit'] += x.amount
                by_date[key]['transaction_count'] += 1
            rows = [{'date': k, **v, 'total_collection': v['loan_collection'] + v['savings_deposit']} for k, v in sorted(by_date.items())]
            return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'rows': rows})

        if report_key in ('group-ledger-loan', 'group-ledger-savings', 'loan-savings-collection-samity'):
            rows = []
            for member in members:
                member_loans = loans.filter(application__member=member)
                member_savings = savings.filter(member=member)
                loan_total = sum((r.amount for loan in member_loans for r in loan.repayments.filter(received_on__range=(date_from, date_to))), Decimal('0.00'))
                savings_total = sum((t.amount for account in member_savings for t in account.transactions.filter(transaction_date__range=(date_from, date_to), transaction_type='deposit')), Decimal('0.00'))
                if report_key == 'group-ledger-loan' and loan_total == 0:
                    continue
                if report_key == 'group-ledger-savings' and savings_total == 0:
                    continue
                rows.append({'member': member_row(member), 'loan_collection': loan_total, 'savings_deposit': savings_total})
            return Response({'report': report_key, 'date_from': date_from, 'date_to': date_to, 'rows': rows})

        if report_key == 'member-profile':
            return Response({'report': report_key, 'rows': [member_row(x) for x in members]})

        if report_key == 'samity-list':
            samities = Samity.objects.select_related('branch').order_by('branch__code', 'code')
            if branch_id is not None:
                samities = samities.filter(branch_id=branch_id)
            if request.query_params.get('samity_id'):
                samities = samities.filter(pk=request.query_params['samity_id'])
            return Response({'report': report_key, 'rows': [{
                'samity_id': x.pk, 'code': x.code, 'name': x.name, 'branch': x.branch.name,
                'meeting_day': x.meeting_day, 'meeting_location': x.meeting_location,
                'active': x.is_active, 'member_count': x.members.count(),
            } for x in samities]})

        if report_key == 'employee-list':
            staff = StaffProfile.objects.select_related('user', 'branch').filter(is_active=True)
            if branch_id is not None:
                staff = staff.filter(branch_id=branch_id)
            return Response({'report': report_key, 'rows': [{
                'username': x.user.get_username(), 'name': x.user.get_full_name(),
                'role': x.role, 'branch': x.branch.name if x.branch else None,
                'email': x.user.email, 'active': x.is_active,
            } for x in staff]})

        if report_key == 'pending-disburse-list':
            apps = LoanApplication.objects.select_related('member__branch', 'member__samity', 'product').filter(status='approved')
            if branch_id is not None:
                apps = apps.filter(member__branch_id=branch_id)
            return Response({'report': report_key, 'rows': [{
                'application_id': x.pk, 'member': member_row(x.member), 'product': x.product.name,
                'approved_amount': x.requested_amount, 'approved_on': x.reviewed_at,
            } for x in apps.order_by('reviewed_at') ]})

        raise ValidationError({'report_key': 'Unknown operational report. See /api/reports/catalog/ for available report keys.'})


class ReportCatalogView(APIView):
    permission_classes = [SBPSPermission]

    def get(self, request):
        return Response({
            'language_options': ['en', 'bn'],
            'filters': ['date_from', 'date_to', 'branch_id', 'samity_id', 'member_id', 'member_no', 'account_no', 'loan_account_id'],
            'mra_preparatory_extracts': [
                {'key': 'operational-summary', 'name_en': 'MRA MFI-DBMS Operational Summary (Preparatory)', 'name_bn': 'এমআরএ এমএফআই-ডিবিএমএস কার্যক্রমের প্রস্তুতিমূলক সারসংক্ষেপ'},
                {'key': 'data-readiness', 'name_en': 'MRA Data Readiness and Gap Assessment', 'name_bn': 'এমআরএ তথ্য প্রস্তুতি ও ঘাটতি মূল্যায়ন'},
            ],
            'pksf_preliminary_financial_extracts': [
                {'key': 'pomis-4', 'name_en': 'POMIS-4 Income and Expenditure Extract', 'name_bn': 'পমিস-৪ আয়-ব্যয় তথ্য'},
                {'key': 'pomis-5', 'name_en': 'POMIS-5 Balance Sheet Extract', 'name_bn': 'পমিস-৫ উদ্বৃত্তপত্র তথ্য'},
                {'key': 'pomis-5a', 'name_en': 'POMIS-5A Notes Extract', 'name_bn': 'পমিস-৫এ তফসিল তথ্য'},
                {'key': 'pomis-6', 'name_en': 'POMIS-6 Receipts and Payments Extract', 'name_bn': 'পমিস-৬ প্রাপ্তি ও প্রদান তথ্য'},
            ],
            'pksf_preliminary_extracts': [
                {'key': 'pomis-1', 'name_en': 'PKSF POMIS-1 Savings Data Extract', 'name_bn': 'পিকেএসএফ পমিস-১ সঞ্চয় তথ্য'},
                {'key': 'pomis-2', 'name_en': 'PKSF POMIS-2 Loan Data Extract', 'name_bn': 'পিকেএসএফ পমিস-২ ঋণ তথ্য'},
                {'key': 'pomis-3', 'name_en': 'PKSF POMIS-3 Overdue Ageing Extract', 'name_bn': 'পিকেএসএফ পমিস-৩ বকেয়া শ্রেণিবিন্যাস'},
            ],
            'reports': [
                {'key': 'borrower-ledger', 'name_en': 'Borrower Ledger', 'name_bn': 'ঋণগ্রহীতার খতিয়ান', 'frequency': 'date_range'},
                {'key': 'repayment-schedule', 'name_en': 'Repayment Schedule Report', 'name_bn': 'কিস্তি সূচি প্রতিবেদন', 'frequency': 'date_range'},
                {'key': 'loan-balance', 'name_en': 'Loan Balance', 'name_bn': 'ঋণ স্থিতি', 'frequency': 'as_of'},
                {'key': 'saving-balance', 'name_en': 'Saving Balance', 'name_bn': 'সঞ্চয় স্থিতি', 'frequency': 'as_of'},
                {'key': 'loan-savings-balance', 'name_en': 'Loan & Savings Balance', 'name_bn': 'ঋণ ও সঞ্চয় স্থিতি', 'frequency': 'as_of'},
                {'key': 'borrower-loan-approval-list', 'name_en': 'Borrower Loan Approval List', 'name_bn': 'ঋণ অনুমোদন তালিকা', 'frequency': 'date_range'},
                {'key': 'borrower-loan-ledger', 'name_en': 'Borrower Loan Ledger (Date Range)', 'name_bn': 'ঋণ খতিয়ান (তারিখ অনুযায়ী)', 'frequency': 'date_range'},
                {'key': 'member-savings-ledger', 'name_en': "Member's Savings Ledger (Date Range)", 'name_bn': 'সদস্য সঞ্চয় খতিয়ান', 'frequency': 'date_range'},
                {'key': 'daily-transaction-summary', 'name_en': 'Daily Transaction Summary', 'name_bn': 'দৈনিক লেনদেন সারসংক্ষেপ', 'frequency': 'daily'},
                {'key': 'daily-loan-collection', 'name_en': 'Daily Loan Collection', 'name_bn': 'দৈনিক ঋণ আদায়', 'frequency': 'daily'},
                {'key': 'daily-saving-collection', 'name_en': 'Daily Saving Collection', 'name_bn': 'দৈনিক সঞ্চয় আদায়', 'frequency': 'daily'},
                {'key': 'daily-recoverable-recovery', 'name_en': 'Daily Recoverable and Recovery', 'name_bn': 'দৈনিক আদায়যোগ্য ও আদায়', 'frequency': 'daily'},
                {'key': 'group-ledger-loan', 'name_en': 'Group Ledger (Loan)', 'name_bn': 'সমিতি ঋণ খতিয়ান', 'frequency': 'date_range'},
                {'key': 'group-ledger-savings', 'name_en': 'Group Ledger (Savings)', 'name_bn': 'সমিতি সঞ্চয় খতিয়ান', 'frequency': 'date_range'},
                {'key': 'loan-savings-collection-samity', 'name_en': 'Loan & Savings Collection (Samity Wise)', 'name_bn': 'সমিতিভিত্তিক ঋণ ও সঞ্চয় আদায়', 'frequency': 'date_range'},
                {'key': 'member-profile', 'name_en': 'Members Profile (By Option)', 'name_bn': 'সদস্য প্রোফাইল', 'frequency': 'as_of'},
                {'key': 'samity-list', 'name_en': 'Samity List Report', 'name_bn': 'সমিতি তালিকা', 'frequency': 'as_of'},
                {'key': 'employee-list', 'name_en': 'Employee List Report', 'name_bn': 'কর্মচারী তালিকা', 'frequency': 'as_of'},
                {'key': 'paid-off-list', 'name_en': 'Paid Off List', 'name_bn': 'সম্পূর্ণ পরিশোধ তালিকা', 'frequency': 'as_of'},
                {'key': 'portfolio-risk-and-par', 'name_en': 'Portfolio at Risk (PAR) and Delinquency', 'name_bn': 'ঝুঁকিপূর্ণ ঋণ ও বকেয়া বিশ্লেষণ', 'frequency': 'as_of_date'},
                {'key': 'recovery-performance', 'name_en': 'Recovery and Field Officer Performance', 'name_bn': 'ঋণ আদায় ও মাঠকর্মীর কর্মদক্ষতা', 'frequency': 'date_range'},
                {'key': 'overdue-borrowers', 'name_en': 'Overdue Borrower List', 'name_bn': 'বকেয়া ঋণগ্রহীতা তালিকা', 'frequency': 'as_of'},
                {'key': 'pending-disburse-list', 'name_en': 'Pending Disburse List', 'name_bn': 'অর্থ বিতরণ অপেক্ষমাণ তালিকা', 'frequency': 'as_of'},
                {'key': 'member-all-loan-info', 'name_en': 'Member All Loan Information', 'name_bn': 'সদস্যের সকল ঋণ তথ্য', 'frequency': 'as_of'},
            ],
            'not_yet_implemented': [
                'writeoff-and-prewriteoff', 'rebate-list', 'advance-adjustment',
                'dps-monthly-information', 'category-transfer', 'member-transfer',
                'inactive-member-list', 'account-close-information', 'mra-pomis',
                'pksf-pomis-4-6', 'quarterly-supplementary', 'office-dashboard',
                'working-log', 'balance-comparative', 'provision-calculation',
                'head-office-consolidation', 'pdf-excel-export',
            ],
        })


class PKSFDataReportView(APIView):
    """Preliminary PKSF POMIS data extracts. Not a regulator-certified submission template."""
    permission_classes = [SBPSPermission]

    def get(self, request, report_key):
        date_from, date_to = report_dates(request)
        branch_id = report_branch_id(request)
        genders = ('male', 'female', 'other')

        members = Member.objects.all()
        if branch_id is not None:
            members = members.filter(branch_id=branch_id)
        loans = LoanAccount.objects.select_related('application__member', 'application__product').prefetch_related('installments', 'repayments')
        savings = SavingsAccount.objects.select_related('member', 'product').prefetch_related('transactions')
        if branch_id is not None:
            loans = loans.filter(application__member__branch_id=branch_id)
            savings = savings.filter(member__branch_id=branch_id)

        def zero():
            return Decimal('0.00')

        if report_key == 'pomis-1':
            rows = []
            for gender in genders:
                gender_members = members.filter(gender=gender)
                gender_savings = savings.filter(member__gender=gender, opened_on__lte=date_to)
                opening = zero()
                collected = zero()
                withdrawn = zero()
                interest = zero()
                depositors = set()
                withdrawal_members = set()
                for account in gender_savings:
                    prior = account.transactions.filter(transaction_date__lt=date_from)
                    current = account.transactions.filter(transaction_date__gte=date_from, transaction_date__lte=date_to)
                    opening += sum((x.amount if x.transaction_type in ('deposit', 'interest') else -x.amount for x in prior), zero())
                    for txn in current:
                        if txn.transaction_type == 'deposit':
                            collected += txn.amount
                            depositors.add(account.member_id)
                        elif txn.transaction_type == 'withdrawal':
                            withdrawn += txn.amount
                            withdrawal_members.add(account.member_id)
                        elif txn.transaction_type == 'interest':
                            interest += txn.amount
                rows.append({
                    'gender': gender,
                    'members_as_of_period_end': gender_members.filter(joined_on__isnull=True).count() + gender_members.filter(joined_on__lte=date_to).count(),
                    'savings_accounts_as_of_period_end': gender_savings.count(),
                    'opening_savings_balance': opening,
                    'period_savings_collection': collected,
                    'period_savings_withdrawal': withdrawn,
                    'period_savings_interest': interest,
                    'closing_savings_balance': opening + collected + interest - withdrawn,
                    'period_savers_count': len(depositors),
                    'period_withdrawal_members_count': len(withdrawal_members),
                })
            return Response({
                'report': report_key, 'standard': 'PKSF POMIS preliminary data extract',
                'date_from': date_from, 'date_to': date_to, 'branch_id': branch_id,
                'rows': rows,
                'limitations': [
                    'Regular, voluntary and other savings are combined because savings products do not yet carry an approved POMIS savings-category mapping.',
                    'Member counts are based on current member records and joined_on; historical admission/cancellation/transfer events are not yet stored.',
                    'Validate the official PKSF form version and indicator definitions before submission.',
                ],
            })

        if report_key == 'pomis-2':
            rows = []
            for gender in genders:
                gender_loans = loans.filter(application__member__gender=gender, disbursed_on__lte=date_to)
                disbursed = gender_loans.filter(disbursed_on__range=(date_from, date_to))
                period_repayments = Repayment.objects.filter(
                    loan__in=gender_loans, received_on__range=(date_from, date_to)
                )
                principal_recovered = RepaymentAllocation.objects.filter(
                    repayment__in=period_repayments
                ).aggregate(total=Sum('principal_amount'))['total'] or zero()
                interest_recovered = RepaymentAllocation.objects.filter(
                    repayment__in=period_repayments
                ).aggregate(total=Sum('interest_amount'))['total'] or zero()
                cumulative_principal_due = zero()
                cumulative_principal_paid = zero()
                cumulative_interest_due = zero()
                cumulative_interest_paid = zero()
                active_borrowers = set()
                for loan in gender_loans:
                    schedule = list(loan.installments.all())
                    p_due = sum((x.principal_due for x in schedule), zero())
                    p_paid = sum((x.principal_paid for x in schedule), zero())
                    i_due = sum((x.interest_due for x in schedule), zero())
                    i_paid = sum((x.interest_paid for x in schedule), zero())
                    cumulative_principal_due += p_due
                    cumulative_principal_paid += p_paid
                    cumulative_interest_due += i_due
                    cumulative_interest_paid += i_paid
                    if p_due + i_due - p_paid - i_paid > 0:
                        active_borrowers.add(loan.application.member_id)
                rows.append({
                    'gender': gender,
                    'period_disbursement_count': disbursed.count(),
                    'period_disbursement_amount': sum((x.principal_amount for x in disbursed), zero()),
                    'period_repayment_amount': period_repayments.aggregate(total=Sum('amount'))['total'] or zero(),
                    'period_principal_recovered': principal_recovered,
                    'period_interest_recovered': interest_recovered,
                    'borrowers_with_outstanding_balance_as_of_period_end': len(active_borrowers),
                    'principal_outstanding_as_of_period_end': cumulative_principal_due - cumulative_principal_paid,
                    'interest_outstanding_as_of_period_end': cumulative_interest_due - cumulative_interest_paid,
                    'total_outstanding_as_of_period_end': cumulative_principal_due - cumulative_principal_paid + cumulative_interest_due - cumulative_interest_paid,
                })
            return Response({
                'report': report_key, 'standard': 'PKSF POMIS preliminary data extract',
                'date_from': date_from, 'date_to': date_to, 'branch_id': branch_id,
                'rows': rows,
                'limitations': [
                    'Disbursement count is loan-account count; cumulative loan-cycle and borrower indicators may differ in the official template.',
                    'No write-off, rebate, rescheduling or transfer event models exist yet.',
                    'Loan portfolio balance is derived from installment schedules and allocations, not an independent loan subledger snapshot.',
                    'Validate the official PKSF form version and indicator definitions before submission.',
                ],
            })

        if report_key == 'pomis-3':
            bucket_names = ('1_30_days', '31_60_days', '61_90_days', 'over_90_days')
            rows = []
            for gender in genders:
                bucket = {name: {'installment_count': 0, 'borrower_ids': set(), 'principal_overdue': zero(), 'interest_overdue': zero()} for name in bucket_names}
                for loan in loans.filter(application__member__gender=gender, disbursed_on__lte=date_to):
                    for inst in loan.installments.filter(due_date__lt=date_to + timedelta(days=1)).exclude(status='paid'):
                        days_late = (date_to - inst.due_date).days
                        if days_late <= 0:
                            continue
                        key = '1_30_days' if days_late <= 30 else '31_60_days' if days_late <= 60 else '61_90_days' if days_late <= 90 else 'over_90_days'
                        bucket[key]['installment_count'] += 1
                        bucket[key]['borrower_ids'].add(loan.application.member_id)
                        bucket[key]['principal_overdue'] += inst.principal_due - inst.principal_paid
                        bucket[key]['interest_overdue'] += inst.interest_due - inst.interest_paid
                result = {'gender': gender}
                for name, values in bucket.items():
                    result[name] = {
                        'installment_count': values['installment_count'],
                        'borrower_count': len(values['borrower_ids']),
                        'principal_overdue': values['principal_overdue'],
                        'interest_overdue': values['interest_overdue'],
                        'total_overdue': values['principal_overdue'] + values['interest_overdue'],
                    }
                rows.append(result)
            return Response({
                'report': report_key, 'standard': 'PKSF POMIS preliminary overdue ageing extract',
                'as_of': date_to, 'branch_id': branch_id, 'rows': rows,
                'limitations': [
                    'Ageing uses days past contractual installment due date at the selected as-of date.',
                    'Borrower counts can appear in more than one ageing bucket if different installments have different overdue ages.',
                    'This is not the official POMIS-3 overdue-type classification; classification rules and provision rates require approved policy mapping.',
                ],
            })

        raise ValidationError({'report_key': 'Supported preliminary PKSF extracts: pomis-1, pomis-2, pomis-3.'})


class PKSFFinancialReportView(APIView):
    """Preliminary GL-backed POMIS-4/5/6 and POMIS-5A extracts; not regulator-certified forms."""
    permission_classes = [SBPSPermission]

    def get(self, request, report_key):
        date_from, date_to = report_dates(request)
        branch_id = report_branch_id(request)
        accounts = ChartOfAccount.objects.filter(is_active=True).order_by('code')

        def lines(start, end):
            qs = JournalLine.objects.filter(
                entry__status='posted',
                entry__entry_date__gte=start,
                entry__entry_date__lte=end,
            )
            if branch_id is not None:
                qs = qs.filter(entry__branch_id=branch_id)
            return qs

        def totals_for(account, start, end):
            result = lines(start, end).filter(account=account).aggregate(
                debit=Sum('debit'), credit=Sum('credit')
            )
            return result['debit'] or Decimal('0.00'), result['credit'] or Decimal('0.00')

        fy_start = date(date_to.year if date_to.month >= 7 else date_to.year - 1, 7, 1)

        if report_key == 'pomis-4':
            rows = []
            total_month_income = total_month_expense = Decimal('0.00')
            total_fy_income = total_fy_expense = Decimal('0.00')
            total_cum_income = total_cum_expense = Decimal('0.00')
            for account in accounts.filter(account_type__in=['income', 'expense']):
                md, mc = totals_for(account, date_from, date_to)
                yd, yc = totals_for(account, fy_start, date_to)
                cd, cc = totals_for(account, date(1900, 1, 1), date_to)
                sign = Decimal('1.00') if account.account_type == 'income' else Decimal('-1.00')
                month_amount = (mc - md) * sign
                fy_amount = (yc - yd) * sign
                cumulative_amount = (cc - cd) * sign
                if account.account_type == 'income':
                    total_month_income += month_amount
                    total_fy_income += fy_amount
                    total_cum_income += cumulative_amount
                else:
                    total_month_expense += month_amount
                    total_fy_expense += fy_amount
                    total_cum_expense += cumulative_amount
                rows.append({
                    'account_code': account.code, 'account_name': account.name,
                    'account_type': account.account_type,
                    'this_month': month_amount, 'this_fiscal_year': fy_amount,
                    'cumulative': cumulative_amount,
                })
            return Response({
                'report': report_key, 'basis': 'posted_general_ledger_entries_only',
                'branch_id': branch_id, 'month_from': date_from, 'month_to': date_to,
                'fiscal_year_from': fy_start, 'fiscal_year_to': date_to,
                'rows': rows,
                'totals': {
                    'month_income': total_month_income, 'month_expense': total_month_expense,
                    'month_surplus_deficit': total_month_income - total_month_expense,
                    'fy_income': total_fy_income, 'fy_expense': total_fy_expense,
                    'fy_surplus_deficit': total_fy_income - total_fy_expense,
                    'cumulative_income': total_cum_income, 'cumulative_expense': total_cum_expense,
                    'cumulative_surplus_deficit': total_cum_income - total_cum_expense,
                },
                'limitations': ['Account heads must be mapped to the applicable PKSF POMIS-4 schedule before submission.'],
            })

        if report_key == 'pomis-5':
            rows = []
            totals = {key: Decimal('0.00') for key in ['asset', 'liability', 'equity', 'income', 'expense']}
            for account in accounts:
                debit, credit = totals_for(account, date(1900, 1, 1), date_to)
                if account.account_type == 'asset':
                    balance = debit - credit
                elif account.account_type in ('liability', 'equity', 'income'):
                    balance = credit - debit
                else:
                    balance = debit - credit
                totals[account.account_type] += balance
                rows.append({
                    'account_code': account.code, 'account_name': account.name,
                    'account_type': account.account_type, 'balance': balance,
                })
            retained_surplus = totals['income'] - totals['expense']
            liabilities_equity = totals['liability'] + totals['equity'] + retained_surplus
            return Response({
                'report': report_key, 'basis': 'cumulative_posted_general_ledger_entries',
                'branch_id': branch_id, 'as_of': date_to, 'rows': rows,
                'totals': {
                    'assets': totals['asset'], 'liabilities': totals['liability'],
                    'equity': totals['equity'], 'current_and_retained_surplus': retained_surplus,
                    'liabilities_plus_equity_and_surplus': liabilities_equity,
                    'difference_assets_less_liabilities_equity': totals['asset'] - liabilities_equity,
                    'balanced': totals['asset'] == liabilities_equity,
                },
                'limitations': ['This extract has no PKSF POMIS-5 line-item mapping, schedules or note cross-references.'],
            })

        if report_key == 'pomis-6':
            settings = AccountingSettings.objects.filter(pk=1).first()
            if not settings:
                raise ValidationError({'accounting_settings': 'Configure Accounting Settings before generating POMIS-6.'})
            cash_bank_ids = [settings.cash_account_id, settings.bank_account_id]
            cash_bank_accounts = accounts.filter(pk__in=cash_bank_ids)
            rows = []
            total_receipts = total_payments = Decimal('0.00')
            for account in cash_bank_accounts:
                debit, credit = totals_for(account, date_from, date_to)
                receipts = debit
                payments = credit
                total_receipts += receipts
                total_payments += payments
                rows.append({
                    'account_code': account.code, 'account_name': account.name,
                    'opening_debit_less_credit': totals_for(account, date(1900, 1, 1), date_from - timedelta(days=1))[0] - totals_for(account, date(1900, 1, 1), date_from - timedelta(days=1))[1],
                    'period_receipts_debit': receipts, 'period_payments_credit': payments,
                    'closing_debit_less_credit': totals_for(account, date(1900, 1, 1), date_to)[0] - totals_for(account, date(1900, 1, 1), date_to)[1],
                })
            return Response({
                'report': report_key, 'basis': 'posted_cash_and_bank_control_account_movements',
                'branch_id': branch_id, 'date_from': date_from, 'date_to': date_to,
                'accounts': rows, 'total_receipts': total_receipts, 'total_payments': total_payments,
                'limitations': [
                    'This is a cash/bank control-account movement extract, not the official POMIS-6 receipt/payment classification.',
                    'It includes all posted journal debits/credits to configured cash and bank accounts; opening balances and transfers may require regulator-specific treatment.',
                ],
            })

        if report_key == 'pomis-5a':
            member_filter = Member.objects.all()
            if branch_id is not None:
                member_filter = member_filter.filter(branch_id=branch_id)
            loan_qs = LoanAccount.objects.filter(
                application__member__in=member_filter, disbursed_on__lte=date_to
            ).select_related('application__member')
            savings_qs = SavingsAccount.objects.filter(member__in=member_filter, opened_on__lte=date_to)
            gender_rows = []
            for gender in ('male', 'female', 'other'):
                gender_loans = loan_qs.filter(application__member__gender=gender)
                disbursed = gender_loans.filter(disbursed_on__lte=date_to)
                principal_disbursed = sum((x.principal_amount for x in disbursed), Decimal('0.00'))
                principal_recovered = RepaymentAllocation.objects.filter(
                    installment__loan__in=disbursed,
                    repayment__received_on__lte=date_to,
                ).aggregate(total=Sum('principal_amount'))['total'] or Decimal('0.00')
                principal_due = sum((x.principal_due for loan in disbursed for x in loan.installments.all()), Decimal('0.00'))
                principal_paid = sum((x.principal_paid for loan in disbursed for x in loan.installments.all()), Decimal('0.00'))
                savings_balance = Decimal('0.00')
                for account in savings_qs.filter(member__gender=gender):
                    for txn in account.transactions.filter(transaction_date__lte=date_to):
                        savings_balance += txn.amount if txn.transaction_type in ('deposit', 'interest') else -txn.amount
                gender_rows.append({
                    'gender': gender, 'cumulative_loan_disbursement': principal_disbursed,
                    'cumulative_principal_recovery_from_allocations': principal_recovered,
                    'principal_outstanding_from_installment_schedule': principal_due - principal_paid,
                    'member_savings_balance': savings_balance,
                    'loan_account_count': disbursed.count(),
                })
            return Response({
                'report': report_key, 'basis': 'operational_subledgers_as_of_date',
                'branch_id': branch_id, 'as_of': date_to, 'gender_summary': gender_rows,
                'totals': {
                    'cumulative_loan_disbursement': sum((x['cumulative_loan_disbursement'] for x in gender_rows), Decimal('0.00')),
                    'cumulative_principal_recovery': sum((x['cumulative_principal_recovery_from_allocations'] for x in gender_rows), Decimal('0.00')),
                    'principal_outstanding': sum((x['principal_outstanding_from_installment_schedule'] for x in gender_rows), Decimal('0.00')),
                    'member_savings_balance': sum((x['member_savings_balance'] for x in gender_rows), Decimal('0.00')),
                },
                'limitations': [
                    'This is a limited operational note, not the official POMIS-5A note schedule.',
                    'PKSF fund receipts/refunds, service charge paid/overdue, write-off and cumulative field write-off are not tracked in dedicated subledgers yet.',
                    'Principal disbursement and recovery totals are not substitutes for approved PKSF cumulative definitions.',
                ],
            })

        raise ValidationError({'report_key': 'Supported preliminary financial extracts: pomis-4, pomis-5, pomis-5a, pomis-6.'})


class MRADataReportView(APIView):
    """MRA-oriented MFI-DBMS operational data extract and data-readiness inventory."""
    permission_classes = [SBPSPermission]

    def get(self, request, report_key):
        date_from, date_to = report_dates(request)
        branch_id = report_branch_id(request)

        branches = Branch.objects.filter(is_active=True)
        members = Member.objects.all()
        samities = Samity.objects.all()
        staff = StaffProfile.objects.filter(is_active=True)
        loans = LoanAccount.objects.filter(disbursed_on__lte=date_to).select_related(
            'application__member', 'application__product'
        ).prefetch_related('installments')
        savings = SavingsAccount.objects.filter(opened_on__lte=date_to).select_related(
            'member', 'product'
        ).prefetch_related('transactions')

        if branch_id is not None:
            branches = branches.filter(pk=branch_id)
            members = members.filter(branch_id=branch_id)
            samities = samities.filter(branch_id=branch_id)
            staff = staff.filter(branch_id=branch_id)
            loans = loans.filter(application__member__branch_id=branch_id)
            savings = savings.filter(member__branch_id=branch_id)

        if report_key == 'operational-summary':
            gender_summary = []
            for gender in ('male', 'female', 'other', ''):
                group_members = members.filter(gender=gender)
                group_loans = loans.filter(application__member__gender=gender)
                group_savings = savings.filter(member__gender=gender)
                disbursed_period = group_loans.filter(disbursed_on__gte=date_from, disbursed_on__lte=date_to)
                principal_disbursed = sum(
                    (loan.principal_amount for loan in disbursed_period), Decimal('0.00')
                )
                principal_outstanding = Decimal('0.00')
                overdue_principal = Decimal('0.00')
                overdue_interest = Decimal('0.00')
                for loan in group_loans:
                    for installment in loan.installments.all():
                        principal_left = max(installment.principal_due - installment.principal_paid, Decimal('0.00'))
                        interest_left = max(installment.interest_due - installment.interest_paid, Decimal('0.00'))
                        principal_outstanding += principal_left
                        if installment.due_date < date_to and (principal_left + interest_left) > 0:
                            overdue_principal += principal_left
                            overdue_interest += interest_left
                savings_balance = Decimal('0.00')
                savings_deposits = Decimal('0.00')
                savings_withdrawals = Decimal('0.00')
                for account in group_savings:
                    for txn in account.transactions.filter(transaction_date__lte=date_to):
                        if txn.transaction_type in ('deposit', 'interest'):
                            savings_balance += txn.amount
                        else:
                            savings_balance -= txn.amount
                        if date_from <= txn.transaction_date <= date_to:
                            if txn.transaction_type == 'deposit':
                                savings_deposits += txn.amount
                            elif txn.transaction_type == 'withdrawal':
                                savings_withdrawals += txn.amount
                repayment_total = Repayment.objects.filter(
                    loan__in=group_loans, received_on__gte=date_from, received_on__lte=date_to
                ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
                gender_summary.append({
                    'gender': gender or 'unspecified',
                    'current_member_count': group_members.count(),
                    'active_member_count': group_members.filter(status='active').count(),
                    'borrowers_with_disbursed_loan_as_of_date': group_loans.values('application__member_id').distinct().count(),
                    'loan_accounts_disbursed_in_period': disbursed_period.count(),
                    'principal_disbursed_in_period': principal_disbursed,
                    'repayments_received_in_period': repayment_total,
                    'principal_outstanding_from_installment_schedule': principal_outstanding,
                    'overdue_principal_due_before_as_of_date': overdue_principal,
                    'overdue_interest_due_before_as_of_date': overdue_interest,
                    'savings_account_count': group_savings.count(),
                    'member_savings_balance': savings_balance,
                    'savings_deposits_in_period': savings_deposits,
                    'savings_withdrawals_in_period': savings_withdrawals,
                })

            staff_by_role = []
            for role in ('admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'):
                staff_by_role.append({'role': role, 'active_staff_count': staff.filter(role=role).count()})
            organization = Organization.objects.first()
            return Response({
                'report': report_key,
                'basis': 'current_master_data_and_operational_subledgers',
                'regulatory_status': 'internal_preparatory_extract_not_an_official_mra_submission',
                'organization': {
                    'name': organization.name if organization else None,
                    'short_name': organization.short_name if organization else None,
                    'registration_reference': organization.registration_reference if organization else None,
                },
                'branch_id': branch_id,
                'date_from': date_from,
                'date_to': date_to,
                'organization_structure': {
                    'active_branch_count': branches.count(),
                    'samity_count': samities.count(),
                    'active_samity_count': samities.filter(is_active=True).count(),
                    'current_member_count': members.count(),
                    'active_member_count': members.filter(status='active').count(),
                    'inactive_member_count': members.filter(status='inactive').count(),
                    'closed_member_count': members.filter(status='closed').count(),
                    'active_staff_count': staff.count(),
                    'staff_by_role': staff_by_role,
                },
                'gender_summary': gender_summary,
                'limitations': [
                    'Member and staff figures represent current records, not historical headcounts at a past reporting date.',
                    'Overdue is calculated from unpaid installment amounts with due_date strictly before date_to; it is not an MRA-approved classification or provisioning calculation.',
                    'Loan outstanding is derived from installment schedules, not an independently reconciled loan-control ledger.',
                    'Savings balance is reconstructed from recorded transactions; opening balance adjustments and historical member status are not separately modelled.',
                    'No official MRA report line mapping or submission file format is asserted.',
                ],
            })

        if report_key == 'data-readiness':
            organization = Organization.objects.first()
            checks = [
                {'key': 'organization_name', 'available': bool(organization and organization.name), 'note': 'Organization name is stored.'},
                {'key': 'registration_reference', 'available': bool(organization and organization.registration_reference), 'note': 'Registration reference is stored but may need the exact MRA certificate number.'},
                {'key': 'branch_master', 'available': branches.exists(), 'note': 'Branch code, name and address are available.'},
                {'key': 'samity_master', 'available': samities.exists(), 'note': 'Samity code, meeting day and location are available.'},
                {'key': 'member_demographics', 'available': members.exists(), 'note': 'Member number, name, gender, joined date and current status are available.'},
                {'key': 'loan_subledger', 'available': loans.exists(), 'note': 'Loan account, disbursement date, principal and installment schedule are available.'},
                {'key': 'savings_subledger', 'available': savings.exists(), 'note': 'Savings accounts and dated deposit, withdrawal and interest transactions are available.'},
                {'key': 'staff_role_and_branch', 'available': staff.exists(), 'note': 'Active staff role and branch are available.'},
                {'key': 'governing_body_and_executive_body', 'available': False, 'note': 'General body and executive body membership/meeting details are not modelled.'},
                {'key': 'organizational_policy_register', 'available': False, 'note': 'Service rules, finance policy, savings/credit policy, AML guidance and citizen charter status are not modelled.'},
                {'key': 'regional_and_head_office_hr', 'available': False, 'note': 'Regional/head-office staffing and gender breakdown are not modelled.'},
                {'key': 'salary_range_and_designations', 'available': False, 'note': 'Highest/lowest salary and related designation disclosures are not modelled.'},
                {'key': 'grants_subsidies_and_fund_sources', 'available': False, 'note': 'Dedicated grant/subsidy/fund-source subledgers and program allocation are not modelled.'},
                {'key': 'loan_loss_reserve_policy_and_provision', 'available': False, 'note': 'No configurable MRA circular-based classification/provision engine is implemented.'},
                {'key': 'write_off_register', 'available': False, 'note': 'No dedicated write-off approval, recovery and cumulative write-off register is implemented.'},
                {'key': 'audited_financial_statement_disclosures', 'available': False, 'note': 'Auditor opinion, accounting policy notes and audit annexure disclosures are not modelled as a controlled filing.'},
            ]
            return Response({
                'report': report_key,
                'regulatory_status': 'internal_gap_assessment_not_an_mra_compliance_certificate',
                'branch_id': branch_id,
                'as_of': date_to,
                'checks': checks,
                'available_count': sum(1 for item in checks if item['available']),
                'missing_count': sum(1 for item in checks if not item['available']),
                'warning': 'A data field marked available does not establish regulatory accuracy, completeness, approval or submission compliance.',
            })

        raise ValidationError({'report_key': 'Supported MRA extracts: operational-summary, data-readiness.'})


class SubledgerReconciliationReportView(APIView):
    """Current branch-wise loan principal and member savings control-account reconciliation."""
    permission_classes = [SBPSPermission]

    def get(self, request):
        branch_id = report_branch_id(request)
        branches = Branch.objects.all().order_by('code')
        if branch_id is not None:
            try:
                branches = branches.filter(pk=int(branch_id))
            except (TypeError, ValueError):
                raise ValidationError({'branch_id': 'Provide a valid branch ID.'})
            if not branches.exists():
                raise ValidationError({'branch_id': 'Unknown branch ID.'})
        else:
            branches = branches.filter(is_active=True)
        branch_rows = list(branches.values('id', 'code', 'name'))
        branch_ids = [row['id'] for row in branch_rows]

        settings = AccountingSettings.objects.select_related(
            'loan_receivable_account', 'member_savings_liability_account'
        ).filter(pk=1).first()
        if not settings:
            return Response({
                'report': 'subledger-reconciliation',
                'configuration_error': 'Accounting settings are not configured.',
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        loan_account = settings.loan_receivable_account
        savings_account = settings.member_savings_liability_account
        problems = []
        if not loan_account.is_active or loan_account.account_type != 'asset':
            problems.append('Loan receivable mapping must be an active asset account.')
        if not savings_account.is_active or savings_account.account_type != 'liability':
            problems.append('Member savings mapping must be an active liability account.')
        if problems:
            return Response({
                'report': 'subledger-reconciliation',
                'configuration_error': problems,
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        loan_subledger = Installment.objects.filter(
            loan__application__member__branch_id__in=branch_ids
        ).values('loan__application__member__branch_id').annotate(
            principal_due=Sum('principal_due'),
            principal_paid=Sum('principal_paid'),
        )
        loan_by_branch = {
            row['loan__application__member__branch_id']: (
                (row['principal_due'] or Decimal('0.00')) -
                (row['principal_paid'] or Decimal('0.00'))
            ) for row in loan_subledger
        }

        savings_subledger = SavingsTransaction.objects.filter(
            account__member__branch_id__in=branch_ids
        ).values('account__member__branch_id').annotate(
            deposits=Sum('amount', filter=Q(transaction_type='deposit')),
            withdrawals=Sum('amount', filter=Q(transaction_type='withdrawal')),
            interest=Sum('amount', filter=Q(transaction_type='interest')),
        )
        savings_by_branch = {
            row['account__member__branch_id']: (
                (row['deposits'] or Decimal('0.00')) +
                (row['interest'] or Decimal('0.00')) -
                (row['withdrawals'] or Decimal('0.00'))
            ) for row in savings_subledger
        }

        gl_rows = JournalLine.objects.filter(
            entry__status='posted',
            account_id__in=[loan_account.pk, savings_account.pk],
        ).values('entry__branch_id', 'account_id').annotate(
            debit=Sum('debit'), credit=Sum('credit'), line_count=Count('id')
        )
        gl_by_branch = {}
        unassigned_gl = {
            loan_account.pk: Decimal('0.00'),
            savings_account.pk: Decimal('0.00'),
        }
        unassigned_line_counts = {loan_account.pk: 0, savings_account.pk: 0}
        for row in gl_rows:
            debit = row['debit'] or Decimal('0.00')
            credit = row['credit'] or Decimal('0.00')
            if row['entry__branch_id'] is None:
                unassigned_line_counts[row['account_id']] = row['line_count'] or 0
                unassigned_gl[row['account_id']] = (
                    debit - credit if row['account_id'] == loan_account.pk else credit - debit
                )
            else:
                gl_by_branch[(row['entry__branch_id'], row['account_id'])] = (
                    debit - credit if row['account_id'] == loan_account.pk else credit - debit
                )

        results = []
        for branch in branch_rows:
            loan_sub = loan_by_branch.get(branch['id'], Decimal('0.00'))
            loan_gl = gl_by_branch.get((branch['id'], loan_account.pk), Decimal('0.00'))
            savings_sub = savings_by_branch.get(branch['id'], Decimal('0.00'))
            savings_gl = gl_by_branch.get((branch['id'], savings_account.pk), Decimal('0.00'))
            loan_difference = loan_sub - loan_gl
            savings_difference = savings_sub - savings_gl
            results.append({
                'branch_id': branch['id'],
                'branch_code': branch['code'],
                'branch_name': branch['name'],
                'loan_principal': {
                    'subledger_outstanding': loan_sub,
                    'gl_debit_balance': loan_gl,
                    'difference': loan_difference,
                    'reconciled': loan_difference == 0,
                },
                'member_savings': {
                    'subledger_liability': savings_sub,
                    'gl_credit_balance': savings_gl,
                    'difference': savings_difference,
                    'reconciled': savings_difference == 0,
                },
                'reconciled': loan_difference == 0 and savings_difference == 0,
            })

        return Response({
            'report': 'subledger-reconciliation',
            'basis': 'current_subledger_snapshot_against_cumulative_posted_gl',
            'as_of': timezone.localdate(),
            'branch_id': branch_id,
            'control_accounts': {
                'loan_receivable': {'id': loan_account.pk, 'code': loan_account.code, 'name': loan_account.name},
                'member_savings_liability': {'id': savings_account.pk, 'code': savings_account.code, 'name': savings_account.name},
            },
            'branches': results,
            'unassigned_branch_gl': {
                'loan_receivable_debit_balance': unassigned_gl[loan_account.pk],
                'member_savings_credit_balance': unassigned_gl[savings_account.pk],
                'loan_receivable_line_count': unassigned_line_counts[loan_account.pk],
                'member_savings_line_count': unassigned_line_counts[savings_account.pk],
                'warning': 'Posted control-account entries without a branch are excluded from branch comparisons.',
            },
            'all_reconciled': bool(results) and all(row['reconciled'] for row in results)
                and all(count == 0 for count in unassigned_line_counts.values()),
            'limitations': [
                'This is a current snapshot, not a historical as-of reconstruction.',
                'Loan principal excludes interest and separately tracked advance receipts.',
                'Opening balances must be represented in the corresponding member and loan subledgers as well as the GL.',
                'Approved write-offs are reflected through reduced installment principal and their posted GL entries.',
            ],
        })


class BankReconciliationReportView(APIView):
    """Read-only branch-scoped bank statement and unmatched GL movement summary."""
    permission_classes = [SBPSPermission]

    def get(self, request):
        date_from, date_to = report_dates(request)
        branch_id = report_branch_id(request)
        statement_lines = BankStatementLine.objects.select_related('bank_account')
        ledger_lines = JournalLine.objects.filter(
            entry__status='posted',
            entry__entry_date__gte=date_from,
            entry__entry_date__lte=date_to,
        ).select_related('account', 'entry')

        if branch_id is not None:
            statement_lines = statement_lines.filter(branch_id=branch_id)
            ledger_lines = ledger_lines.filter(entry__branch_id=branch_id)

        account_id = request.query_params.get('bank_account_id')
        if account_id:
            try:
                account_id = int(account_id)
            except (TypeError, ValueError):
                raise ValidationError({'bank_account_id': 'Provide a valid chart-of-accounts ID.'})
            if not ChartOfAccount.objects.filter(pk=account_id, account_type='asset', is_active=True).exists():
                raise ValidationError({'bank_account_id': 'Select an active asset account.'})
            statement_lines = statement_lines.filter(bank_account_id=account_id)
            ledger_lines = ledger_lines.filter(account_id=account_id)

        account_ids = set(statement_lines.values_list('bank_account_id', flat=True))
        configured_bank_account_id = AccountingSettings.objects.filter(pk=1).values_list('bank_account_id', flat=True).first()
        if configured_bank_account_id:
            account_ids.add(configured_bank_account_id)
        accounts = ChartOfAccount.objects.filter(pk__in=account_ids, account_type='asset').order_by('code')
        results = []
        for account in accounts:
            statement = statement_lines.filter(bank_account=account)
            ledger = ledger_lines.filter(account=account)
            statement_totals = statement.aggregate(
                statement_count=Count('id'),
                matched_count=Count('id', filter=Q(matched_journal_line__isnull=False)),
                statement_total=Sum('amount'),
                matched_total=Sum('amount', filter=Q(matched_journal_line__isnull=False)),
                unmatched_total=Sum('amount', filter=Q(matched_journal_line__isnull=True)),
            )
            unmatched_ledger = ledger.filter(bank_statement_match__isnull=True).aggregate(
                line_count=Count('id'),
                debit_total=Sum('debit'),
                credit_total=Sum('credit'),
            )
            results.append({
                'bank_account_id': account.pk,
                'account_code': account.code,
                'account_name': account.name,
                'statement_line_count': statement_totals['statement_count'] or 0,
                'matched_statement_line_count': statement_totals['matched_count'] or 0,
                'unmatched_statement_line_count': (statement_totals['statement_count'] or 0) - (statement_totals['matched_count'] or 0),
                'statement_net_amount': statement_totals['statement_total'] or Decimal('0.00'),
                'matched_statement_net_amount': statement_totals['matched_total'] or Decimal('0.00'),
                'unmatched_statement_net_amount': statement_totals['unmatched_total'] or Decimal('0.00'),
                'unmatched_gl_line_count': unmatched_ledger['line_count'] or 0,
                'unmatched_gl_net_amount': (unmatched_ledger['debit_total'] or Decimal('0.00')) - (unmatched_ledger['credit_total'] or Decimal('0.00')),
            })

        return Response({
            'report': 'bank-reconciliation-summary',
            'basis': 'statement_rows_matched_one_to_one_to_posted_gl_lines',
            'branch_id': branch_id,
            'date_from': date_from,
            'date_to': date_to,
            'bank_accounts': results,
            'warning': 'This is an operational matching summary, not a bank confirmation or audited reconciliation. Investigate timing differences, fees and omitted statement rows before sign-off.',
        })


class SetupMasterViewSet(viewsets.ModelViewSet):
    """Audited setup maintenance; configuration records are deactivated, not deleted."""
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']

    def perform_create(self, serializer):
        obj = serializer.save()
        record_audit(self.request.user, 'setup.created', obj, {'model': obj.__class__.__name__})

    def perform_update(self, serializer):
        obj = serializer.save()
        record_audit(self.request.user, 'setup.updated', obj, {'model': obj.__class__.__name__})


class DesignationViewSet(SetupMasterViewSet):
    queryset = Designation.objects.all().order_by('code')
    serializer_class = DesignationSerializer


class InvestorViewSet(SetupMasterViewSet):
    queryset = Investor.objects.all().order_by('code')
    serializer_class = InvestorSerializer


class LoanPurposeViewSet(SetupMasterViewSet):
    queryset = LoanPurpose.objects.all().order_by('code')
    serializer_class = LoanPurposeSerializer


class HolidayViewSet(SetupMasterViewSet):
    queryset = Holiday.objects.select_related('branch').all()
    serializer_class = HolidaySerializer
    filterset_fields = ['holiday_date', 'holiday_type', 'branch', 'is_active']


class ProcessConfigViewSet(SetupMasterViewSet):
    queryset = ProcessConfig.objects.all().order_by('key')
    serializer_class = ProcessConfigSerializer


class ApprovalCeilingViewSet(SetupMasterViewSet):
    queryset = ApprovalCeiling.objects.select_related('designation', 'loan_product').all()
    serializer_class = ApprovalCeilingSerializer


class ProductMappingViewSet(SetupMasterViewSet):
    queryset = ProductMapping.objects.select_related('loan_product', 'purpose', 'designation').all()
    serializer_class = ProductMappingSerializer


class AccountMappingViewSet(SetupMasterViewSet):
    queryset = AccountMapping.objects.select_related('loan_product', 'savings_product', 'debit_account', 'credit_account').all()
    serializer_class = AccountMappingSerializer


class ApplicationSettingViewSet(SetupMasterViewSet):
    queryset = ApplicationSetting.objects.all().order_by('key')
    serializer_class = ApplicationSettingSerializer


class FamilyGraceRuleViewSet(SetupMasterViewSet):
    queryset = FamilyGraceRule.objects.select_related('loan_product').all()
    serializer_class = FamilyGraceRuleSerializer


class BranchSamityViewSet(SamityViewSet):
    """Branch-specific Samity view using the same canonical records."""
    def get_queryset(self):
        queryset = super().get_queryset()
        branch_id = self.request.query_params.get('branch')
        if branch_id:
            queryset = queryset.filter(branch_id=branch_id)
        return queryset


class EmployeeViewSet(viewsets.ModelViewSet):
    queryset = StaffProfile.objects.select_related('user', 'branch', 'designation').all().order_by('employee_id', 'user__username')
    serializer_class = StaffProfileSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']
    search_fields = ['employee_id', 'user__username', 'user__first_name', 'user__last_name', 'phone']
    filterset_fields = ['branch', 'role', 'designation', 'employment_status', 'is_active']
    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user)
    def perform_create(self, serializer):
        profile = serializer.save()
        record_audit(self.request.user, 'employee.created', profile, {'employee_id': profile.employee_id})
    def perform_update(self, serializer):
        profile = serializer.save()
        record_audit(self.request.user, 'employee.updated', profile, {'employee_id': profile.employee_id})


class WorkingAreaLogViewSet(viewsets.ModelViewSet):
    queryset = WorkingAreaLog.objects.select_related('employee', 'branch', 'samity', 'reviewed_by').all()
    serializer_class = WorkingAreaLogSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']
    filterset_fields = ['branch', 'samity', 'employee', 'work_date', 'status']
    search_fields = ['area_name', 'activity', 'employee__username', 'samity__code']
    def get_queryset(self):
        queryset = scope_queryset(super().get_queryset(), self.request.user)
        profile = getattr(self.request.user, 'staffprofile', None)
        if profile and profile.role == 'field_officer':
            queryset = queryset.filter(employee=self.request.user)
        return queryset
    def perform_create(self, serializer):
        profile = getattr(self.request.user, 'staffprofile', None)
        if not self.request.user.is_superuser and (not profile or not profile.is_active or profile.employment_status != 'active' or not profile.branch_id):
            raise ValidationError('An active branch-assigned employee profile is required.')
        branch = serializer.validated_data['branch']
        if not self.request.user.is_superuser and profile.branch_id != branch.pk:
            raise ValidationError('You can only record work in your assigned branch.')
        log = serializer.save(employee=self.request.user)
        record_audit(self.request.user, 'working_area_log.created', log, {'work_date': str(log.work_date), 'branch_id': log.branch_id})
    def perform_update(self, serializer):
        if self.get_object().status != 'draft':
            raise ValidationError('Only draft working logs can be edited.')
        log = serializer.save()
        record_audit(self.request.user, 'working_area_log.updated', log, {'work_date': str(log.work_date)})
    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        log = self.get_object()
        if log.status != 'draft':
            raise ValidationError('Only draft working logs can be submitted.')
        if log.employee_id != request.user.id:
            raise ValidationError('Only the employee who created this log can submit it.')
        log.status = 'submitted'
        log.save(update_fields=['status'])
        record_audit(request.user, 'working_area_log.submitted', log)
        return Response(self.get_serializer(log).data)
    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        log = self.get_object()
        if log.status != 'submitted':
            raise ValidationError('Only submitted working logs can be approved.')
        if log.employee_id == request.user.id:
            raise ValidationError('Employees cannot approve their own working logs.')
        log.status = 'approved'
        log.reviewed_by = request.user
        log.reviewed_at = timezone.now()
        log.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
        record_audit(request.user, 'working_area_log.approved', log)
        return Response(self.get_serializer(log).data)


class MemberApprovalViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Member.objects.select_related('branch', 'samity', 'created_by', 'approved_by').filter(approval_status='pending').order_by('created_at')
    serializer_class = MemberSerializer
    permission_classes = [SBPSPermission]
    search_fields = ['member_no', 'full_name', 'phone']
    filterset_fields = ['branch', 'samity', 'gender']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user)


class MemberPassbookAdminViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MemberPassbook.objects.select_related('member', 'stock', 'issued_by').all()
    serializer_class = MemberPassbookSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['member', 'stock', 'status', 'issued_on']
    search_fields = ['member__member_no', 'member__full_name', 'stock__stock_reference']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, 'member__branch_id')


class MemberGroupViewSet(viewsets.ModelViewSet):
    queryset = MemberGroup.objects.select_related('branch', 'samity').all()
    serializer_class = MemberGroupSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['branch', 'samity', 'is_active']
    search_fields = ['code', 'name']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user)
    def perform_create(self, serializer):
        obj = serializer.save(); record_audit(self.request.user, 'member_group.created', obj, {'code': obj.code})
    def perform_update(self, serializer):
        obj = serializer.save(); record_audit(self.request.user, 'member_group.updated', obj, {'code': obj.code})


class MemberCategoryViewSet(viewsets.ModelViewSet):
    queryset = MemberCategory.objects.all().order_by('name')
    serializer_class = MemberCategorySerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['is_active']
    search_fields = ['code', 'name']


class MemberDetailViewSet(viewsets.ModelViewSet):
    queryset = MemberDetail.objects.select_related('member', 'kyc_verified_by').all()
    serializer_class = MemberDetailSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, 'member__branch_id')
    def perform_create(self, serializer):
        obj = serializer.save(); record_audit(self.request.user, 'member_detail.created', obj, {'member_id': obj.member_id})
    def perform_update(self, serializer):
        obj = serializer.save(); record_audit(self.request.user, 'member_detail.updated', obj, {'member_id': obj.member_id})
    @action(detail=True, methods=['post'])
    def verify_kyc(self, request, pk=None):
        obj = self.get_object()
        obj.kyc_verified = True
        obj.kyc_verified_by = request.user
        obj.kyc_verified_at = timezone.now()
        obj.save(update_fields=['kyc_verified', 'kyc_verified_by', 'kyc_verified_at'])
        record_audit(request.user, 'member.kyc_verified', obj, {'member_id': obj.member_id})
        return Response(self.get_serializer(obj).data)


class MemberPassbookStockViewSet(viewsets.ModelViewSet):
    queryset = MemberPassbookStock.objects.select_related('branch', 'created_by').all()
    serializer_class = MemberPassbookStockSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'head', 'options']
    filterset_fields = ['branch', 'received_on']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user)
    def perform_create(self, serializer):
        obj = serializer.save(created_by=self.request.user); record_audit(self.request.user, 'member_passbook_stock.created', obj, {'reference': obj.stock_reference, 'quantity': obj.received_quantity})


class MemberPassbookViewSet(viewsets.ModelViewSet):
    queryset = MemberPassbook.objects.select_related('member', 'stock', 'issued_by').all()
    serializer_class = MemberPassbookSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'head', 'options']
    filterset_fields = ['member', 'stock', 'status', 'issued_on']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, 'member__branch_id')
    @transaction.atomic
    def perform_create(self, serializer):
        stock = MemberPassbookStock.objects.select_for_update().get(pk=serializer.validated_data['stock'].pk)
        if stock.available_quantity <= 0:
            raise ValidationError({'stock': 'No passbooks remain in this stock batch.'})
        obj = serializer.save(issued_by=self.request.user)
        record_audit(self.request.user, 'member_passbook.issued', obj, {'member_id': obj.member_id, 'serial_no': obj.serial_no})


class OnlyMembersInfoViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Member.objects.select_related('branch', 'samity', 'group', 'category').order_by('member_no')
    serializer_class = OnlyMemberInfoSerializer
    permission_classes = [SBPSPermission]
    search_fields = ['member_no', 'full_name', 'phone']
    filterset_fields = ['branch', 'samity', 'status', 'gender', 'approval_status']
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user)


from .models import OpeningBalanceBatch, OpeningBalanceLine
from .serializers import OpeningBalanceBatchSerializer

class OpeningBalanceBatchViewSet(viewsets.ModelViewSet):
    queryset = OpeningBalanceBatch.objects.select_related('branch', 'created_by', 'submitted_by', 'posted_by', 'journal_entry').prefetch_related('lines__account').order_by('-as_of_date', '-created_at')
    serializer_class = OpeningBalanceBatchSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']
    filterset_fields = ['branch', 'as_of_date', 'status']
    search_fields = ['reference', 'branch__name', 'branch__code']
    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, 'branch_id')
    def perform_update(self, serializer):
        batch = serializer.save()
        record_audit(self.request.user, 'opening_balance.updated', batch, {'reference': batch.reference})
    def perform_create(self, serializer):
        batch = serializer.save()
        record_audit(self.request.user, 'opening_balance.created', batch, {'reference': batch.reference, 'branch_id': batch.branch_id})
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def submit(self, request, pk=None):
        batch = OpeningBalanceBatch.objects.select_for_update().get(pk=self.get_object().pk)
        if batch.status != 'draft':
            raise ValidationError('Only draft opening balance batches can be submitted.')
        if batch.created_by_id != request.user.id:
            raise ValidationError('Only the batch creator may submit this opening balance batch.')
        lines = list(batch.lines.select_related('account').all())
        if len(lines) < 2:
            raise ValidationError('At least two account lines are required.')
        if any(not line.account.is_active for line in lines):
            raise ValidationError('Inactive chart-of-account codes cannot be submitted.')
        debit = sum((line.debit for line in lines), Decimal('0.00'))
        credit = sum((line.credit for line in lines), Decimal('0.00'))
        if debit <= 0 or debit != credit:
            raise ValidationError({'totals': f'Opening balances must balance before submission. Debit {debit}; credit {credit}.'})
        batch.status = 'submitted'
        batch.submitted_by = request.user
        batch.submitted_at = timezone.now()
        batch.save(update_fields=['status', 'submitted_by', 'submitted_at'])
        record_audit(request.user, 'opening_balance.submitted', batch, {'debit_total': str(debit), 'credit_total': str(credit)})
        return Response(self.get_serializer(batch).data)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def post(self, request, pk=None):
        batch = OpeningBalanceBatch.objects.select_for_update().get(pk=self.get_object().pk)
        if batch.status != 'submitted':
            raise ValidationError('Only submitted opening balance batches can be posted.')
        if batch.created_by_id == request.user.id or batch.submitted_by_id == request.user.id:
            raise ValidationError('Maker-checker rule: the creator/submitting user cannot post this batch.')
        lines = list(batch.lines.select_related('account').all())
        debit = sum((line.debit for line in lines), Decimal('0.00'))
        credit = sum((line.credit for line in lines), Decimal('0.00'))
        if len(lines) < 2 or debit <= 0 or debit != credit:
            raise ValidationError('The submitted opening balance batch is no longer balanced.')
        if any(not line.account.is_active for line in lines):
            raise ValidationError('Inactive chart-of-account codes cannot be posted.')
        entry = JournalEntry.objects.create(
            branch=batch.branch, voucher_no=f'OB-{batch.branch.code}-{batch.pk:06d}',
            source_reference=f'opening_balance_batch:{batch.pk}', entry_date=batch.as_of_date,
            narration=f'Opening balances {batch.reference}: {batch.narration}'[:2000],
            status='posted', created_by=batch.created_by, posted_by=request.user, posted_at=timezone.now(),
        )
        JournalLine.objects.bulk_create([JournalLine(entry=entry, account=line.account, debit=line.debit, credit=line.credit, description=line.description or f'Opening balance {batch.reference}') for line in lines])
        batch.status = 'posted'
        batch.posted_by = request.user
        batch.posted_at = timezone.now()
        batch.journal_entry = entry
        batch.save(update_fields=['status', 'posted_by', 'posted_at', 'journal_entry'])
        record_audit(request.user, 'opening_balance.posted', batch, {'voucher_no': entry.voucher_no, 'journal_entry_id': entry.pk})
        return Response(self.get_serializer(batch).data)


class MemberOpeningBalanceBatchViewSet(viewsets.ModelViewSet):
    queryset = MemberOpeningBalanceBatch.objects.select_related('branch', 'created_by', 'submitted_by', 'posted_by', 'reconciled_by').prefetch_related('lines__member', 'lines__loan_product', 'lines__savings_product').order_by('-as_of_date', '-created_at')
    serializer_class = MemberOpeningBalanceBatchSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']
    filterset_fields = ['branch', 'as_of_date', 'status']
    search_fields = ['reference', 'branch__name', 'lines__account_no', 'lines__member__member_no']

    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, 'branch_id')

    def perform_create(self, serializer):
        batch = serializer.save()
        record_audit(self.request.user, 'member_opening_balance.created', batch, {'reference': batch.reference, 'branch_id': batch.branch_id, 'line_count': batch.lines.count()})

    def perform_update(self, serializer):
        batch = serializer.save()
        record_audit(self.request.user, 'member_opening_balance.updated', batch, {'reference': batch.reference})

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def submit(self, request, pk=None):
        batch = MemberOpeningBalanceBatch.objects.select_for_update().get(pk=self.get_object().pk)
        if batch.status != 'draft': raise ValidationError('Only draft member opening batches can be submitted.')
        if batch.created_by_id != request.user.id: raise ValidationError('Only the batch creator may submit this batch.')
        lines = list(batch.lines.select_related('member', 'loan_product', 'savings_product'))
        if not lines: raise ValidationError('Add at least one member loan or savings account.')
        account_numbers = [line.account_no for line in lines]
        if len(account_numbers) != len(set(account_numbers)): raise ValidationError('Account numbers must be unique within the batch.')
        for line in lines:
            if line.member.branch_id != batch.branch_id or line.member.status != 'active' or line.member.approval_status != 'approved':
                raise ValidationError(f'Member {line.member.member_no} is not eligible for this branch opening import.')
            if line.account_type == 'loan':
                if not line.loan_product_id or not line.loan_product.is_active or line.principal_outstanding <= 0:
                    raise ValidationError(f'Loan line {line.account_no} has an invalid product or principal.')
                if LoanAccount.objects.filter(account_no=line.account_no).exists(): raise ValidationError(f'Loan account number {line.account_no} already exists.')
                if len(line.schedule) == 0: raise ValidationError(f'Loan line {line.account_no} has no remaining schedule.')
                principal = sum((Decimal(str(item['principal_due'])) for item in line.schedule), Decimal('0.00'))
                interest = sum((Decimal(str(item['interest_due'])) for item in line.schedule), Decimal('0.00'))
                if principal != line.principal_outstanding or interest != line.interest_outstanding:
                    raise ValidationError(f'Loan schedule totals do not match opening balances for {line.account_no}.')
            else:
                if not line.savings_product_id or not line.savings_product.is_active or line.savings_balance <= 0:
                    raise ValidationError(f'Savings line {line.account_no} has an invalid product or balance.')
                if SavingsAccount.objects.filter(account_no=line.account_no).exists(): raise ValidationError(f'Savings account number {line.account_no} already exists.')
        batch.status = 'submitted'
        batch.submitted_by = request.user
        batch.submitted_at = timezone.now()
        batch.save(update_fields=['status', 'submitted_by', 'submitted_at'])
        record_audit(request.user, 'member_opening_balance.submitted', batch, {'line_count': len(lines)})
        return Response(self.get_serializer(batch).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def post(self, request, pk=None):
        batch = MemberOpeningBalanceBatch.objects.select_for_update().get(pk=self.get_object().pk)
        if batch.status != 'submitted': raise ValidationError('Only submitted member opening batches can be posted.')
        if batch.created_by_id == request.user.id or batch.submitted_by_id == request.user.id:
            raise ValidationError('Maker-checker rule: the creator/submitting user cannot post this batch.')
        lines = list(batch.lines.select_for_update())
        now = timezone.now()
        for line in lines:
            if line.account_type == 'loan':
                if LoanAccount.objects.filter(account_no=line.account_no).exists(): raise ValidationError(f'Loan account number {line.account_no} already exists.')
                if line.member.status != 'active' or line.member.approval_status != 'approved' or not line.loan_product.is_active:
                    raise ValidationError(f'Loan line {line.account_no} is no longer eligible.')
                application = LoanApplication.objects.create(
                    member=line.member, product=line.loan_product, requested_amount=line.principal_outstanding,
                    requested_periods=len(line.schedule), purpose=f'Opening balance import {batch.reference}',
                    status='disbursed', applied_by=batch.created_by, reviewed_by=request.user,
                    reviewed_at=now, review_note='Created by controlled member opening balance import.',
                )
                loan = LoanAccount.objects.create(
                    application=application, account_no=line.account_no,
                    principal_amount=line.principal_outstanding, total_interest=line.interest_outstanding,
                    disbursed_on=line.disbursed_on, status='active',
                )
                installments = []
                for number, item in enumerate(line.schedule, start=1):
                    installments.append(Installment(
                        loan=loan, number=number, due_date=date.fromisoformat(item['due_date']),
                        principal_due=Decimal(str(item['principal_due'])), interest_due=Decimal(str(item['interest_due'])),
                    ))
                Installment.objects.bulk_create(installments)
                line.loan_account = loan
            else:
                if SavingsAccount.objects.filter(account_no=line.account_no).exists(): raise ValidationError(f'Savings account number {line.account_no} already exists.')
                if line.member.status != 'active' or line.member.approval_status != 'approved' or not line.savings_product.is_active:
                    raise ValidationError(f'Savings line {line.account_no} is no longer eligible.')
                account = SavingsAccount.objects.create(member=line.member, product=line.savings_product, account_no=line.account_no, opened_on=line.opened_on, status='active')
                SavingsTransaction.objects.create(
                    account=account, transaction_no=f'MOB-{batch.pk:06d}-{line.pk:06d}',
                    transaction_type='deposit', amount=line.savings_balance, transaction_date=batch.as_of_date,
                    channel='other', reference=f'Opening balance {batch.reference}', received_by=request.user,
                )
                line.savings_account = account
            line.save(update_fields=['loan_account', 'savings_account'])
        batch.status = 'posted'
        batch.posted_by = request.user
        batch.posted_at = now
        batch.save(update_fields=['status', 'posted_by', 'posted_at'])
        record_audit(request.user, 'member_opening_balance.posted', batch, {'line_count': len(lines), 'loan_accounts': sum(1 for x in lines if x.account_type == 'loan'), 'savings_accounts': sum(1 for x in lines if x.account_type == 'savings'), 'gl_journal_created': False})
        return Response(self.get_serializer(batch).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reconcile(self, request, pk=None):
        batch = MemberOpeningBalanceBatch.objects.select_for_update().get(pk=self.get_object().pk)
        if batch.status != 'posted': raise ValidationError('Only posted member opening batches can be reconciled.')
        settings_row = AccountingSettings.objects.first()
        if not settings_row: raise ValidationError('Configure AccountingSettings before reconciling member subledgers.')
        loan_gl_lines = JournalLine.objects.filter(entry__branch=batch.branch, entry__status='posted', entry__entry_date__lte=batch.as_of_date, account=settings_row.loan_receivable_account)
        savings_gl_lines = JournalLine.objects.filter(entry__branch=batch.branch, entry__status='posted', entry__entry_date__lte=batch.as_of_date, account=settings_row.member_savings_liability_account)
        loan_gl = sum((x.debit - x.credit for x in loan_gl_lines), Decimal('0.00'))
        savings_gl = sum((x.credit - x.debit for x in savings_gl_lines), Decimal('0.00'))
        loan_subledger = Decimal('0.00')
        for loan in LoanAccount.objects.filter(application__member__branch=batch.branch, disbursed_on__lte=batch.as_of_date).prefetch_related('installments'):
            for installment in loan.installments.all():
                paid = RepaymentAllocation.objects.filter(installment=installment, repayment__received_on__lte=batch.as_of_date).aggregate(total=Sum('principal_amount'))['total'] or Decimal('0.00')
                loan_subledger += installment.principal_due - paid
        savings_subledger = Decimal('0.00')
        for account in SavingsAccount.objects.filter(member__branch=batch.branch, opened_on__lte=batch.as_of_date).prefetch_related('transactions'):
            for txn in account.transactions.filter(transaction_date__lte=batch.as_of_date):
                savings_subledger += txn.amount if txn.transaction_type in ('deposit', 'interest') else -txn.amount
        result = {
            'as_of_date': batch.as_of_date.isoformat(),
            'loan_principal_subledger': str(loan_subledger), 'loan_receivable_gl': str(loan_gl), 'loan_difference': str(loan_subledger - loan_gl),
            'member_savings_subledger': str(savings_subledger), 'savings_liability_gl': str(savings_gl), 'savings_difference': str(savings_subledger - savings_gl),
            'loan_interest_outstanding_in_schedule_not_in_gl_control': str(sum((x.interest_outstanding for x in batch.lines.filter(account_type='loan')), Decimal('0.00'))),
        }
        if loan_subledger != loan_gl or savings_subledger != savings_gl:
            raise ValidationError({'reconciliation': 'Member subledger totals do not match the branch GL control accounts. Correct the opening GL or subledger before marking reconciled.', 'result': result})
        batch.status = 'reconciled'
        batch.reconciled_by = request.user
        batch.reconciled_at = timezone.now()
        batch.reconciliation = result
        batch.save(update_fields=['status', 'reconciled_by', 'reconciled_at', 'reconciliation'])
        record_audit(request.user, 'member_opening_balance.reconciled', batch, result)
        return Response(self.get_serializer(batch).data)



class RecoveryFollowUpViewSet(viewsets.ModelViewSet):
    queryset = RecoveryFollowUp.objects.select_related('loan__application__member','officer').all()
    serializer_class = RecoveryFollowUpSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get','post','put','patch','head','options']
    filterset_fields = ['loan','follow_up_date','method','outcome','officer']
    search_fields = ['loan__account_no','loan__application__member__member_no','loan__application__member__full_name','notes']
    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='loan__application__member__branch_id')
    def perform_create(self, serializer):
        item = serializer.save(officer=self.request.user)
        record_audit(self.request.user, 'loan.recovery_followup_recorded', item, {'loan':item.loan.account_no,'outcome':item.outcome,'follow_up_date':item.follow_up_date.isoformat()})
    def perform_update(self, serializer):
        item = serializer.save()
        record_audit(self.request.user, 'loan.recovery_followup_updated', item, {'loan':item.loan.account_no,'outcome':item.outcome})


class LoanRescheduleRequestViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LoanRescheduleRequest.objects.select_related('loan__application__member','requested_by','approved_by','rejected_by').all()
    serializer_class = LoanRescheduleRequestSerializer
    permission_classes = [SBPSPermission]
    filterset_fields = ['loan','status','effective_on']
    search_fields = ['reference','loan__account_no','loan__application__member__member_no']
    def get_queryset(self):
        return scope_queryset(super().get_queryset(), self.request.user, relation='loan__application__member__branch_id')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        form = LoanRescheduleCreateSerializer(data=request.data, context={'request':request})
        form.is_valid(raise_exception=True)
        data = form.validated_data
        loan = LoanAccount.objects.select_for_update().select_related('application__member').get(pk=data['loan'].pk)
        if LoanRescheduleRequest.objects.filter(reference=data['reference']).exists():
            raise ValidationError({'reference':'This reschedule reference is already used.'})
        if LoanRescheduleRequest.objects.filter(loan=loan,status='pending').exists():
            raise ValidationError({'loan':'Resolve the existing pending reschedule request first.'})
        installments = list(Installment.objects.select_for_update().filter(loan=loan).exclude(status='paid').order_by('due_date','number'))
        proposed = data['proposed_schedule']
        if len(proposed) != len(installments) or [row['installment_id'] for row in proposed] != [row.pk for row in installments]:
            raise ValidationError({'proposed_schedule':'Include every unpaid installment exactly once; paid installments cannot be rescheduled.'})
        principal_total = sum((row.principal_due-row.principal_paid for row in installments), Decimal('0.00'))
        interest_total = sum((row.interest_due-row.interest_paid for row in installments), Decimal('0.00'))
        if sum((row['remaining_principal'] for row in proposed), Decimal('0.00')) != principal_total:
            raise ValidationError({'proposed_schedule':'Rescheduling must preserve the total outstanding principal.'})
        if sum((row['remaining_interest'] for row in proposed), Decimal('0.00')) != interest_total:
            raise ValidationError({'proposed_schedule':'Rescheduling must preserve the total outstanding interest; use a separately approved rebate for concessions.'})
        by_id = {row.pk:row for row in installments}
        previous = []
        normalized = []
        for item in proposed:
            current = by_id[item['installment_id']]
            previous.append({'installment_id':current.pk,'due_date':current.due_date.isoformat(),'principal_due':str(current.principal_due),'interest_due':str(current.interest_due),'principal_paid':str(current.principal_paid),'interest_paid':str(current.interest_paid)})
            normalized.append({'installment_id':current.pk,'due_date':item['due_date'].isoformat(),'remaining_principal':str(item['remaining_principal']),'remaining_interest':str(item['remaining_interest'])})
        reschedule = LoanRescheduleRequest.objects.create(
            loan=loan, reference=data['reference'], reason=data['reason'], effective_on=data['effective_on'],
            previous_schedule=previous, proposed_schedule=normalized, requested_by=request.user,
        )
        record_audit(request.user,'loan.reschedule_requested',reschedule,{'reference':reschedule.reference,'installments':len(normalized),'reason':reschedule.reason})
        return Response(self.get_serializer(reschedule).data,status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        reschedule = LoanRescheduleRequest.objects.select_for_update().select_related('loan__application__member').get(pk=self.get_object().pk)
        if reschedule.status != 'pending':
            raise ValidationError('Only pending reschedule requests can be approved.')
        if reschedule.requested_by_id == request.user.id:
            raise ValidationError('The requester cannot approve their own reschedule.')
        loan = LoanAccount.objects.select_for_update().get(pk=reschedule.loan_id)
        if loan.status != 'active':
            raise ValidationError('Only active loans can be rescheduled.')
        installments = {row.pk:row for row in Installment.objects.select_for_update().filter(loan=loan).exclude(status='paid')}
        if set(installments) != {row['installment_id'] for row in reschedule.previous_schedule}:
            raise ValidationError('The unpaid installment set changed after the request; submit a new reschedule.')
        for before in reschedule.previous_schedule:
            row = installments[before['installment_id']]
            current = {'due_date':row.due_date.isoformat(),'principal_due':str(row.principal_due),'interest_due':str(row.interest_due),'principal_paid':str(row.principal_paid),'interest_paid':str(row.interest_paid)}
            if current != {key:before[key] for key in current}:
                raise ValidationError('The loan schedule or collections changed after this request; submit a new reschedule.')
        for proposed in reschedule.proposed_schedule:
            row = installments[proposed['installment_id']]
            row.due_date = date.fromisoformat(proposed['due_date'])
            row.principal_due = row.principal_paid + Decimal(proposed['remaining_principal'])
            row.interest_due = row.interest_paid + Decimal(proposed['remaining_interest'])
            row.status = 'partial' if row.principal_paid or row.interest_paid else 'pending'
            row.save(update_fields=['due_date','principal_due','interest_due','status'])
        reschedule.status='approved'; reschedule.approved_by=request.user; reschedule.approved_at=timezone.now()
        reschedule.save(update_fields=['status','approved_by','approved_at'])
        record_audit(request.user,'loan.reschedule_approved',reschedule,{'reference':reschedule.reference,'schedule':reschedule.proposed_schedule})
        return Response(self.get_serializer(reschedule).data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        reschedule = LoanRescheduleRequest.objects.select_for_update().get(pk=self.get_object().pk)
        if reschedule.status != 'pending':
            raise ValidationError('Only pending reschedule requests can be rejected.')
        if reschedule.requested_by_id == request.user.id:
            raise ValidationError('The requester cannot reject their own reschedule.')
        reason = str(request.data.get('reason','')).strip()
        if not reason:
            raise ValidationError({'reason':'A rejection reason is required.'})
        reschedule.status='rejected'; reschedule.rejected_by=request.user; reschedule.rejected_at=timezone.now(); reschedule.rejection_reason=reason[:2000]
        reschedule.save(update_fields=['status','rejected_by','rejected_at','rejection_reason'])
        record_audit(request.user,'loan.reschedule_rejected',reschedule,{'reason':reschedule.rejection_reason})
        return Response(self.get_serializer(reschedule).data)



class CollectionTargetViewSet(viewsets.ModelViewSet):
    queryset = CollectionTarget.objects.select_related('branch','officer','created_by').all()
    serializer_class = CollectionTargetSerializer
    permission_classes = [SBPSPermission]
    http_method_names = ['get','post','put','patch','head','options']
    filterset_fields = ['branch','officer','period_start','period_end']
    def get_queryset(self):
        qs = super().get_queryset()
        allowed = staff_branch(self.request.user)
        if allowed is False:
            return qs.none()
        if allowed is not None:
            qs = qs.filter(branch_id=allowed)
        requested = self.request.query_params.get('branch_id')
        if requested:
            qs = qs.filter(branch_id=requested)
        return qs
    def perform_create(self, serializer):
        item = serializer.save(created_by=self.request.user)
        record_audit(self.request.user,'collection.target_created',item,{'branch_id':item.branch_id,'officer_id':item.officer_id,'period_start':item.period_start.isoformat(),'period_end':item.period_end.isoformat()})
    def perform_update(self, serializer):
        item = serializer.save()
        record_audit(self.request.user,'collection.target_updated',item,{'branch_id':item.branch_id,'officer_id':item.officer_id})


class RecoveryPerformanceReportView(APIView):
    permission_classes = [SBPSPermission]
    def get(self, request):
        date_from,date_to = report_dates(request)
        branch_id = report_branch_id(request)
        officer_id = request.query_params.get('officer_id')
        profiles = StaffProfile.objects.filter(is_active=True,employment_status='active').select_related('user','branch')
        if branch_id is not None:
            profiles = profiles.filter(branch_id=branch_id)
        if officer_id:
            profiles = profiles.filter(user_id=officer_id)
        officers = {p.user_id:p for p in profiles}
        repayments = Repayment.objects.filter(received_on__range=(date_from,date_to),loan__application__member__branch_id__in=[p.branch_id for p in profiles if p.branch_id is not None]).values('received_by_id').annotate(total=Sum('amount'),count=Count('id'))
        savings = SavingsTransaction.objects.filter(transaction_date__range=(date_from,date_to),transaction_type='deposit',account__member__branch_id__in=[p.branch_id for p in profiles if p.branch_id is not None]).values('received_by_id').annotate(total=Sum('amount'),count=Count('id'))
        # Organization-wide users are included only when the caller has organization-wide reporting access.
        if branch_id is None and request.user.is_superuser:
            repayments = Repayment.objects.filter(received_on__range=(date_from,date_to)).values('received_by_id').annotate(total=Sum('amount'),count=Count('id'))
            savings = SavingsTransaction.objects.filter(transaction_date__range=(date_from,date_to),transaction_type='deposit').values('received_by_id').annotate(total=Sum('amount'),count=Count('id'))
        repayment_totals = {x['received_by_id']:x for x in repayments}
        savings_totals = {x['received_by_id']:x for x in savings}
        followups = RecoveryFollowUp.objects.filter(follow_up_date__range=(date_from,date_to),officer_id__in=officers.keys())
        followup_totals = {x['officer_id']:x for x in followups.values('officer_id').annotate(count=Count('id'),visits=Count('id',filter=Q(method='visit')),promises=Count('id',filter=Q(outcome='promise_to_pay')),promise_amount=Sum('promise_amount'))}
        targets = CollectionTarget.objects.filter(period_start__lte=date_to,period_end__gte=date_from)
        if branch_id is not None:
            targets = targets.filter(branch_id=branch_id)
        if officer_id:
            targets = targets.filter(officer_id=officer_id)
        target_by_officer = {}
        for target in targets.select_related('branch','officer'):
            row = target_by_officer.setdefault(target.officer_id,{'loan_target':Decimal('0.00'),'savings_target':Decimal('0.00'),'visit_target':0,'target_periods':[]})
            row['loan_target'] += target.loan_collection_target
            row['savings_target'] += target.savings_collection_target
            row['visit_target'] += target.member_visit_target
            row['target_periods'].append({'branch_id':target.branch_id,'period_start':target.period_start,'period_end':target.period_end})
        rows=[]
        all_ids=set(officers)|set(target_by_officer)|set(repayment_totals)|set(savings_totals)|set(followup_totals)
        for uid in sorted(all_ids):
            profile=officers.get(uid)
            loan_actual=repayment_totals.get(uid,{}).get('total') or Decimal('0.00')
            savings_actual=savings_totals.get(uid,{}).get('total') or Decimal('0.00')
            follow=followup_totals.get(uid,{})
            target=target_by_officer.get(uid,{})
            loan_target=target.get('loan_target',Decimal('0.00'))
            savings_target=target.get('savings_target',Decimal('0.00'))
            visit_target=target.get('visit_target',0)
            rows.append({
                'officer_id':uid,'officer_name':profile.user.get_full_name() or profile.user.get_username() if profile else get_user_model().objects.get(pk=uid).get_username(),
                'branch_id':profile.branch_id if profile else None,'branch_name':profile.branch.name if profile and profile.branch else None,
                'loan_collection_target':loan_target,'loan_collection_actual':loan_actual,
                'loan_target_achievement_percent':(loan_actual*Decimal('100')/loan_target).quantize(Decimal('0.01')) if loan_target else None,
                'savings_collection_target':savings_target,'savings_collection_actual':savings_actual,
                'savings_target_achievement_percent':(savings_actual*Decimal('100')/savings_target).quantize(Decimal('0.01')) if savings_target else None,
                'member_visit_target':visit_target,'member_visits_completed':follow.get('visits',0),'follow_ups_completed':follow.get('count',0),
                'payment_promises':follow.get('promises',0),'promised_amount':follow.get('promise_amount') or Decimal('0.00'),
                'loan_receipt_count':repayment_totals.get(uid,{}).get('count',0),'savings_deposit_count':savings_totals.get(uid,{}).get('count',0),
                'target_periods':target.get('target_periods',[]),
            })
        overdue = Installment.objects.filter(due_date__lte=date_to,loan__status='active')
        if branch_id is not None:
            overdue=overdue.filter(loan__application__member__branch_id=branch_id)
        overdue=overdue.exclude(status='paid')
        overdue_amount=Decimal('0.00'); overdue_loans=set(); overdue_members=set(); ageing={'1_30':Decimal('0.00'),'31_60':Decimal('0.00'),'61_90':Decimal('0.00'),'over_90':Decimal('0.00')}
        for inst in overdue.select_related('loan'):
            outstanding=inst.outstanding
            if outstanding <= 0: continue
            overdue_amount += outstanding; overdue_loans.add(inst.loan_id); overdue_members.add(inst.loan.application.member_id)
            days=(date_to-inst.due_date).days
            bucket='1_30' if days <= 30 else '31_60' if days <= 60 else '61_90' if days <= 90 else 'over_90'
            ageing[bucket]+=outstanding
        return Response({'report':'recovery-performance','date_from':date_from,'date_to':date_to,'branch_id':branch_id,'officers':rows,'portfolio_overdue':{'loan_count':len(overdue_loans),'member_count':len(overdue_members),'outstanding_amount':overdue_amount,'ageing':ageing},'basis':'repayments and savings deposits attributed to transaction receiver; visits attributed to recorded follow-up officer; target periods included when overlapping report dates'})



class PortfolioRiskReportView(APIView):
    """Portfolio-at-risk report using unpaid scheduled installments and principal exposure."""
    permission_classes = [SBPSPermission]

    def get(self, request):
        _, default_as_of = report_dates(request)
        as_of = parse_date(request.query_params.get('as_of') or request.query_params.get('date_to') or default_as_of.isoformat())
        if not as_of:
            raise ValidationError({'as_of':'Provide a valid as_of date in YYYY-MM-DD format.'})
        branch_id = report_branch_id(request)
        loans = LoanAccount.objects.filter(status='active').select_related(
            'application__member__branch','application__member__samity','application__product'
        ).prefetch_related('installments')
        if branch_id is not None:
            loans = loans.filter(application__member__branch_id=branch_id)
        filters = {
            'samity_id':('application__member__samity_id',),
            'member_id':('application__member_id',),
            'product_id':('application__product_id',),
            'loan_account_id':('pk',),
            'officer_id':('application__applied_by_id',),
        }
        for parameter, (field,) in filters.items():
            value = request.query_params.get(parameter)
            if value:
                loans = loans.filter(**{field:value})

        zero = Decimal('0.00')
        totals = {
            'gross_principal_outstanding':zero,'gross_interest_outstanding':zero,
            'overdue_principal':zero,'overdue_interest':zero,'overdue_total':zero,
            'loan_count':0,'member_count':0,
        }
        par = {threshold:{'loan_count':0,'principal_at_risk':zero,'percentage':None} for threshold in (1,30,60,90)}
        classifications = {
            'current':{'loan_count':0,'principal_outstanding':zero},
            '1_29_days':{'loan_count':0,'principal_outstanding':zero},
            '30_59_days':{'loan_count':0,'principal_outstanding':zero},
            '60_89_days':{'loan_count':0,'principal_outstanding':zero},
            '90_plus_days':{'loan_count':0,'principal_outstanding':zero},
        }
        ageing = {
            '1_29_days':{'principal':zero,'interest':zero,'total':zero},
            '30_59_days':{'principal':zero,'interest':zero,'total':zero},
            '60_89_days':{'principal':zero,'interest':zero,'total':zero},
            '90_plus_days':{'principal':zero,'interest':zero,'total':zero},
        }
        samity_breakdown = {}
        loan_rows = []
        member_ids = set()
        for loan in loans:
            schedule = list(loan.installments.all())
            principal_outstanding = sum((max(row.principal_due-row.principal_paid,zero) for row in schedule),zero)
            interest_outstanding = sum((max(row.interest_due-row.interest_paid,zero) for row in schedule),zero)
            if principal_outstanding <= 0 and interest_outstanding <= 0:
                continue
            overdue_rows = [row for row in schedule if row.due_date < as_of and row.outstanding > 0]
            days_past_due = max(((as_of-row.due_date).days for row in overdue_rows),default=0)
            member = loan.application.member
            member_ids.add(member.pk)
            totals['loan_count'] += 1
            totals['gross_principal_outstanding'] += principal_outstanding
            totals['gross_interest_outstanding'] += interest_outstanding
            if days_past_due == 0:
                classification='current'
            elif days_past_due < 30:
                classification='1_29_days'
            elif days_past_due < 60:
                classification='30_59_days'
            elif days_past_due < 90:
                classification='60_89_days'
            else:
                classification='90_plus_days'
            classifications[classification]['loan_count'] += 1
            classifications[classification]['principal_outstanding'] += principal_outstanding
            overdue_principal = sum((max(row.principal_due-row.principal_paid,zero) for row in overdue_rows),zero)
            overdue_interest = sum((max(row.interest_due-row.interest_paid,zero) for row in overdue_rows),zero)
            totals['overdue_principal'] += overdue_principal
            totals['overdue_interest'] += overdue_interest
            totals['overdue_total'] += overdue_principal+overdue_interest
            if days_past_due:
                bucket = '1_29_days' if days_past_due < 30 else '30_59_days' if days_past_due < 60 else '60_89_days' if days_past_due < 90 else '90_plus_days'
                ageing[bucket]['principal'] += overdue_principal
                ageing[bucket]['interest'] += overdue_interest
                ageing[bucket]['total'] += overdue_principal+overdue_interest
            for threshold in (1,30,60,90):
                if days_past_due >= threshold:
                    par[threshold]['loan_count'] += 1
                    par[threshold]['principal_at_risk'] += principal_outstanding
            samity = member.samity
            group_key = str(samity.pk) if samity else 'unassigned'
            group = samity_breakdown.setdefault(group_key,{
                'samity_id':samity.pk if samity else None,
                'samity_name':samity.name if samity else 'Unassigned',
                'loan_count':0,'principal_outstanding':zero,'principal_at_risk_30':zero,
                'principal_at_risk_60':zero,'principal_at_risk_90':zero,
            })
            group['loan_count'] += 1
            group['principal_outstanding'] += principal_outstanding
            if days_past_due >= 30: group['principal_at_risk_30'] += principal_outstanding
            if days_past_due >= 60: group['principal_at_risk_60'] += principal_outstanding
            if days_past_due >= 90: group['principal_at_risk_90'] += principal_outstanding
            if request.query_params.get('include_loans','').lower() in ('1','true','yes'):
                loan_rows.append({
                    'loan_account_id':loan.pk,'account_no':loan.account_no,
                    'member_id':member.pk,'member_no':member.member_no,'member_name':member.full_name,
                    'branch_id':member.branch_id,'branch_name':member.branch.name,
                    'samity_id':samity.pk if samity else None,'samity_name':samity.name if samity else None,
                    'product_id':loan.application.product_id,'product_name':loan.application.product.name,
                    'principal_outstanding':principal_outstanding,'interest_outstanding':interest_outstanding,
                    'overdue_principal':overdue_principal,'overdue_interest':overdue_interest,
                    'days_past_due':days_past_due,'risk_classification':classification,
                })
        totals['member_count'] = len(member_ids)
        denominator = totals['gross_principal_outstanding']
        for threshold in par:
            exposure = par[threshold]['principal_at_risk']
            par[threshold]['percentage'] = (exposure*Decimal('100')/denominator).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP) if denominator else None
        return Response({
            'report':'portfolio-risk-and-par','as_of':as_of,'branch_id':branch_id,
            'definition':'PAR threshold numerator is the full outstanding principal of each active loan with at least one unpaid installment overdue by the threshold number of days; denominator is gross outstanding principal of active loans.',
            'portfolio':totals,'par':{f'par{threshold}':values for threshold,values in par.items()},
            'risk_classification':classifications,'overdue_ageing':ageing,
            'samity_breakdown':sorted(samity_breakdown.values(),key=lambda row:row['samity_name']),
            'loans':loan_rows if request.query_params.get('include_loans','').lower() in ('1','true','yes') else None,
            'loan_detail_included':request.query_params.get('include_loans','').lower() in ('1','true','yes'),
            'caveat':'Operational portfolio-quality analysis only. It does not calculate regulatory loan-loss provisions or official MRA/PKSF classification without approved policy mappings.'
        })


class LoanProvisioningView(APIView):
    """Policy setup, independent approval, and immutable loan provision snapshots."""
    permission_classes = [IsAuthenticated]

    def _role(self, user):
        if user.is_superuser: return 'admin'
        profile = getattr(user, 'staffprofile', None)
        if not profile or not profile.is_active or profile.employment_status != 'active': return None
        return profile.role

    def _branch(self, user):
        if user.is_superuser: return None
        profile = getattr(user, 'staffprofile', None)
        if not profile or not profile.is_active or profile.employment_status != 'active': return False
        if profile.branch_id is None and profile.role not in ('admin','manager'): return False
        return profile.branch_id

    def get(self, request, run_id=None):
        role = self._role(request.user)
        if role not in {'admin','manager','accountant','auditor'}:
            return Response({'detail':'Not permitted.'}, status=403)
        if run_id:
            run = get_object_or_404(LoanProvisionRun.objects.select_related('policy','branch').prefetch_related('lines'), pk=run_id)
            allowed = self._branch(request.user)
            if allowed is False or (allowed is not None and run.branch_id != allowed):
                return Response({'detail':'Not permitted for this branch.'}, status=403)
            return Response(self._run_data(run))
        policies = LoanProvisionPolicy.objects.all()
        return Response([{'id':p.id,'reference':p.reference,'name':p.name,'effective_from':p.effective_from,'rules':p.rules,'status':p.status,'requested_by':p.requested_by_id,'approved_by':p.approved_by_id} for p in policies])

    def post(self, request, policy_id=None):
        role = self._role(request.user)
        if role not in {'admin','accountant'}:
            return Response({'detail':'Only administrators or accountants may configure provisioning.'}, status=403)
        if policy_id and request.data.get('action') == 'approve':
            with transaction.atomic():
                policy = LoanProvisionPolicy.objects.select_for_update().get(pk=policy_id)
                if policy.status != 'pending':
                    raise ValidationError('Only pending policies can be approved.')
                if policy.requested_by_id == request.user.id:
                    raise ValidationError('The policy creator cannot approve their own policy.')
                policy.status='approved'; policy.approved_by=request.user; policy.approved_at=timezone.now()
                policy.save(update_fields=['status','approved_by','approved_at'])
                record_audit(request.user,'loan.provision_policy_approved',policy,{'reference':policy.reference})
            return Response({'id':policy.id,'status':policy.status,'approved_by':policy.approved_by_id})
        if policy_id and request.data.get('action') == 'reject':
            reason=str(request.data.get('reason','')).strip()
            if not reason: raise ValidationError({'reason':'A rejection reason is required.'})
            with transaction.atomic():
                policy=LoanProvisionPolicy.objects.select_for_update().get(pk=policy_id)
                if policy.status != 'pending': raise ValidationError('Only pending policies can be rejected.')
                if policy.requested_by_id == request.user.id: raise ValidationError('The policy creator cannot reject their own policy.')
                policy.status='rejected'; policy.rejected_by=request.user; policy.rejected_at=timezone.now(); policy.rejection_reason=reason
                policy.save(update_fields=['status','rejected_by','rejected_at','rejection_reason'])
                record_audit(request.user,'loan.provision_policy_rejected',policy,{'reference':policy.reference,'reason':reason})
            return Response({'id':policy.id,'status':policy.status})
        if policy_id:
            return Response({'detail':'Unsupported policy action.'},status=400)
        if request.data.get('action') == 'run':
            return self._create_run(request, role)
        data=request.data
        rules=data.get('rules')
        if not isinstance(rules,list) or not rules:
            raise ValidationError({'rules':'Provide at least one DPD rate band.'})
        normalized=[]
        previous_max=-1
        for index,rule in enumerate(rules):
            try:
                minimum=int(rule['min_dpd']); maximum=rule.get('max_dpd')
                maximum=None if maximum in (None,'') else int(maximum)
                rate=Decimal(str(rule['rate_percent']))
            except (KeyError,TypeError,ValueError,ArithmeticError):
                raise ValidationError({'rules':f'Invalid rule at position {index+1}.'})
            if minimum < 0 or (maximum is not None and maximum < minimum) or rate < 0 or rate > 100:
                raise ValidationError({'rules':'DPD bands must be nonnegative, ordered, and rates between 0 and 100.'})
            if minimum <= previous_max:
                raise ValidationError({'rules':'DPD bands must not overlap and must be ordered.'})
            if index and normalized[-1]['max_dpd'] is None:
                raise ValidationError({'rules':'An open-ended band must be the final band.'})
            normalized.append({'min_dpd':minimum,'max_dpd':maximum,'rate_percent':str(rate)})
            previous_max=maximum if maximum is not None else 10**9
        if normalized[0]['min_dpd'] != 0 or normalized[-1]['max_dpd'] is not None:
            raise ValidationError({'rules':'Bands must start at day 0 and end with an open-ended max_dpd=null band.'})
        policy=LoanProvisionPolicy.objects.create(
            name=str(data.get('name','')).strip(), reference=str(data.get('reference','')).strip(),
            effective_from=data.get('effective_from'), rules=normalized, notes=str(data.get('notes','')),
            status='pending', requested_by=request.user,
        )
        if not policy.name or not policy.reference:
            raise ValidationError({'name':'Name and reference are required.'})
        record_audit(request.user,'loan.provision_policy_created',policy,{'reference':policy.reference,'rules':normalized})
        return Response({'id':policy.id,'reference':policy.reference,'status':policy.status,'rules':policy.rules},status=201)

    @transaction.atomic
    def _create_run(self, request, role):
        if role not in {'admin','accountant'}:
            return Response({'detail':'Only administrators or accountants may generate provision runs.'},status=403)
        policy=get_object_or_404(LoanProvisionPolicy.objects.select_for_update(),pk=request.data.get('policy_id'),status='approved')
        as_of=request.data.get('as_of')
        try: as_of=date.fromisoformat(as_of) if as_of else timezone.localdate()
        except (TypeError,ValueError): raise ValidationError({'as_of':'Use YYYY-MM-DD.'})
        if as_of < policy.effective_from: raise ValidationError({'as_of':'Date is before the policy effective date.'})
        allowed=self._branch(request.user)
        if allowed is False: return Response({'detail':'No authorized branch.'},status=403)
        branch_id=request.data.get('branch_id')
        if allowed is not None:
            if branch_id and str(branch_id) != str(allowed): return Response({'detail':'Cannot generate another branch.'},status=403)
            branch_id=allowed
        else:
            branch_id=int(branch_id) if branch_id else None
        branch=Branch.objects.filter(pk=branch_id).first() if branch_id else None
        if branch_id and not branch: raise ValidationError({'branch_id':'Unknown branch.'})
        run,created=LoanProvisionRun.objects.get_or_create(policy=policy,branch=branch,as_of=as_of,defaults={'created_by':request.user})
        if not created: return Response(self._run_data(run),status=200)
        rules=policy.rules
        loans=LoanAccount.objects.filter(status='active').select_related('application__member__branch').prefetch_related('installments')
        if branch: loans=loans.filter(application__member__branch=branch)
        totals_principal=Decimal('0.00'); totals_provision=Decimal('0.00'); count=0
        for loan in loans:
            principal=Decimal('0.00'); interest=Decimal('0.00'); dpd=0
            for inst in loan.installments.all():
                p=max(Decimal('0.00'),inst.principal_due-inst.principal_paid)
                i=max(Decimal('0.00'),inst.interest_due-inst.interest_paid)
                principal += p; interest += i
                if inst.due_date < as_of and (p+i)>0:
                    dpd=max(dpd,(as_of-inst.due_date).days)
            if principal <= 0: continue
            selected=next((r for r in rules if dpd >= r['min_dpd'] and (r['max_dpd'] is None or dpd <= r['max_dpd'])),None)
            if selected is None: raise ValidationError({'rules':f'No provision band covers {dpd} days past due.'})
            rate=Decimal(selected['rate_percent'])
            amount=(principal*rate/Decimal('100')).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
            member=loan.application.member
            LoanProvisionLine.objects.create(run=run,loan=loan,member_no=member.member_no,member_name=member.full_name,account_no=loan.account_no,days_past_due=dpd,risk_band=f"{selected['min_dpd']}+" if selected['max_dpd'] is None else f"{selected['min_dpd']}-{selected['max_dpd']}",rate_percent=rate,principal_outstanding=principal,interest_outstanding=interest,provision_amount=amount)
            totals_principal += principal; totals_provision += amount; count += 1
        run.loan_count=count; run.principal_outstanding=totals_principal; run.required_provision=totals_provision
        run.save(update_fields=['loan_count','principal_outstanding','required_provision'])
        record_audit(request.user,'loan.provision_run_finalized',run,{'policy':policy.reference,'as_of':as_of.isoformat(),'loans':count,'required_provision':str(totals_provision)})
        return Response(self._run_data(run),status=201)

    def _run_data(self,run):
        return {'id':run.id,'policy_id':run.policy_id,'policy_reference':run.policy.reference,'branch_id':run.branch_id,'as_of':run.as_of,'status':run.status,'loan_count':run.loan_count,'principal_outstanding':run.principal_outstanding,'required_provision':run.required_provision,'created_by':run.created_by_id,'created_at':run.created_at,'lines':[{'loan_id':x.loan_id,'account_no':x.account_no,'member_no':x.member_no,'member_name':x.member_name,'days_past_due':x.days_past_due,'risk_band':x.risk_band,'rate_percent':x.rate_percent,'principal_outstanding':x.principal_outstanding,'interest_outstanding':x.interest_outstanding,'provision_amount':x.provision_amount} for x in run.lines.all()]}


class LoanInsuranceView(APIView):
    """Insurance products, loan cover enrolments and maker-checker claim workflow."""
    permission_classes = [IsAuthenticated]

    def _role(self,user):
        if user.is_superuser: return 'admin'
        profile=getattr(user,'staffprofile',None)
        return profile.role if profile and profile.is_active and profile.employment_status == 'active' else None

    def _branch(self,user):
        if user.is_superuser: return None
        profile=getattr(user,'staffprofile',None)
        if not profile or not profile.is_active or profile.employment_status != 'active': return False
        if profile.branch_id is None and profile.role not in ('admin','manager'): return False
        return profile.branch_id

    def _allowed(self,user,loan):
        branch=self._branch(user)
        return branch is None or (branch is not False and loan.application.member.branch_id == branch)

    def get(self,request,resource,record_id=None):
        from .models import LoanInsuranceProduct, LoanInsuranceEnrollment, LoanInsuranceClaim
        role=self._role(request.user)
        if role not in {'admin','manager','accountant','auditor','field_officer'}:
            return Response({'detail':'Not permitted.'},status=403)
        if resource=='products':
            qs=LoanInsuranceProduct.objects.all()
            if role not in {'admin','accountant'}: qs=qs.filter(active=True)
            return Response([{'id':x.id,'code':x.code,'name':x.name,'provider_name':x.provider_name,'coverage_amount':x.coverage_amount,'premium_amount':x.premium_amount,'description':x.description,'active':x.active} for x in qs])
        if resource=='enrollments':
            qs=LoanInsuranceEnrollment.objects.select_related('loan__application__member','product')
            branch=self._branch(request.user)
            if branch is False: return Response({'detail':'Not permitted.'},status=403)
            if branch is not None: qs=qs.filter(loan__application__member__branch_id=branch)
            return Response([{'id':x.id,'loan_id':x.loan_id,'account_no':x.loan.account_no,'member_no':x.loan.application.member.member_no,'product_id':x.product_id,'policy_number':x.policy_number,'coverage_amount':x.coverage_amount,'premium_amount':x.premium_amount,'start_date':x.start_date,'end_date':x.end_date,'status':x.status} for x in qs])
        if resource=='claims':
            qs=LoanInsuranceClaim.objects.select_related('enrollment__loan__application__member')
            branch=self._branch(request.user)
            if branch is False: return Response({'detail':'Not permitted.'},status=403)
            if branch is not None: qs=qs.filter(enrollment__loan__application__member__branch_id=branch)
            if record_id: qs=qs.filter(pk=record_id)
            return Response([self._claim_data(x) for x in qs])
        return Response({'detail':'Unknown insurance resource.'},status=404)

    @transaction.atomic
    def post(self,request,resource,record_id=None):
        from .models import LoanInsuranceProduct, LoanInsuranceEnrollment, LoanInsuranceClaim
        role=self._role(request.user)
        data=request.data
        if resource=='products':
            if role not in {'admin','accountant'}: return Response({'detail':'Only administrators/accountants may configure insurance products.'},status=403)
            try:
                coverage=Decimal(str(data.get('coverage_amount')))
                premium=Decimal(str(data.get('premium_amount')))
            except Exception: raise ValidationError({'amounts':'Coverage and premium must be valid amounts.'})
            if coverage<=0 or premium<0: raise ValidationError({'amounts':'Coverage must be positive and premium cannot be negative.'})
            code=str(data.get('code','')).strip(); name=str(data.get('name','')).strip(); provider=str(data.get('provider_name','')).strip()
            if not code or not name or not provider: raise ValidationError({'detail':'Code, name and provider are required.'})
            product=LoanInsuranceProduct.objects.create(code=code,name=name,provider_name=provider,coverage_amount=coverage,premium_amount=premium,description=str(data.get('description','')),created_by=request.user)
            record_audit(request.user,'insurance.product_created',product,{'code':product.code})
            return Response({'id':product.id,'code':product.code,'name':product.name},status=201)
        if resource=='enrollments':
            if role not in {'admin','manager','accountant'}: return Response({'detail':'Not permitted to enroll cover.'},status=403)
            loan=get_object_or_404(LoanAccount.objects.select_related('application__member'),pk=data.get('loan_id'))
            if not self._allowed(request.user,loan): return Response({'detail':'Not permitted for this branch.'},status=403)
            if loan.status!='active': raise ValidationError({'loan_id':'Insurance can only be enrolled on an active loan.'})
            product=get_object_or_404(LoanInsuranceProduct,pk=data.get('product_id'),active=True)
            policy_number=str(data.get('policy_number','')).strip()
            if not policy_number: raise ValidationError({'policy_number':'Policy number is required.'})
            try:
                start=date.fromisoformat(data.get('start_date')); end=date.fromisoformat(data.get('end_date'))
            except (TypeError,ValueError): raise ValidationError({'dates':'Provide start_date and end_date as YYYY-MM-DD.'})
            if end<start or start<loan.disbursed_on: raise ValidationError({'dates':'Coverage must end on/after start and cannot start before loan disbursement.'})
            enrollment=LoanInsuranceEnrollment.objects.create(loan=loan,product=product,policy_number=policy_number,coverage_amount=product.coverage_amount,premium_amount=product.premium_amount,start_date=start,end_date=end,notes=str(data.get('notes','')),enrolled_by=request.user)
            record_audit(request.user,'insurance.enrollment_created',enrollment,{'policy_number':enrollment.policy_number,'loan_id':loan.id})
            return Response({'id':enrollment.id,'policy_number':enrollment.policy_number,'status':enrollment.status},status=201)
        if resource=='claims' and not record_id:
            if role not in {'admin','manager','accountant','field_officer'}: return Response({'detail':'Not permitted to submit claims.'},status=403)
            enrollment=get_object_or_404(LoanInsuranceEnrollment.objects.select_related('loan__application__member'),pk=data.get('enrollment_id'))
            if not self._allowed(request.user,enrollment.loan): return Response({'detail':'Not permitted for this branch.'},status=403)
            try:
                incident=date.fromisoformat(data.get('incident_date')); amount=Decimal(str(data.get('claim_amount')))
            except Exception: raise ValidationError({'claim':'Provide a valid incident_date and claim_amount.'})
            if enrollment.status!='active' or incident<enrollment.start_date or incident>enrollment.end_date:
                raise ValidationError({'incident_date':'Incident must fall within active coverage dates.'})
            if amount<=0 or amount>enrollment.coverage_amount: raise ValidationError({'claim_amount':'Claim must be positive and cannot exceed coverage.'})
            if not str(data.get('description','')).strip(): raise ValidationError({'description':'Claim description is required.'})
            reference=str(data.get('reference','')).strip()
            if not reference: raise ValidationError({'reference':'Claim reference is required.'})
            if data.get('claim_type') not in {'death','disability','medical','other'}: raise ValidationError({'claim_type':'Choose a supported claim type.'})
            claim=LoanInsuranceClaim.objects.create(enrollment=enrollment,reference=reference,claim_type=data.get('claim_type'),incident_date=incident,claim_amount=amount,description=data.get('description'),evidence_reference=data.get('evidence_reference',''),submitted_by=request.user)
            record_audit(request.user,'insurance.claim_submitted',claim,{'reference':claim.reference,'amount':str(amount)})
            return Response(self._claim_data(claim),status=201)
        if resource=='claims' and record_id:
            claim=get_object_or_404(LoanInsuranceClaim.objects.select_for_update().select_related('enrollment__loan__application__member'),pk=record_id)
            if not self._allowed(request.user,claim.enrollment.loan): return Response({'detail':'Not permitted for this branch.'},status=403)
            action_name=data.get('action')
            if action_name in {'approve','reject'}:
                if role not in {'admin','accountant'}: return Response({'detail':'Only administrators/accountants may review claims.'},status=403)
                if claim.status!='submitted': raise ValidationError('Only submitted claims can be reviewed.')
                if claim.submitted_by_id==request.user.id: raise ValidationError('The claim submitter cannot review their own claim.')
                if action_name=='approve':
                    try: approved=Decimal(str(data.get('approved_amount',claim.claim_amount)))
                    except Exception: raise ValidationError({'approved_amount':'Provide a valid amount.'})
                    if approved<=0 or approved>claim.claim_amount or approved>claim.enrollment.coverage_amount: raise ValidationError({'approved_amount':'Approved amount must be positive and within claim and cover limits.'})
                    claim.status='approved'; claim.approved_amount=approved; claim.reviewed_by=request.user; claim.reviewed_at=timezone.now()
                else:
                    reason=str(data.get('reason','')).strip()
                    if not reason: raise ValidationError({'reason':'A rejection reason is required.'})
                    claim.status='rejected'; claim.rejection_reason=reason; claim.reviewed_by=request.user; claim.reviewed_at=timezone.now()
                claim.save()
                record_audit(request.user,'insurance.claim_'+action_name,claim,{'reference':claim.reference,'status':claim.status})
                return Response(self._claim_data(claim))
            if action_name=='pay':
                if role not in {'admin','accountant'}: return Response({'detail':'Only administrators/accountants may record claim payment.'},status=403)
                if claim.status!='approved': raise ValidationError('Only approved claims can be paid.')
                if claim.reviewed_by_id==request.user.id: raise ValidationError('The claim approver cannot record its payment.')
                reference=str(data.get('payment_reference','')).strip()
                if not reference: raise ValidationError({'payment_reference':'Payment reference is required.'})
                claim.status='paid'; claim.paid_amount=claim.approved_amount; claim.paid_by=request.user; claim.paid_at=timezone.now(); claim.payment_reference=reference
                claim.save()
                record_audit(request.user,'insurance.claim_paid',claim,{'reference':claim.reference,'paid_amount':str(claim.paid_amount),'payment_reference':reference})
                return Response(self._claim_data(claim))
            return Response({'detail':'Unsupported claim action.'},status=400)
        return Response({'detail':'Unknown insurance resource or action.'},status=404)

    def _claim_data(self,claim):
        return {'id':claim.id,'enrollment_id':claim.enrollment_id,'policy_number':claim.enrollment.policy_number,'loan_account':claim.enrollment.loan.account_no,'reference':claim.reference,'claim_type':claim.claim_type,'incident_date':claim.incident_date,'claim_amount':claim.claim_amount,'approved_amount':claim.approved_amount,'paid_amount':claim.paid_amount,'status':claim.status,'description':claim.description,'submitted_by':claim.submitted_by_id,'reviewed_by':claim.reviewed_by_id,'rejection_reason':claim.rejection_reason,'paid_by':claim.paid_by_id,'payment_reference':claim.payment_reference}
