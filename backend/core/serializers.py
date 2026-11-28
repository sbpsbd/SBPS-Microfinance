from decimal import Decimal
from django.utils import timezone
from rest_framework import serializers
from .models import Branch, Organization, StaffProfile, Samity, Member, BankStatementLine, ChartOfAccount, LoanRebate, LoanWriteOff, LoanAccount
from .permissions import staff_branch

class LoanAdjustmentRequestSerializer(serializers.Serializer):
    loan = serializers.PrimaryKeyRelatedField(queryset=LoanAccount.objects.all())
    reference = serializers.CharField(max_length=60)
    reason = serializers.CharField()
    effective_on = serializers.DateField()
    def validate(self, attrs):
        loan = attrs['loan']
        user = self.context['request'].user
        allowed = staff_branch(user)
        if allowed is False or (allowed is not None and loan.application.member.branch_id != allowed):
            raise serializers.ValidationError({'loan':'You cannot request an adjustment for another branch.'})
        if loan.status != 'active':
            raise serializers.ValidationError({'loan':'Only active loans can be adjusted.'})
        if attrs['effective_on'] > timezone.localdate() or attrs['effective_on'] < loan.disbursed_on:
            raise serializers.ValidationError({'effective_on':'Date must be on/after disbursement and cannot be in the future.'})
        if not attrs['reason'].strip():
            raise serializers.ValidationError({'reason':'A reason is required.'})
        return attrs


class LoanRebateCreateSerializer(LoanAdjustmentRequestSerializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)


class LoanWriteOffCreateSerializer(LoanAdjustmentRequestSerializer):
    principal_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)


class LoanRebateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanRebate
        fields = '__all__'
        read_only_fields = [field.name for field in LoanRebate._meta.fields]


class LoanWriteOffSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanWriteOff
        fields = '__all__'
        read_only_fields = [field.name for field in LoanWriteOff._meta.fields]


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ['id', 'organization', 'name', 'code', 'address', 'is_active']

class SamitySerializer(serializers.ModelSerializer):
    def validate_branch(self, value):
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and value.id != allowed):
            raise serializers.ValidationError('You cannot create or move records outside your assigned branch.')
        return value
    class Meta:
        model = Samity
        fields = ['id', 'branch', 'code', 'name', 'meeting_day', 'meeting_location', 'is_active', 'created_at']
        read_only_fields = ['created_at']

class MemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = Member
        fields = ['id', 'branch', 'samity', 'group', 'category', 'member_no', 'full_name', 'guardian_name', 'father_name', 'mother_name', 'date_of_birth', 'national_id', 'birth_registration_no', 'occupation', 'nominee_name', 'nominee_relation', 'nominee_phone', 'photo_url', 'phone', 'address', 'gender', 'joined_on', 'status', 'approval_status', 'approved_by', 'approved_at', 'rejection_reason', 'created_at']
        read_only_fields = ['created_at', 'approval_status', 'approved_by', 'approved_at', 'rejection_reason']
    def validate(self, attrs):
        branch_value = attrs.get('branch', getattr(self.instance, 'branch', None))
        allowed = staff_branch(self.context['request'].user)
        if branch_value and (allowed is False or (allowed is not None and branch_value.id != allowed)):
            raise serializers.ValidationError('You cannot create or move records outside your assigned branch.')
        samity = attrs.get('samity', getattr(self.instance, 'samity', None))
        group = attrs.get('group', getattr(self.instance, 'group', None))
        if group and branch_value and group.branch_id != branch_value.id:
            raise serializers.ValidationError({'group': 'Member group must belong to the selected branch.'})
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        if samity and branch and samity.branch_id != branch.id:
            raise serializers.ValidationError('Member branch must match the selected samity branch.')
        return attrs


from .models import LoanProduct, LoanApplication, LoanAccount, Installment, Repayment, LoanAdvanceReceipt, LoanAdvanceAdjustment

class LoanProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanProduct
        fields = '__all__'
    def validate(self, attrs):
        minimum = attrs.get('min_amount', getattr(self.instance, 'min_amount', None))
        maximum = attrs.get('max_amount', getattr(self.instance, 'max_amount', None))
        rate = attrs.get('annual_interest_rate', getattr(self.instance, 'annual_interest_rate', None))
        min_periods = attrs.get('min_periods', getattr(self.instance, 'min_periods', None))
        max_periods = attrs.get('max_periods', getattr(self.instance, 'max_periods', None))
        if minimum is not None and maximum is not None and maximum < minimum:
            raise serializers.ValidationError('Maximum loan amount must be greater than or equal to minimum amount.')
        if rate is not None and rate < 0:
            raise serializers.ValidationError('Interest rate cannot be negative.')
        if min_periods is not None and max_periods is not None and max_periods < min_periods:
            raise serializers.ValidationError('Maximum term must be greater than or equal to minimum term.')
        return attrs

class LoanApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanApplication
        fields = ['id','member','product','requested_amount','requested_periods','purpose','status','applied_by','reviewed_by','reviewed_at','first_approved_by','first_approved_at','second_approved_by','second_approved_at','review_note','created_at']
        read_only_fields = ['status','applied_by','reviewed_by','reviewed_at','first_approved_by','first_approved_at','second_approved_by','second_approved_at','review_note','created_at']
    def validate(self, attrs):
        member = attrs.get('member', getattr(self.instance, 'member', None))
        product = attrs.get('product', getattr(self.instance, 'product', None))
        amount = attrs.get('requested_amount', getattr(self.instance, 'requested_amount', None))
        periods = attrs.get('requested_periods', getattr(self.instance, 'requested_periods', None))
        if member and member.status != 'active':
            raise serializers.ValidationError('Only active members can apply for a loan.')
        if member and member.approval_status != 'approved':
            raise serializers.ValidationError('Member registration must be approved before applying for a loan.')
        allowed = staff_branch(self.context['request'].user)
        if member and (allowed is False or (allowed is not None and member.branch_id != allowed)):
            raise serializers.ValidationError('You cannot create a loan application for another branch member.')
        if product and not product.is_active:
            raise serializers.ValidationError('This loan product is inactive.')
        if product and amount is not None and not (product.min_amount <= amount <= product.max_amount):
            raise serializers.ValidationError('Requested amount is outside the product limits.')
        if product and periods is not None and not (product.min_periods <= periods <= product.max_periods):
            raise serializers.ValidationError('Requested term is outside the product limits.')
        if member and product and member.branch_id is None:
            raise serializers.ValidationError('Member must be assigned to a branch.')
        return attrs
    def create(self, validated_data):
        validated_data['applied_by'] = self.context['request'].user
        return super().create(validated_data)

class InstallmentSerializer(serializers.ModelSerializer):
    outstanding = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    class Meta:
        model = Installment
        fields = ['id','number','due_date','principal_due','interest_due','principal_paid','interest_paid','outstanding','status']

class LoanAccountSerializer(serializers.ModelSerializer):
    installments = InstallmentSerializer(many=True, read_only=True)
    member_name = serializers.CharField(source='application.member.full_name', read_only=True)
    member_no = serializers.CharField(source='application.member.member_no', read_only=True)
    class Meta:
        model = LoanAccount
        fields = ['id','account_no','application','member_name','member_no','principal_amount','total_interest','disbursed_on','status','installments']

class RepaymentInputSerializer(serializers.Serializer):
    receipt_no = serializers.CharField(max_length=60)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)
    received_on = serializers.DateField()
    payment_channel = serializers.ChoiceField(choices=['cash','bank','bkash','nagad','other'])
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)


from .models import SavingsProduct, SavingsAccount, SavingsTransaction, SavingsScheme, SavingsMaturityQuote, ChartOfAccount, JournalEntry, JournalLine

class LoanAdvanceReceiptSerializer(serializers.ModelSerializer):
    loan_account_no = serializers.CharField(source='loan.account_no', read_only=True)
    available_balance = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    applied_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    class Meta:
        model = LoanAdvanceReceipt
        fields = ['id','loan','loan_account_no','receipt_no','amount','received_on','payment_channel','reference','received_by','created_at','applied_amount','available_balance']
        read_only_fields = ['received_by','created_at','applied_amount','available_balance','loan_account_no']
    def validate(self, attrs):
        loan = attrs.get('loan', getattr(self.instance, 'loan', None))
        amount = attrs.get('amount', getattr(self.instance, 'amount', None))
        received_on = attrs.get('received_on', getattr(self.instance, 'received_on', None))
        if loan and loan.status != 'active':
            raise serializers.ValidationError({'loan':'Advance receipts require an active loan account.'})
        if loan and received_on and (received_on < loan.disbursed_on or received_on > timezone.localdate()):
            raise serializers.ValidationError({'received_on':'Receipt date must be on/after disbursement and cannot be in the future.'})
        allowed = staff_branch(self.context['request'].user)
        if loan and (allowed is False or (allowed is not None and loan.application.member.branch_id != allowed)):
            raise serializers.ValidationError({'loan':'You cannot receive an advance for another branch.'})
        if amount is not None and amount <= 0:
            raise serializers.ValidationError({'amount':'Advance amount must be positive.'})
        return attrs
    def create(self, validated_data):
        validated_data['received_by'] = self.context['request'].user
        return super().create(validated_data)


class LoanAdvanceApplySerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)
    adjusted_on = serializers.DateField()


class SavingsProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavingsProduct
        fields = '__all__'

class SavingsTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavingsTransaction
        fields = ['id','transaction_no','transaction_type','amount','transaction_date','channel','reference','received_by','created_at']
        read_only_fields = ['received_by','created_at']

class SavingsAccountSerializer(serializers.ModelSerializer):
    def validate_member(self, value):
        if value.approval_status != 'approved':
            raise serializers.ValidationError('Member registration must be approved before opening a savings account.')
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and value.branch_id != allowed):
            raise serializers.ValidationError('You cannot open or move a savings account for another branch member.')
        return value
    member_name = serializers.CharField(source='member.full_name', read_only=True)
    member_no = serializers.CharField(source='member.member_no', read_only=True)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    transactions = SavingsTransactionSerializer(many=True, read_only=True)
    class Meta:
        model = SavingsAccount
        fields = ['id','account_no','member','member_name','member_no','product','opened_on','status','balance','transactions','created_at']
        read_only_fields = ['created_at']

class SavingsPostingSerializer(serializers.Serializer):
    transaction_no = serializers.CharField(max_length=60)
    transaction_type = serializers.ChoiceField(choices=['deposit','withdrawal'])
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)
    transaction_date = serializers.DateField()
    channel = serializers.ChoiceField(choices=['cash','bank','bkash','nagad','other'])
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)

class SavingsSchemeSerializer(serializers.ModelSerializer):
    account_no=serializers.CharField(source='account.account_no',read_only=True)
    maturity_date=serializers.DateField(read_only=True)
    class Meta:
        model=SavingsScheme
        fields=['id','account','account_no','installment_amount','frequency','installment_count','start_date','annual_interest_rate','maturity_date','status','created_by','created_at']
        read_only_fields=['status','created_by','created_at','annual_interest_rate']
    def validate(self,attrs):
        account=attrs.get('account'); start=attrs.get('start_date'); user=self.context['request'].user
        allowed=staff_branch(user)
        if account:
            if account.status!='active' or not account.product.is_active: raise serializers.ValidationError({'account':'Choose an active savings account and product.'})
            if allowed is False or (allowed is not None and account.member.branch_id!=allowed): raise serializers.ValidationError({'account':'You cannot create a scheme for another branch.'})
            if hasattr(account,'scheme'): raise serializers.ValidationError({'account':'This savings account already has a scheme.'})
            if account.balance!=0: raise serializers.ValidationError({'account':'A DPS scheme must start on a zero-balance savings account.'})
        if attrs.get('installment_amount',0)<=0: raise serializers.ValidationError({'installment_amount':'Installment amount must be positive.'})
        if attrs.get('installment_count',0)<1: raise serializers.ValidationError({'installment_count':'Term must contain at least one installment.'})
        if start and start>timezone.localdate(): raise serializers.ValidationError({'start_date':'Start date cannot be in the future.'})
        if account and start and start<account.opened_on: raise serializers.ValidationError({'start_date':'Scheme cannot start before account opening.'})
        if attrs.get('frequency') not in ('weekly','monthly'): raise serializers.ValidationError({'frequency':'Select weekly or monthly frequency.'})
        return attrs
    def create(self,validated_data):
        validated_data['annual_interest_rate']=validated_data['account'].product.annual_interest_rate
        validated_data['created_by']=self.context['request'].user
        return super().create(validated_data)


class SavingsMaturityQuoteSerializer(serializers.ModelSerializer):
    account_no=serializers.CharField(source='scheme.account.account_no',read_only=True)
    member_no=serializers.CharField(source='scheme.account.member.member_no',read_only=True)
    class Meta:
        model=SavingsMaturityQuote
        fields=['id','scheme','account_no','member_no','quote_date','principal_amount','accrued_interest','maturity_amount','status','created_by','created_at','approved_by','approved_at','paid_by','paid_at','payout_transaction','interest_transaction']
        read_only_fields=fields


class ChartOfAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChartOfAccount
        fields = '__all__'

class JournalLineSerializer(serializers.ModelSerializer):
    debit = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    credit = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    class Meta:
        model = JournalLine
        fields = ['id','account','debit','credit','description']
    def validate(self, attrs):
        debit = attrs.get('debit', 0)
        credit = attrs.get('credit', 0)
        if (debit > 0 and credit > 0) or (debit == 0 and credit == 0):
            raise serializers.ValidationError('Enter a positive debit or a positive credit, but not both.')
        if not attrs.get('account', getattr(self.instance, 'account', None)).is_active:
            raise serializers.ValidationError('Select an active chart-of-account code.')
        return attrs

class JournalEntrySerializer(serializers.ModelSerializer):
    lines = JournalLineSerializer(many=True)
    branch_name = serializers.CharField(source='branch.name', read_only=True)

    class Meta:
        model = JournalEntry
        fields = ['id','branch','branch_name','voucher_no','reversal_of','entry_date','narration','status','created_by','posted_by','posted_at','created_at','lines']
        read_only_fields = ['status','reversal_of','created_by','posted_by','posted_at','created_at']
    def validate(self, attrs):
        user = self.context['request'].user
        profile = getattr(user, 'staffprofile', None)
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        if profile and profile.branch_id:
            if branch and branch.id != profile.branch_id:
                raise serializers.ValidationError({'branch': 'You cannot create or move a journal outside your assigned branch.'})
            attrs['branch'] = profile.branch
        elif branch is None and not user.is_superuser:
            raise serializers.ValidationError({'branch': 'Select a branch for this journal entry.'})
        return attrs
    def create(self, validated_data):
        lines_data = validated_data.pop('lines')
        entry = JournalEntry.objects.create(created_by=self.context['request'].user, **validated_data)
        for line in lines_data:
            JournalLine.objects.create(entry=entry, **line)
        return entry
    def update(self, instance, validated_data):
        if instance.status == 'posted':
            raise serializers.ValidationError('Posted journal entries cannot be edited.')
        lines_data = validated_data.pop('lines', None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if lines_data is not None:
            instance.lines.all().delete()
            for line in lines_data:
                JournalLine.objects.create(entry=instance, **line)
        return instance
    def validate_lines(self, value):
        if len(value) < 2:
            raise serializers.ValidationError('A journal entry requires at least two lines.')
        for line in value:
            debit, credit = line.get('debit',0), line.get('credit',0)
            if debit and credit:
                raise serializers.ValidationError('A journal line cannot contain both debit and credit.')
            if not debit and not credit:
                raise serializers.ValidationError('Each journal line must contain a debit or credit amount.')
        return value


from .models import TellerClose


class TellerCloseSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    cash_account_code = serializers.CharField(source='cash_account.code', read_only=True)

    class Meta:
        model = TellerClose
        fields = [
            'id', 'branch', 'branch_name', 'business_date', 'cash_account',
            'cash_account_code', 'opening_balance', 'expected_balance',
            'counted_balance', 'variance', 'status', 'notes', 'closed_by',
            'closed_at',
        ]
        read_only_fields = ['expected_balance', 'variance', 'status', 'closed_by', 'closed_at']

    def validate(self, attrs):
        user = self.context['request'].user
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        assigned = staff_branch(user)
        if assigned is False:
            raise serializers.ValidationError({'branch': 'An active staff profile is required.'})
        if assigned is not None and branch and branch.pk != assigned:
            raise serializers.ValidationError({'branch': 'You can only close cash for your assigned branch.'})
        if branch is None:
            raise serializers.ValidationError({'branch': 'Select a branch.'})
        account = attrs.get('cash_account', getattr(self.instance, 'cash_account', None))
        if account and (not account.is_active or account.account_type != 'asset'):
            raise serializers.ValidationError({'cash_account': 'Select an active asset account used for cash.'})
        for field in ('opening_balance', 'counted_balance'):
            value = attrs.get(field)
            if value is not None and value < 0:
                raise serializers.ValidationError({field: 'Cash balances cannot be negative.'})
        return attrs


from .models import FieldCollectionSheet


class FieldCollectionSheetSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    samity_code = serializers.CharField(source='samity.code', read_only=True)
    samity_name = serializers.CharField(source='samity.name', read_only=True)
    field_officer_name = serializers.CharField(source='field_officer.get_full_name', read_only=True)
    verified_by_name = serializers.CharField(source='verified_by.get_full_name', read_only=True)

    class Meta:
        model = FieldCollectionSheet
        fields = [
            'id', 'branch', 'branch_name', 'samity', 'samity_code', 'samity_name',
            'business_date', 'field_officer', 'field_officer_name',
            'cash_repayment_total', 'cash_savings_deposit_total', 'total_cash_collected', 'collection_variance',
            'cash_handed_over', 'cash_received', 'handover_variance', 'status', 'notes',
            'submitted_at', 'verified_by', 'verified_by_name', 'verified_at', 'created_at',
        ]
        read_only_fields = [
            'branch', 'field_officer', 'cash_repayment_total', 'cash_savings_deposit_total',
            'total_cash_collected', 'collection_variance', 'cash_handed_over', 'cash_received', 'handover_variance',
            'status', 'submitted_at', 'verified_by', 'verified_at', 'created_at',
        ]

    def validate(self, attrs):
        user = self.context['request'].user
        assigned = staff_branch(user)
        samity = attrs.get('samity', getattr(self.instance, 'samity', None))
        if assigned is False:
            raise serializers.ValidationError('An active staff profile is required.')
        if samity is None or not samity.is_active:
            raise serializers.ValidationError({'samity': 'Select an active samity.'})
        if assigned is not None and samity.branch_id != assigned:
            raise serializers.ValidationError({'samity': 'You can only prepare collections for your assigned branch.'})
        if self.instance and self.instance.status != 'draft':
            raise serializers.ValidationError('Only draft collection sheets can be edited.')
        return attrs


class FieldCollectionHandoverSerializer(serializers.Serializer):
    cash_handed_over = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    cash_received = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class FieldCollectionSubmitSerializer(serializers.Serializer):
    cash_handed_over = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class FieldCollectionVerifySerializer(serializers.Serializer):
    cash_received = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class BankStatementLineSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    bank_account_code = serializers.CharField(source='bank_account.code', read_only=True)
    matched = serializers.BooleanField(source='is_matched', read_only=True)

    class Meta:
        model = BankStatementLine
        fields = ['id', 'branch', 'branch_name', 'bank_account', 'bank_account_code',
                  'transaction_date', 'external_reference', 'description', 'amount',
                  'matched', 'matched_journal_line', 'matched_by', 'matched_at', 'created_by', 'created_at']
        read_only_fields = ['matched_journal_line', 'matched_by', 'matched_at', 'created_by', 'created_at']

    def validate(self, attrs):
        user = self.context['request'].user
        assigned = staff_branch(user)
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        account = attrs.get('bank_account', getattr(self.instance, 'bank_account', None))
        if assigned is False:
            raise serializers.ValidationError({'branch': 'An active staff profile is required.'})
        if assigned is not None and branch and branch.pk != assigned:
            raise serializers.ValidationError({'branch': 'You can only reconcile your assigned branch.'})
        if account and (account.account_type != 'asset' or not account.is_active):
            raise serializers.ValidationError({'bank_account': 'Select an active bank asset account.'})
        if attrs.get('amount', getattr(self.instance, 'amount', 0)) == 0:
            raise serializers.ValidationError({'amount': 'Statement amount cannot be zero.'})
        if self.instance and self.instance.matched_journal_line_id:
            raise serializers.ValidationError('A matched statement line cannot be edited.')
        return attrs


from .models import (
    Designation, Investor, LoanPurpose, Holiday, ProcessConfig, ApprovalCeiling,
    ProductMapping, AccountMapping, ApplicationSetting, FamilyGraceRule,
)

class DesignationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Designation
        fields = '__all__'
        read_only_fields = ['created_at']


class InvestorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Investor
        fields = '__all__'
        read_only_fields = ['created_at']
    def validate_opening_investment(self, value):
        if value < 0:
            raise serializers.ValidationError('Opening investment cannot be negative.')
        return value


class LoanPurposeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanPurpose
        fields = '__all__'
        read_only_fields = ['created_at']


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = '__all__'
    def validate(self, attrs):
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        holiday_type = attrs.get('holiday_type', getattr(self.instance, 'holiday_type', 'public'))
        if holiday_type == 'branch' and branch is None:
            raise serializers.ValidationError({'branch': 'A branch-specific holiday must identify a branch.'})
        if holiday_type != 'branch' and branch is not None:
            raise serializers.ValidationError({'branch': 'Only branch-specific holidays may be assigned to a branch.'})
        return attrs


class ProcessConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcessConfig
        fields = '__all__'
        read_only_fields = ['updated_at']


class ApprovalCeilingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalCeiling
        fields = '__all__'
    def validate_maximum_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError('Approval ceiling must be greater than zero.')
        return value


class ProductMappingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductMapping
        fields = '__all__'
        read_only_fields = ['updated_at']
    def validate(self, attrs):
        purpose = attrs.get('purpose', getattr(self.instance, 'purpose', None))
        if purpose and not purpose.is_active:
            raise serializers.ValidationError({'purpose': 'An inactive purpose cannot be mapped.'})
        return attrs


class AccountMappingSerializer(serializers.ModelSerializer):
    class Meta:
        model = AccountMapping
        fields = '__all__'
        read_only_fields = ['updated_at']
    def validate(self, attrs):
        loan = attrs.get('loan_product', getattr(self.instance, 'loan_product', None))
        savings = attrs.get('savings_product', getattr(self.instance, 'savings_product', None))
        debit = attrs.get('debit_account', getattr(self.instance, 'debit_account', None))
        credit = attrs.get('credit_account', getattr(self.instance, 'credit_account', None))
        if bool(loan) == bool(savings):
            raise serializers.ValidationError('Select exactly one loan product or savings product.')
        if debit and credit and debit.pk == credit.pk:
            raise serializers.ValidationError('Debit and credit accounts must be different.')
        if debit and not debit.is_active:
            raise serializers.ValidationError({'debit_account': 'Debit account must be active.'})
        if credit and not credit.is_active:
            raise serializers.ValidationError({'credit_account': 'Credit account must be active.'})
        return attrs


class ApplicationSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationSetting
        fields = '__all__'
        read_only_fields = ['updated_at']


class FamilyGraceRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = FamilyGraceRule
        fields = '__all__'
        read_only_fields = ['updated_at']


from .models import WorkingAreaLog
from django.contrib.auth import get_user_model


class StaffProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    class Meta:
        model = StaffProfile
        fields = ['id', 'user', 'username', 'email', 'branch', 'role', 'employee_id', 'designation', 'phone', 'address', 'joined_on', 'employment_status', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']
    def validate(self, attrs):
        user = attrs.get('user', getattr(self.instance, 'user', None))
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and branch and branch.pk != allowed):
            raise serializers.ValidationError({'branch': 'You cannot assign employees outside your branch.'})
        if self.instance and user and user.pk != self.instance.user_id:
            raise serializers.ValidationError({'user': 'Employee login account cannot be changed.'})
        return attrs


class WorkingAreaLogSerializer(serializers.ModelSerializer):
    employee_username = serializers.CharField(source='employee.username', read_only=True)
    samity_code = serializers.CharField(source='samity.code', read_only=True)
    class Meta:
        model = WorkingAreaLog
        fields = ['id', 'employee', 'employee_username', 'branch', 'samity', 'samity_code', 'work_date', 'area_name', 'activity', 'start_time', 'end_time', 'member_visits', 'latitude', 'longitude', 'notes', 'status', 'reviewed_by', 'reviewed_at', 'created_at']
        read_only_fields = ['employee', 'status', 'reviewed_by', 'reviewed_at', 'created_at']
    def validate(self, attrs):
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        samity = attrs.get('samity', getattr(self.instance, 'samity', None))
        start = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and branch and branch.pk != allowed):
            raise serializers.ValidationError({'branch': 'You cannot log work outside your assigned branch.'})
        if samity and branch and samity.branch_id != branch.pk:
            raise serializers.ValidationError({'samity': 'Samity must belong to the selected branch.'})
        if start and end and end <= start:
            raise serializers.ValidationError({'end_time': 'End time must be later than start time.'})
        return attrs


from .models import MemberGroup, MemberCategory, MemberDetail, MemberPassbookStock, MemberPassbook

class MemberGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = MemberGroup
        fields = '__all__'
    def validate(self, attrs):
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        samity = attrs.get('samity', getattr(self.instance, 'samity', None))
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and branch and branch.pk != allowed):
            raise serializers.ValidationError({'branch': 'You cannot manage groups outside your branch.'})
        if samity and branch and samity.branch_id != branch.pk:
            raise serializers.ValidationError({'samity': 'Samity must belong to the selected branch.'})
        return attrs


class MemberCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MemberCategory
        fields = '__all__'


class MemberDetailSerializer(serializers.ModelSerializer):
    member_no = serializers.CharField(source='member.member_no', read_only=True)
    class Meta:
        model = MemberDetail
        fields = '__all__'
        read_only_fields = ['kyc_verified', 'kyc_verified_by', 'kyc_verified_at', 'updated_at']
    def validate_member(self, value):
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and value.branch_id != allowed):
            raise serializers.ValidationError('You cannot manage details for another branch member.')
        return value


class MemberPassbookStockSerializer(serializers.ModelSerializer):
    issued_quantity = serializers.IntegerField(read_only=True)
    available_quantity = serializers.IntegerField(read_only=True)
    class Meta:
        model = MemberPassbookStock
        fields = ['id', 'branch', 'stock_reference', 'serial_start', 'serial_end', 'received_on', 'received_quantity', 'issued_quantity', 'available_quantity', 'notes', 'created_by', 'created_at']
        read_only_fields = ['created_by', 'created_at']
    def validate(self, attrs):
        start = attrs.get('serial_start', getattr(self.instance, 'serial_start', None))
        end = attrs.get('serial_end', getattr(self.instance, 'serial_end', None))
        quantity = attrs.get('received_quantity', getattr(self.instance, 'received_quantity', None))
        if start is not None and end is not None and end < start:
            raise serializers.ValidationError({'serial_end': 'Serial end must be greater than or equal to serial start.'})
        if start is not None and end is not None and quantity is not None and end - start + 1 != quantity:
            raise serializers.ValidationError({'received_quantity': 'Quantity must match the inclusive serial number range.'})
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and branch and branch.pk != allowed):
            raise serializers.ValidationError({'branch': 'You cannot manage stock outside your branch.'})
        return attrs


class MemberPassbookSerializer(serializers.ModelSerializer):
    class Meta:
        model = MemberPassbook
        fields = '__all__'
        read_only_fields = ['issued_by', 'created_at']
    def validate(self, attrs):
        member = attrs.get('member', getattr(self.instance, 'member', None))
        stock = attrs.get('stock', getattr(self.instance, 'stock', None))
        serial = attrs.get('serial_no', getattr(self.instance, 'serial_no', None))
        if member and member.approval_status != 'approved':
            raise serializers.ValidationError({'member': 'Only approved members may receive a passbook.'})
        allowed = staff_branch(self.context['request'].user)
        if member and (allowed is False or (allowed is not None and member.branch_id != allowed)):
            raise serializers.ValidationError({'member': 'You cannot issue passbooks to another branch member.'})
        if member and stock and member.branch_id != stock.branch_id:
            raise serializers.ValidationError({'stock': 'Passbook stock must belong to the member branch.'})
        if stock and serial is not None and not (stock.serial_start <= serial <= stock.serial_end):
            raise serializers.ValidationError({'serial_no': 'Serial number is outside this stock batch range.'})
        if stock and stock.available_quantity <= 0 and not self.instance:
            raise serializers.ValidationError({'stock': 'No passbooks remain in this stock batch.'})
        return attrs


class OnlyMemberInfoSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    samity_name = serializers.CharField(source='samity.name', read_only=True)
    class Meta:
        model = Member
        fields = ['id', 'member_no', 'full_name', 'phone', 'gender', 'branch', 'branch_name', 'samity', 'samity_name', 'status', 'approval_status']


from .models import OpeningBalanceBatch, OpeningBalanceLine

class OpeningBalanceLineSerializer(serializers.ModelSerializer):
    account_code = serializers.CharField(source='account.code', read_only=True)
    account_name = serializers.CharField(source='account.name', read_only=True)
    class Meta:
        model = OpeningBalanceLine
        fields = ['id', 'account', 'account_code', 'account_name', 'debit', 'credit', 'description']
        read_only_fields = ['id', 'account_code', 'account_name']
    def validate(self, attrs):
        debit = attrs.get('debit', getattr(self.instance, 'debit', Decimal('0.00')))
        credit = attrs.get('credit', getattr(self.instance, 'credit', Decimal('0.00')))
        account = attrs.get('account', getattr(self.instance, 'account', None))
        if (debit > 0 and credit > 0) or (debit == 0 and credit == 0):
            raise serializers.ValidationError('Enter a positive debit or credit, but not both.')
        if account and not account.is_active:
            raise serializers.ValidationError({'account': 'Select an active chart-of-account code.'})
        return attrs

class OpeningBalanceBatchSerializer(serializers.ModelSerializer):
    lines = OpeningBalanceLineSerializer(many=True)
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    debit_total = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    credit_total = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    journal_voucher_no = serializers.CharField(source='journal_entry.voucher_no', read_only=True)
    class Meta:
        model = OpeningBalanceBatch
        fields = ['id', 'branch', 'branch_name', 'as_of_date', 'reference', 'narration', 'status', 'lines', 'debit_total', 'credit_total', 'created_by', 'submitted_by', 'submitted_at', 'posted_by', 'posted_at', 'journal_entry', 'journal_voucher_no', 'created_at']
        read_only_fields = ['status', 'created_by', 'submitted_by', 'submitted_at', 'posted_by', 'posted_at', 'journal_entry', 'created_at']
    def validate(self, attrs):
        user = self.context['request'].user
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        assigned = staff_branch(user)
        if assigned is False:
            raise serializers.ValidationError({'branch': 'An active staff profile is required.'})
        if branch is None:
            raise serializers.ValidationError({'branch': 'Select a branch.'})
        as_of_date = attrs.get('as_of_date', getattr(self.instance, 'as_of_date', None))
        duplicate = OpeningBalanceBatch.objects.filter(branch=branch, as_of_date=as_of_date)
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if as_of_date and duplicate.exists():
            raise serializers.ValidationError({'as_of_date': 'An opening balance batch already exists for this branch and date.'})
        if assigned is not None and branch.pk != assigned:
            raise serializers.ValidationError({'branch': 'You can only manage opening balances for your assigned branch.'})
        if self.instance and self.instance.status != 'draft':
            raise serializers.ValidationError('Only draft opening balance batches can be edited.')
        lines = attrs.get('lines')
        if lines is not None:
            if len(lines) < 2:
                raise serializers.ValidationError({'lines': 'At least two account lines are required.'})
            account_ids = [line['account'].pk for line in lines]
            if len(account_ids) != len(set(account_ids)):
                raise serializers.ValidationError({'lines': 'Each chart-of-account code may appear only once per batch.'})
        return attrs
    def create(self, validated_data):
        lines = validated_data.pop('lines')
        batch = OpeningBalanceBatch.objects.create(created_by=self.context['request'].user, **validated_data)
        OpeningBalanceLine.objects.bulk_create([OpeningBalanceLine(batch=batch, **line) for line in lines])
        return batch
    def update(self, instance, validated_data):
        lines = validated_data.pop('lines', None)
        for key, value in validated_data.items(): setattr(instance, key, value)
        instance.save()
        if lines is not None:
            instance.lines.all().delete()
            OpeningBalanceLine.objects.bulk_create([OpeningBalanceLine(batch=instance, **line) for line in lines])
        return instance


from .models import MemberOpeningBalanceBatch, MemberOpeningBalanceLine, LoanProduct, SavingsProduct

class MemberOpeningScheduleItemSerializer(serializers.Serializer):
    due_date = serializers.DateField()
    principal_due = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.00'))
    interest_due = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.00'))
    def validate(self, attrs):
        if attrs['principal_due'] + attrs['interest_due'] <= 0:
            raise serializers.ValidationError('Each schedule installment must contain a positive principal or interest amount.')
        return attrs

class MemberOpeningBalanceLineSerializer(serializers.ModelSerializer):
    schedule = MemberOpeningScheduleItemSerializer(many=True, required=False)
    member_no = serializers.CharField(source='member.member_no', read_only=True)
    class Meta:
        model = MemberOpeningBalanceLine
        fields = ['id', 'account_type', 'member', 'member_no', 'account_no', 'loan_product', 'savings_product', 'disbursed_on', 'opened_on', 'principal_outstanding', 'interest_outstanding', 'savings_balance', 'schedule', 'loan_account', 'savings_account']
        read_only_fields = ['id', 'member_no', 'loan_account', 'savings_account']
    def validate(self, attrs):
        kind = attrs.get('account_type', getattr(self.instance, 'account_type', None))
        member = attrs.get('member', getattr(self.instance, 'member', None))
        account_no = attrs.get('account_no', getattr(self.instance, 'account_no', ''))
        loan_product = attrs.get('loan_product', getattr(self.instance, 'loan_product', None))
        savings_product = attrs.get('savings_product', getattr(self.instance, 'savings_product', None))
        principal = attrs.get('principal_outstanding', getattr(self.instance, 'principal_outstanding', Decimal('0.00')))
        interest = attrs.get('interest_outstanding', getattr(self.instance, 'interest_outstanding', Decimal('0.00')))
        savings = attrs.get('savings_balance', getattr(self.instance, 'savings_balance', Decimal('0.00')))
        schedule = attrs.get('schedule', getattr(self.instance, 'schedule', []))
        batch = self.context.get('batch') or (self.instance.batch if self.instance else None)
        if not account_no.strip(): raise serializers.ValidationError({'account_no': 'Account number is required.'})
        if member and (member.status != 'active' or member.approval_status != 'approved'):
            raise serializers.ValidationError({'member': 'Only active, approved members may receive opening accounts.'})
        if batch and member and member.branch_id != batch.branch_id:
            raise serializers.ValidationError({'member': 'Member must belong to the batch branch.'})
        if kind == 'loan':
            if not loan_product or savings_product: raise serializers.ValidationError('Loan rows require only a loan product.')
            if not loan_product.is_active: raise serializers.ValidationError({'loan_product': 'Loan product must be active.'})
            disbursed = attrs.get('disbursed_on', getattr(self.instance, 'disbursed_on', None))
            if not disbursed or (batch and disbursed > batch.as_of_date): raise serializers.ValidationError({'disbursed_on': 'Enter the original disbursement date on or before the opening date.'})
            if principal <= 0 or interest < 0: raise serializers.ValidationError('Loan principal must be positive and interest cannot be negative.')
            if not schedule: raise serializers.ValidationError({'schedule': 'Provide all remaining installment due dates and principal/interest splits.'})
            schedule_principal = sum((item['principal_due'] for item in schedule), Decimal('0.00'))
            schedule_interest = sum((item['interest_due'] for item in schedule), Decimal('0.00'))
            if schedule_principal != principal or schedule_interest != interest:
                raise serializers.ValidationError({'schedule': 'Remaining schedule principal and interest totals must exactly equal the opening outstanding amounts.'})
            attrs['savings_product'] = None
            attrs['savings_balance'] = Decimal('0.00')
        elif kind == 'savings':
            if not savings_product or loan_product: raise serializers.ValidationError('Savings rows require only a savings product.')
            if not savings_product.is_active: raise serializers.ValidationError({'savings_product': 'Savings product must be active.'})
            opened = attrs.get('opened_on', getattr(self.instance, 'opened_on', None))
            if not opened or (batch and opened > batch.as_of_date): raise serializers.ValidationError({'opened_on': 'Enter the original opening date on or before the opening date.'})
            if savings <= 0: raise serializers.ValidationError({'savings_balance': 'Savings opening balance must be positive.'})
            if principal or interest or schedule: raise serializers.ValidationError('Savings rows cannot contain loan amounts or schedules.')
            attrs['loan_product'] = None
            attrs['principal_outstanding'] = Decimal('0.00')
            attrs['interest_outstanding'] = Decimal('0.00')
            attrs['schedule'] = []
        else:
            raise serializers.ValidationError({'account_type': 'Choose loan or savings.'})
        return attrs

class MemberOpeningBalanceBatchSerializer(serializers.ModelSerializer):
    lines = MemberOpeningBalanceLineSerializer(many=True)
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    loan_principal_total = serializers.SerializerMethodField()
    loan_interest_total = serializers.SerializerMethodField()
    savings_total = serializers.SerializerMethodField()
    class Meta:
        model = MemberOpeningBalanceBatch
        fields = ['id', 'branch', 'branch_name', 'as_of_date', 'reference', 'narration', 'status', 'lines', 'loan_principal_total', 'loan_interest_total', 'savings_total', 'created_by', 'submitted_by', 'submitted_at', 'posted_by', 'posted_at', 'reconciled_by', 'reconciled_at', 'reconciliation', 'created_at']
        read_only_fields = ['status', 'created_by', 'submitted_by', 'submitted_at', 'posted_by', 'posted_at', 'reconciled_by', 'reconciled_at', 'reconciliation', 'created_at']
    def get_loan_principal_total(self, obj): return sum((line.principal_outstanding for line in obj.lines.filter(account_type='loan')), Decimal('0.00'))
    def get_loan_interest_total(self, obj): return sum((line.interest_outstanding for line in obj.lines.filter(account_type='loan')), Decimal('0.00'))
    def get_savings_total(self, obj): return sum((line.savings_balance for line in obj.lines.filter(account_type='savings')), Decimal('0.00'))
    def validate(self, attrs):
        user = self.context['request'].user
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        as_of = attrs.get('as_of_date', getattr(self.instance, 'as_of_date', None))
        assigned = staff_branch(user)
        if assigned is False: raise serializers.ValidationError({'branch': 'An active staff profile is required.'})
        if branch is None: raise serializers.ValidationError({'branch': 'Select a branch.'})
        if assigned is not None and branch.pk != assigned: raise serializers.ValidationError({'branch': 'You can only manage your assigned branch.'})
        if self.instance and self.instance.status != 'draft': raise serializers.ValidationError('Only draft batches can be edited.')
        if self.instance and 'lines' not in attrs:
            if branch.pk != self.instance.branch_id or as_of != self.instance.as_of_date:
                raise serializers.ValidationError('Changing branch or opening date requires resubmitting the complete line set.')
        duplicate = MemberOpeningBalanceBatch.objects.filter(branch=branch, as_of_date=as_of)
        if self.instance: duplicate = duplicate.exclude(pk=self.instance.pk)
        if as_of and duplicate.exists(): raise serializers.ValidationError({'as_of_date': 'A member opening batch already exists for this branch and date.'})
        lines = attrs.get('lines')
        if lines is not None:
            if not lines: raise serializers.ValidationError({'lines': 'Add at least one member loan or savings account.'})
            nos = [line['account_no'] for line in lines]
            if len(nos) != len(set(nos)): raise serializers.ValidationError({'lines': 'Account numbers must be unique within this batch.'})
            for line in lines:
                if line['member'].branch_id != branch.pk: raise serializers.ValidationError({'lines': f"Member {line['member'].member_no} does not belong to the selected branch."})
                if line['account_type'] == 'loan' and line['disbursed_on'] > as_of: raise serializers.ValidationError({'lines': 'Loan disbursement date cannot be after the opening date.'})
                if line['account_type'] == 'savings' and line['opened_on'] > as_of: raise serializers.ValidationError({'lines': 'Savings opening date cannot be after the opening date.'})
        return attrs
    def _create_line(self, batch, line):
        line = dict(line)
        schedule = line.get('schedule', [])
        line['schedule'] = [{'due_date': item['due_date'].isoformat(), 'principal_due': str(item['principal_due']), 'interest_due': str(item['interest_due'])} for item in schedule]
        return MemberOpeningBalanceLine.objects.create(batch=batch, **line)
    def create(self, validated_data):
        lines = validated_data.pop('lines')
        batch = MemberOpeningBalanceBatch.objects.create(created_by=self.context['request'].user, **validated_data)
        for line in lines: self._create_line(batch, line)
        return batch
    def update(self, instance, validated_data):
        lines = validated_data.pop('lines', None)
        for key, value in validated_data.items(): setattr(instance, key, value)
        instance.save()
        if lines is not None:
            instance.lines.all().delete()
            for line in lines: self._create_line(instance, line)
        return instance


from .models import RecoveryFollowUp, LoanRescheduleRequest, Installment


class RecoveryFollowUpSerializer(serializers.ModelSerializer):
    loan_account_no = serializers.CharField(source='loan.account_no', read_only=True)
    member_name = serializers.CharField(source='loan.application.member.full_name', read_only=True)
    class Meta:
        model = RecoveryFollowUp
        fields = ['id','loan','loan_account_no','member_name','follow_up_date','method','outcome','promise_amount','promise_date','next_follow_up_date','notes','officer','created_at','updated_at']
        read_only_fields = ['officer','created_at','updated_at','loan_account_no','member_name']
    def validate(self, attrs):
        loan = attrs.get('loan', getattr(self.instance, 'loan', None))
        follow_up_date = attrs.get('follow_up_date', getattr(self.instance, 'follow_up_date', None))
        promise_amount = attrs.get('promise_amount', getattr(self.instance, 'promise_amount', None))
        promise_date = attrs.get('promise_date', getattr(self.instance, 'promise_date', None))
        next_date = attrs.get('next_follow_up_date', getattr(self.instance, 'next_follow_up_date', None))
        if loan:
            allowed = staff_branch(self.context['request'].user)
            if allowed is False or (allowed is not None and loan.application.member.branch_id != allowed):
                raise serializers.ValidationError({'loan':'You cannot record follow-up for another branch.'})
            if loan.status != 'active':
                raise serializers.ValidationError({'loan':'Recovery follow-ups are limited to active loans.'})
        if follow_up_date and follow_up_date > timezone.localdate():
            raise serializers.ValidationError({'follow_up_date':'A completed follow-up cannot be dated in the future.'})
        if promise_amount is not None and promise_amount <= 0:
            raise serializers.ValidationError({'promise_amount':'Promise amount must be positive.'})
        if promise_amount and not promise_date:
            raise serializers.ValidationError({'promise_date':'A promise date is required when a promise amount is recorded.'})
        if promise_date and follow_up_date and promise_date < follow_up_date:
            raise serializers.ValidationError({'promise_date':'Promise date cannot be before the follow-up date.'})
        if next_date and follow_up_date and next_date < follow_up_date:
            raise serializers.ValidationError({'next_follow_up_date':'Next follow-up date cannot be before the current follow-up.'})
        return attrs


class RescheduleInstallmentSerializer(serializers.Serializer):
    installment_id = serializers.IntegerField(min_value=1)
    due_date = serializers.DateField()
    remaining_principal = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    remaining_interest = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)


class LoanRescheduleCreateSerializer(serializers.Serializer):
    loan = serializers.PrimaryKeyRelatedField(queryset=LoanAccount.objects.all())
    reference = serializers.CharField(max_length=60)
    reason = serializers.CharField()
    effective_on = serializers.DateField()
    proposed_schedule = RescheduleInstallmentSerializer(many=True, allow_empty=False)
    def validate(self, attrs):
        loan = attrs['loan']
        user = self.context['request'].user
        allowed = staff_branch(user)
        if allowed is False or (allowed is not None and loan.application.member.branch_id != allowed):
            raise serializers.ValidationError({'loan':'You cannot reschedule a loan in another branch.'})
        if loan.status != 'active':
            raise serializers.ValidationError({'loan':'Only active loans can be rescheduled.'})
        if attrs['effective_on'] < timezone.localdate() or attrs['effective_on'] < loan.disbursed_on:
            raise serializers.ValidationError({'effective_on':'Rescheduling cannot be backdated.'})
        if not attrs['reason'].strip():
            raise serializers.ValidationError({'reason':'A reason is required.'})
        proposed = attrs['proposed_schedule']
        ids = [row['installment_id'] for row in proposed]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({'proposed_schedule':'Each installment may appear only once.'})
        if any(row['due_date'] < attrs['effective_on'] for row in proposed):
            raise serializers.ValidationError({'proposed_schedule':'New due dates must be on/after the effective date.'})
        if any(proposed[i]['due_date'] >= proposed[i+1]['due_date'] for i in range(len(proposed)-1)):
            raise serializers.ValidationError({'proposed_schedule':'New installment due dates must be strictly increasing.'})
        return attrs


class LoanRescheduleRequestSerializer(serializers.ModelSerializer):
    loan_account_no = serializers.CharField(source='loan.account_no', read_only=True)
    class Meta:
        model = LoanRescheduleRequest
        fields = ['id','loan','loan_account_no','reference','reason','effective_on','previous_schedule','proposed_schedule','status','requested_by','requested_at','approved_by','approved_at','rejected_by','rejected_at','rejection_reason']
        read_only_fields = fields


from .models import CollectionTarget


class CollectionTargetSerializer(serializers.ModelSerializer):
    officer_name = serializers.CharField(source='officer.get_full_name', read_only=True)
    branch_name = serializers.CharField(source='branch.name', read_only=True)
    class Meta:
        model = CollectionTarget
        fields = ['id','branch','branch_name','officer','officer_name','period_start','period_end','loan_collection_target','savings_collection_target','member_visit_target','notes','created_by','created_at','updated_at']
        read_only_fields = ['created_by','created_at','updated_at','branch_name','officer_name']
    def validate(self, attrs):
        branch = attrs.get('branch', getattr(self.instance,'branch',None))
        officer = attrs.get('officer', getattr(self.instance,'officer',None))
        start = attrs.get('period_start', getattr(self.instance,'period_start',None))
        end = attrs.get('period_end', getattr(self.instance,'period_end',None))
        allowed = staff_branch(self.context['request'].user)
        if allowed is False or (allowed is not None and branch and branch.pk != allowed):
            raise serializers.ValidationError({'branch':'You cannot assign targets outside your branch.'})
        if start and end and end < start:
            raise serializers.ValidationError({'period_end':'Period end must be on/after period start.'})
        if officer:
            profile = getattr(officer,'staffprofile',None)
            if not profile or not profile.is_active or profile.employment_status != 'active':
                raise serializers.ValidationError({'officer':'Select an active SBPS staff member.'})
            if branch and profile.branch_id not in (None, branch.pk):
                raise serializers.ValidationError({'officer':'Officer must belong to the target branch.'})
            if profile.branch_id is None and profile.role not in ('admin','manager'):
                raise serializers.ValidationError({'officer':'Organization-wide staff cannot be assigned as a branch field officer.'})
        return attrs
