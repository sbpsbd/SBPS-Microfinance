from calendar import monthrange
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from .models import Branch, Samity, Member, LoanProduct, LoanApplication, LoanAccount, Installment, Repayment, RepaymentAllocation
from .serializers import BranchSerializer, SamitySerializer, MemberSerializer, LoanProductSerializer, LoanApplicationSerializer, LoanAccountSerializer, RepaymentInputSerializer

CENT = Decimal('0.01')
def money(value): return value.quantize(CENT, rounding=ROUND_HALF_UP)
def add_months(day, months):
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, monthrange(year, month)[1]))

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
        return Response({'service':'SBPS Microfinance API','status':'ok','phase':'loan-management'})

class BranchViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Branch.objects.filter(is_active=True).order_by('name')
    serializer_class = BranchSerializer
    permission_classes = [IsAuthenticated]

class SamityViewSet(viewsets.ModelViewSet):
    queryset = Samity.objects.select_related('branch').order_by('name')
    serializer_class = SamitySerializer
    permission_classes = [IsAuthenticated]

class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.select_related('branch', 'samity').order_by('member_no')
    serializer_class = MemberSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ['member_no', 'full_name', 'phone']
    filterset_fields = ['branch', 'samity', 'status', 'gender']

class LoanProductViewSet(viewsets.ModelViewSet):
    queryset = LoanProduct.objects.order_by('name')
    serializer_class = LoanProductSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['is_active','frequency','interest_method']
    search_fields = ['code','name']

class LoanApplicationViewSet(viewsets.ModelViewSet):
    queryset = LoanApplication.objects.select_related('member','product').order_by('-created_at')
    serializer_class = LoanApplicationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['status','member','product']
    search_fields = ['member__member_no','member__full_name']

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        application = LoanApplication.objects.select_for_update().get(pk=self.get_object().pk)
        if application.applied_by_id == request.user.id:
            raise ValidationError('The applicant who created this application cannot approve it.')
        if application.status != 'submitted':
            raise ValidationError('Only submitted applications can be approved.')
        application.status = 'approved'
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.review_note = str(request.data.get('note',''))[:2000]
        application.save(update_fields=['status','reviewed_by','reviewed_at','review_note'])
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
        application.status = 'disbursed'
        application.save(update_fields=['status'])
        return Response(LoanAccountSerializer(account).data, status=status.HTTP_201_CREATED)

class LoanAccountViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LoanAccount.objects.select_related('application__member','application__product').prefetch_related('installments').order_by('-created_at')
    serializer_class = LoanAccountSerializer
    permission_classes = [IsAuthenticated]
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
        installments = list(Installment.objects.select_for_update().filter(loan=loan).exclude(status='paid').order_by('due_date','number'))
        outstanding = sum((item.outstanding for item in installments), Decimal('0.00'))
        if data['amount'] > outstanding:
            raise ValidationError({'amount':f"Payment exceeds outstanding balance {money(outstanding)}."})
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
        return Response({'receipt_no':repayment.receipt_no,'loan_account':loan.account_no,'amount':repayment.amount,'received_on':repayment.received_on,'allocations':[{'installment':a.installment.number,'principal':a.principal_amount,'interest':a.interest_amount} for a in repayment.allocations.select_related('installment')]},status=status.HTTP_201_CREATED)


from .models import SavingsProduct, SavingsAccount, SavingsTransaction, ChartOfAccount, JournalEntry
from .serializers import SavingsProductSerializer, SavingsAccountSerializer, SavingsPostingSerializer, ChartOfAccountSerializer, JournalEntrySerializer

class SavingsProductViewSet(viewsets.ModelViewSet):
    queryset = SavingsProduct.objects.order_by('name')
    serializer_class = SavingsProductSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ['code','name']
    filterset_fields = ['is_active','is_withdrawable']

class SavingsAccountViewSet(viewsets.ModelViewSet):
    queryset = SavingsAccount.objects.select_related('member','product').prefetch_related('transactions').order_by('account_no')
    serializer_class = SavingsAccountSerializer
    permission_classes = [IsAuthenticated]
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
        if data['transaction_type'] == 'withdrawal':
            if not account.product.is_withdrawable:
                raise ValidationError('Withdrawals are not allowed for this savings product.')
            if data['amount'] > account.balance:
                raise ValidationError({'amount':f'Insufficient savings balance. Available: {account.balance}.'})
            if account.balance - data['amount'] < account.product.minimum_balance:
                raise ValidationError({'amount':f'Withdrawal would breach the minimum balance of {account.product.minimum_balance}.'})
        txn = SavingsTransaction.objects.create(account=account, received_by=request.user, **data)
        return Response({'transaction_no':txn.transaction_no,'account_no':account.account_no,'transaction_type':txn.transaction_type,'amount':txn.amount,'balance':account.balance,'transaction_date':txn.transaction_date},status=status.HTTP_201_CREATED)

class ChartOfAccountViewSet(viewsets.ModelViewSet):
    queryset = ChartOfAccount.objects.select_related('parent').order_by('code')
    serializer_class = ChartOfAccountSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ['code','name']
    filterset_fields = ['account_type','is_active','is_control_account']

class JournalEntryViewSet(viewsets.ModelViewSet):
    queryset = JournalEntry.objects.prefetch_related('lines__account').select_related('created_by','posted_by').order_by('-entry_date','-created_at')
    serializer_class = JournalEntrySerializer
    permission_classes = [IsAuthenticated]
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
        entry.status = 'posted'
        entry.posted_by = request.user
        entry.posted_at = timezone.now()
        entry.save(update_fields=['status','posted_by','posted_at'])
        return Response(self.get_serializer(entry).data)
