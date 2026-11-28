from django.contrib import admin
from .models import Organization, Branch, StaffProfile, AuditEvent, Samity, Member, BankStatementLine, WorkingAreaLog, MemberGroup, MemberCategory, MemberDetail, MemberPassbookStock, MemberPassbook

@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('short_name', 'name')

@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'organization', 'is_active')
    list_filter = ('is_active',)

@admin.register(Samity)
class SamityAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'branch', 'meeting_day', 'is_active')
    list_filter = ('branch', 'meeting_day', 'is_active')
    search_fields = ('code', 'name')

@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ('member_no', 'full_name', 'branch', 'samity', 'category', 'phone', 'status', 'approval_status')
    list_filter = ('branch', 'status', 'gender', 'category', 'approval_status')
    search_fields = ('member_no', 'full_name', 'phone', 'national_id')
    readonly_fields = ('created_by', 'approved_by', 'approved_at', 'created_at')



from .models import LoanProduct, LoanApplication, LoanAccount, Installment, Repayment, RepaymentAllocation

@admin.register(LoanProduct)
class LoanProductAdmin(admin.ModelAdmin):
    list_display = ('code','name','interest_method','annual_interest_rate','frequency','is_active')
    list_filter = ('interest_method','frequency','is_active')
    search_fields = ('code','name')

@admin.register(LoanApplication)
class LoanApplicationAdmin(admin.ModelAdmin):
    list_display = ('id','member','product','requested_amount','requested_periods','status','created_at')
    list_filter = ('status','product')
    search_fields = ('member__member_no','member__full_name')

@admin.register(LoanAccount)
class LoanAccountAdmin(admin.ModelAdmin):
    list_display = ('account_no','application','principal_amount','total_interest','disbursed_on','status')
    list_filter = ('status','disbursed_on')
    search_fields = ('account_no','application__member__member_no')

@admin.register(Installment)
class InstallmentAdmin(admin.ModelAdmin):
    list_display = ('loan','number','due_date','principal_due','interest_due','principal_paid','interest_paid','status')
    list_filter = ('status','due_date')

@admin.register(Repayment)
class RepaymentAdmin(admin.ModelAdmin):
    list_display = ('receipt_no','loan','amount','received_on','payment_channel','received_by')
    list_filter = ('payment_channel','received_on')
    search_fields = ('receipt_no','loan__account_no')

@admin.register(RepaymentAllocation)
class RepaymentAllocationAdmin(admin.ModelAdmin):
    list_display = ('repayment','installment','principal_amount','interest_amount')


from .models import SavingsProduct, SavingsAccount, SavingsTransaction, SavingsScheme, SavingsMaturityQuote, ChartOfAccount, JournalEntry, JournalLine, AccountingSettings, TellerClose, FieldCollectionSheet

@admin.register(SavingsProduct)
class SavingsProductAdmin(admin.ModelAdmin):
    list_display = ('code','name','annual_interest_rate','minimum_balance','is_withdrawable','is_active')
    list_filter = ('is_withdrawable','is_active')
    search_fields = ('code','name')

@admin.register(SavingsAccount)
class SavingsAccountAdmin(admin.ModelAdmin):
    list_display = ('account_no','member','product','opened_on','status')
    list_filter = ('status','product')
    search_fields = ('account_no','member__member_no','member__full_name')

@admin.register(SavingsScheme)
class SavingsSchemeAdmin(admin.ModelAdmin):
    list_display=('account','installment_amount','frequency','installment_count','start_date','annual_interest_rate','status')
    readonly_fields=('annual_interest_rate','created_by','created_at','status')
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
    def has_delete_permission(self,request,obj=None): return False


@admin.register(SavingsMaturityQuote)
class SavingsMaturityQuoteAdmin(admin.ModelAdmin):
    list_display=('scheme','quote_date','principal_amount','accrued_interest','maturity_amount','status')
    readonly_fields=('scheme','quote_date','principal_amount','accrued_interest','maturity_amount','status','created_by','created_at','approved_by','approved_at','paid_by','paid_at','payout_transaction','interest_transaction')
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
    def has_delete_permission(self,request,obj=None): return False


@admin.register(SavingsTransaction)
class SavingsTransactionAdmin(admin.ModelAdmin):
    list_display = ('transaction_no','account','transaction_type','amount','transaction_date','channel','received_by')
    list_filter = ('transaction_type','channel','transaction_date')
    search_fields = ('transaction_no','account__account_no','reference')

@admin.register(ChartOfAccount)
class ChartOfAccountAdmin(admin.ModelAdmin):
    list_display = ('code','name','account_type','parent','is_control_account','is_active')
    list_filter = ('account_type','is_control_account','is_active')
    search_fields = ('code','name')

class JournalLineInline(admin.TabularInline):
    model = JournalLine
    extra = 2

@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ('voucher_no','entry_date','narration','status','created_by','posted_by')
    list_filter = ('status','entry_date')
    search_fields = ('voucher_no','narration')
    inlines = [JournalLineInline]
    readonly_fields = ('status','posted_by','posted_at','created_by')


from .models import AuditEvent, StaffProfile

@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'user', 'role', 'branch', 'designation', 'employment_status', 'is_active')
    list_filter = ('role', 'branch', 'designation', 'employment_status', 'is_active')
    search_fields = ('employee_id', 'user__username', 'user__email', 'phone')

@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'action', 'entity_type', 'entity_id')
    list_filter = ('action', 'entity_type', 'created_at')
    search_fields = ('actor__username', 'entity_type', 'entity_id')
    readonly_fields = ('actor', 'action', 'entity_type', 'entity_id', 'details', 'created_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False


@admin.register(AccountingSettings)
class AccountingSettingsAdmin(admin.ModelAdmin):
    fieldsets = (('Operational ledger mapping', {'fields': ('cash_account','bank_account','mobile_money_account','other_receipts_account','loan_receivable_account','loan_interest_income_account','member_savings_liability_account','loan_advance_liability_account','loan_writeoff_expense_account','savings_interest_expense_account')}),)
    def has_add_permission(self, request): return not AccountingSettings.objects.exists()
    def has_delete_permission(self, request, obj=None): return False


@admin.register(TellerClose)
class TellerCloseAdmin(admin.ModelAdmin):
    list_display = ('branch', 'business_date', 'cash_account', 'opening_balance', 'expected_balance', 'counted_balance', 'variance', 'closed_by', 'closed_at')
    list_filter = ('branch', 'business_date', 'status')
    search_fields = ('branch__name', 'cash_account__code', 'cash_account__name')
    readonly_fields = ('expected_balance', 'variance', 'status', 'closed_by', 'closed_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(FieldCollectionSheet)
class FieldCollectionSheetAdmin(admin.ModelAdmin):
    list_display = ('business_date', 'branch', 'samity', 'field_officer', 'total_cash_collected', 'collection_variance', 'cash_handed_over', 'cash_received', 'handover_variance', 'status')
    list_filter = ('branch', 'business_date', 'status')
    search_fields = ('samity__code', 'samity__name', 'field_officer__username')
    readonly_fields = ('cash_repayment_total', 'cash_savings_deposit_total', 'total_cash_collected', 'collection_variance', 'cash_handed_over', 'cash_received', 'handover_variance', 'status', 'submitted_at', 'verified_by', 'verified_at', 'created_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(BankStatementLine)
class BankStatementLineAdmin(admin.ModelAdmin):
    list_display = ('transaction_date', 'branch', 'bank_account', 'amount', 'matched_by', 'matched_at')
    list_filter = ('branch', 'bank_account', 'transaction_date')
    search_fields = ('external_reference', 'description')
    readonly_fields = ('matched_journal_line', 'matched_by', 'matched_at', 'created_by', 'created_at')


from .models import (
    Designation, Investor, LoanPurpose, Holiday, ProcessConfig, ApprovalCeiling,
    ProductMapping, AccountMapping, ApplicationSetting, FamilyGraceRule,
)

@admin.register(Designation)
class DesignationAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')


@admin.register(Investor)
class InvestorAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'investor_type', 'opening_investment', 'status')
    list_filter = ('investor_type', 'status')
    search_fields = ('code', 'name', 'phone')


@admin.register(LoanPurpose)
class LoanPurposeAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')


@admin.register(Holiday)
class HolidayAdmin(admin.ModelAdmin):
    list_display = ('holiday_date', 'name', 'holiday_type', 'branch', 'repeats_annually', 'is_active')
    list_filter = ('holiday_type', 'branch', 'is_active')
    search_fields = ('name',)


@admin.register(ProcessConfig)
class ProcessConfigAdmin(admin.ModelAdmin):
    list_display = ('key', 'name', 'is_active', 'updated_at')
    list_filter = ('is_active',)
    search_fields = ('key', 'name')


@admin.register(ApprovalCeiling)
class ApprovalCeilingAdmin(admin.ModelAdmin):
    list_display = ('role', 'designation', 'loan_product', 'maximum_amount', 'requires_second_approval', 'is_active')
    list_filter = ('role', 'is_active')


@admin.register(ProductMapping)
class ProductMappingAdmin(admin.ModelAdmin):
    list_display = ('loan_product', 'purpose', 'designation', 'is_active')
    list_filter = ('purpose', 'is_active')


@admin.register(AccountMapping)
class AccountMappingAdmin(admin.ModelAdmin):
    list_display = ('key', 'name', 'loan_product', 'savings_product', 'debit_account', 'credit_account', 'is_active')
    list_filter = ('is_active',)


@admin.register(ApplicationSetting)
class ApplicationSettingAdmin(admin.ModelAdmin):
    list_display = ('key', 'is_public', 'updated_at')
    list_filter = ('is_public',)
    search_fields = ('key',)


@admin.register(FamilyGraceRule)
class FamilyGraceRuleAdmin(admin.ModelAdmin):
    list_display = ('name', 'loan_product', 'grace_days', 'is_active')
    list_filter = ('is_active',)


@admin.register(WorkingAreaLog)
class WorkingAreaLogAdmin(admin.ModelAdmin):
    list_display = ('work_date', 'employee', 'branch', 'samity', 'area_name', 'activity', 'member_visits', 'status')
    list_filter = ('branch', 'work_date', 'status')
    search_fields = ('employee__username', 'area_name', 'activity', 'samity__code')
    readonly_fields = ('employee', 'branch', 'samity', 'work_date', 'area_name', 'activity', 'start_time', 'end_time', 'member_visits', 'latitude', 'longitude', 'notes', 'status', 'reviewed_by', 'reviewed_at', 'created_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(MemberGroup)
class MemberGroupAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'branch', 'samity', 'is_active')
    list_filter = ('branch', 'is_active')
    search_fields = ('code', 'name')


@admin.register(MemberCategory)
class MemberCategoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')


@admin.register(MemberDetail)
class MemberDetailAdmin(admin.ModelAdmin):
    list_display = ('member', 'marital_status', 'village', 'upazila', 'kyc_verified')
    list_filter = ('kyc_verified', 'marital_status')
    search_fields = ('member__member_no', 'member__full_name', 'village', 'upazila')
    readonly_fields = ('kyc_verified_by', 'kyc_verified_at', 'updated_at')


@admin.register(MemberPassbookStock)
class MemberPassbookStockAdmin(admin.ModelAdmin):
    list_display = ('stock_reference', 'branch', 'serial_start', 'serial_end', 'received_quantity', 'issued_quantity', 'available_quantity', 'received_on')
    list_filter = ('branch', 'received_on')
    search_fields = ('stock_reference',)
    readonly_fields = ('created_by', 'created_at')


@admin.register(MemberPassbook)
class MemberPassbookAdmin(admin.ModelAdmin):
    list_display = ('member', 'stock', 'serial_no', 'issued_on', 'issued_by', 'status')
    list_filter = ('status', 'issued_on')
    search_fields = ('member__member_no', 'member__full_name', 'stock__stock_reference')
    readonly_fields = ('issued_by', 'created_at')


from .models import OpeningBalanceBatch, OpeningBalanceLine

class OpeningBalanceLineInline(admin.TabularInline):
    model = OpeningBalanceLine
    extra = 0
    readonly_fields = ('account', 'debit', 'credit', 'description')

@admin.register(OpeningBalanceBatch)
class OpeningBalanceBatchAdmin(admin.ModelAdmin):
    list_display = ('reference', 'branch', 'as_of_date', 'status', 'created_by', 'posted_by', 'journal_entry')
    list_filter = ('branch', 'status', 'as_of_date')
    search_fields = ('reference', 'branch__code', 'branch__name')
    readonly_fields = ('status', 'created_by', 'submitted_by', 'submitted_at', 'posted_by', 'posted_at', 'journal_entry', 'created_at')
    inlines = [OpeningBalanceLineInline]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


from .models import MemberOpeningBalanceBatch, MemberOpeningBalanceLine

class MemberOpeningBalanceLineInline(admin.TabularInline):
    model = MemberOpeningBalanceLine
    extra = 0
    can_delete = False
    readonly_fields = ('account_type', 'member', 'account_no', 'loan_product', 'savings_product', 'disbursed_on', 'opened_on', 'principal_outstanding', 'interest_outstanding', 'savings_balance', 'schedule', 'loan_account', 'savings_account')

@admin.register(MemberOpeningBalanceBatch)
class MemberOpeningBalanceBatchAdmin(admin.ModelAdmin):
    list_display = ('reference', 'branch', 'as_of_date', 'status', 'created_by', 'posted_by', 'reconciled_by')
    list_filter = ('branch', 'status', 'as_of_date')
    search_fields = ('reference', 'branch__code', 'branch__name')
    readonly_fields = ('status', 'created_by', 'submitted_by', 'submitted_at', 'posted_by', 'posted_at', 'reconciled_by', 'reconciled_at', 'reconciliation', 'created_at')
    inlines = [MemberOpeningBalanceLineInline]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

from .models import LoanAdvanceReceipt, LoanAdvanceAdjustment

class LoanAdvanceAdjustmentInline(admin.TabularInline):
    model = LoanAdvanceAdjustment
    extra = 0
    can_delete = False
    readonly_fields = ('installment','amount','principal_amount','interest_amount','adjusted_on','created_by','created_at')

@admin.register(LoanAdvanceReceipt)
class LoanAdvanceReceiptAdmin(admin.ModelAdmin):
    list_display = ('receipt_no','loan','amount','received_on','payment_channel','received_by')
    search_fields = ('receipt_no','loan__account_no','loan__application__member__member_no')
    readonly_fields = ('loan','receipt_no','amount','received_on','payment_channel','reference','received_by','created_at')
    inlines = [LoanAdvanceAdjustmentInline]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

from .models import LoanRebate, LoanRebateAllocation, LoanWriteOff, LoanWriteOffAllocation

class LoanRebateAllocationInline(admin.TabularInline):
    model = LoanRebateAllocation
    extra = 0
    can_delete = False
    readonly_fields = ('installment','amount','created_at')

@admin.register(LoanRebate)
class LoanRebateAdmin(admin.ModelAdmin):
    list_display = ('reference','loan','amount','status','requested_by','approved_by','effective_on')
    readonly_fields = tuple(field.name for field in LoanRebate._meta.fields)
    inlines = [LoanRebateAllocationInline]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

class LoanWriteOffAllocationInline(admin.TabularInline):
    model = LoanWriteOffAllocation
    extra = 0
    can_delete = False
    readonly_fields = ('installment','principal_amount','created_at')

@admin.register(LoanWriteOff)
class LoanWriteOffAdmin(admin.ModelAdmin):
    list_display = ('reference','loan','principal_amount','status','requested_by','approved_by','effective_on')
    readonly_fields = tuple(field.name for field in LoanWriteOff._meta.fields)
    inlines = [LoanWriteOffAllocationInline]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


from .models import TransactionReversal

@admin.register(TransactionReversal)
class TransactionReversalAdmin(admin.ModelAdmin):
    list_display = ('id', 'repayment', 'savings_transaction', 'reversed_by', 'reversal_journal', 'created_at')
    readonly_fields = ('repayment', 'savings_transaction', 'reason', 'reversed_by', 'reversal_journal', 'created_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


from .models import RecoveryFollowUp, LoanRescheduleRequest

@admin.register(RecoveryFollowUp)
class RecoveryFollowUpAdmin(admin.ModelAdmin):
    list_display = ('loan','follow_up_date','method','outcome','officer','next_follow_up_date')
    list_filter = ('method','outcome','follow_up_date')
    search_fields = ('loan__account_no','loan__application__member__member_no','loan__application__member__full_name')
    readonly_fields = tuple(field.name for field in RecoveryFollowUp._meta.fields)
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(LoanRescheduleRequest)
class LoanRescheduleRequestAdmin(admin.ModelAdmin):
    list_display = ('reference','loan','effective_on','status','requested_by','approved_by')
    readonly_fields = tuple(field.name for field in LoanRescheduleRequest._meta.fields)
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


from .models import CollectionTarget

@admin.register(CollectionTarget)
class CollectionTargetAdmin(admin.ModelAdmin):
    list_display = ('branch','officer','period_start','period_end','loan_collection_target','savings_collection_target','member_visit_target')
    list_filter = ('branch','period_start','period_end')
    search_fields = ('officer__username','officer__first_name','officer__last_name')
    readonly_fields = ('created_by','created_at','updated_at')
