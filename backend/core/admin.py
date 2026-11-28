from django.contrib import admin
from .models import Organization, Branch, StaffProfile, AuditEvent, Samity, Member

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
    list_display = ('member_no', 'full_name', 'branch', 'samity', 'phone', 'status')
    list_filter = ('branch', 'status', 'gender')
    search_fields = ('member_no', 'full_name', 'phone')

admin.site.register(StaffProfile)
admin.site.register(AuditEvent)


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
