from django.conf import settings
from django.db import models

class Organization(models.Model):
    name = models.CharField(max_length=200, default='South Bangla Polli Sangstha')
    short_name = models.CharField(max_length=80, default='SBPS')
    registration_reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.short_name

class Branch(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='branches')
    name = models.CharField(max_length=160)
    code = models.CharField(max_length=30, unique=True)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return f'{self.code} - {self.name}'

class StaffProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True, blank=True)
    role = models.CharField(max_length=40, choices=[('admin','Administrator'),('manager','Branch Manager'),('accountant','Accountant'),('field_officer','Field Officer'),('auditor','Auditor')])
    def __str__(self): return self.user.get_username()

class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=100, blank=True)
    entity_id = models.CharField(max_length=100, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    class Meta: ordering = ['-created_at']
