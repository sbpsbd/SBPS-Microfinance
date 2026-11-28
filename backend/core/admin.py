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
