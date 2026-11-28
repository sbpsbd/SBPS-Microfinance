from decimal import Decimal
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
    role = models.CharField(max_length=40, choices=[('admin','Administrator'),('manager','Branch Manager'),('accountant','Accountant'),('field_officer','Field Officer'),('cashier','Cashier'),('auditor','Auditor')])
    employee_id = models.CharField(max_length=40, unique=True, null=True, blank=True)
    designation = models.ForeignKey('Designation', on_delete=models.PROTECT, null=True, blank=True, related_name='employees')
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    joined_on = models.DateField(null=True, blank=True)
    employment_status = models.CharField(max_length=12, choices=[('active','Active'),('inactive','Inactive'),('resigned','Resigned')], default='active')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.employee_id or self.user.get_username()


class WorkingAreaLog(models.Model):
    STATUSES = [('draft', 'Draft'), ('submitted', 'Submitted'), ('approved', 'Approved')]
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='working_area_logs')
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='working_area_logs')
    samity = models.ForeignKey('Samity', on_delete=models.PROTECT, null=True, blank=True, related_name='working_area_logs')
    work_date = models.DateField()
    area_name = models.CharField(max_length=180)
    activity = models.CharField(max_length=180)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    member_visits = models.PositiveIntegerField(default=0)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='draft')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='working_logs_reviewed')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-work_date', '-created_at']
    def __str__(self): return f'{self.employee} - {self.work_date} - {self.area_name}'


class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=100, blank=True)
    entity_id = models.CharField(max_length=100, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    class Meta: ordering = ['-created_at']


class Samity(models.Model):
    WEEKDAYS = [('saturday','Saturday'),('sunday','Sunday'),('monday','Monday'),('tuesday','Tuesday'),('wednesday','Wednesday'),('thursday','Thursday'),('friday','Friday')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='samities')
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=160)
    meeting_day = models.CharField(max_length=12, choices=WEEKDAYS, blank=True)
    meeting_location = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        verbose_name_plural = 'samities'
        ordering = ['code']
    def __str__(self): return f'{self.code} - {self.name}'

class MemberGroup(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='member_groups')
    samity = models.ForeignKey(Samity, on_delete=models.PROTECT, related_name='member_groups', null=True, blank=True)
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=160)
    meeting_day = models.CharField(max_length=12, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['code']
        constraints = [models.UniqueConstraint(fields=['branch', 'code'], name='unique_member_group_branch_code')]
    def __str__(self): return f'{self.code} - {self.name}'


class MemberCategory(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name


class Member(models.Model):
    GENDERS = [('female','Female'),('male','Male'),('other','Other')]
    STATUSES = [('active','Active'),('inactive','Inactive'),('closed','Closed')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='members')
    samity = models.ForeignKey(Samity, on_delete=models.PROTECT, related_name='members', null=True, blank=True)
    group = models.ForeignKey(MemberGroup, on_delete=models.PROTECT, related_name='members', null=True, blank=True)
    category = models.ForeignKey(MemberCategory, on_delete=models.PROTECT, related_name='members', null=True, blank=True)
    member_no = models.CharField(max_length=50, unique=True)
    full_name = models.CharField(max_length=180)
    guardian_name = models.CharField(max_length=180, blank=True)
    father_name = models.CharField(max_length=180, blank=True)
    mother_name = models.CharField(max_length=180, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    national_id = models.CharField(max_length=40, blank=True)
    birth_registration_no = models.CharField(max_length=40, blank=True)
    occupation = models.CharField(max_length=100, blank=True)
    nominee_name = models.CharField(max_length=180, blank=True)
    nominee_relation = models.CharField(max_length=80, blank=True)
    nominee_phone = models.CharField(max_length=30, blank=True)
    photo_url = models.URLField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    gender = models.CharField(max_length=10, choices=GENDERS, blank=True)
    joined_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='active')
    approval_status = models.CharField(max_length=12, choices=[('pending','Pending'),('approved','Approved'),('rejected','Rejected')], default='pending')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='members_approved')
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='members_created')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['member_no']
    def __str__(self): return f'{self.member_no} - {self.full_name}'


class MemberDetail(models.Model):
    member = models.OneToOneField(Member, on_delete=models.PROTECT, related_name='details')
    marital_status = models.CharField(max_length=20, blank=True)
    spouse_name = models.CharField(max_length=180, blank=True)
    education = models.CharField(max_length=100, blank=True)
    household_size = models.PositiveSmallIntegerField(null=True, blank=True)
    village = models.CharField(max_length=120, blank=True)
    union_name = models.CharField(max_length=120, blank=True)
    upazila = models.CharField(max_length=120, blank=True)
    district = models.CharField(max_length=120, blank=True)
    nominee_national_id = models.CharField(max_length=40, blank=True)
    kyc_verified = models.BooleanField(default=False)
    kyc_verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    kyc_verified_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return f'Details: {self.member.member_no}'


class MemberPassbookStock(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='passbook_stocks')
    stock_reference = models.CharField(max_length=60)
    serial_start = models.PositiveIntegerField()
    serial_end = models.PositiveIntegerField()
    received_on = models.DateField()
    received_quantity = models.PositiveIntegerField()
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['branch', 'stock_reference'], name='unique_passbook_stock_reference'), models.CheckConstraint(condition=models.Q(serial_end__gte=models.F('serial_start')), name='passbook_serial_range_valid'), models.CheckConstraint(condition=models.Q(received_quantity__gt=0), name='passbook_stock_qty_positive')]
    @property
    def issued_quantity(self): return self.passbooks.count()
    @property
    def available_quantity(self): return self.received_quantity - self.issued_quantity
    def __str__(self): return self.stock_reference


class MemberPassbook(models.Model):
    STATUSES = [('active','Active'),('replaced','Replaced'),('lost','Lost'),('cancelled','Cancelled')]
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='passbooks')
    stock = models.ForeignKey(MemberPassbookStock, on_delete=models.PROTECT, related_name='passbooks')
    serial_no = models.PositiveIntegerField()
    issued_on = models.DateField()
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=STATUSES, default='active')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['stock', 'serial_no'], name='unique_passbook_stock_serial'), models.UniqueConstraint(fields=['member'], condition=models.Q(status='active'), name='one_active_passbook_per_member')]
        ordering = ['-issued_on', '-id']
    def __str__(self): return f'{self.member.member_no} - {self.serial_no}'


class LoanProduct(models.Model):
    METHODS = [('flat','Flat rate'),('reducing','Reducing balance')]
    FREQUENCIES = [('weekly','Weekly'),('monthly','Monthly')]
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=30, unique=True)
    interest_method = models.CharField(max_length=12, choices=METHODS, default='flat')
    annual_interest_rate = models.DecimalField(max_digits=7, decimal_places=4)
    frequency = models.CharField(max_length=10, choices=FREQUENCIES, default='weekly')
    min_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    max_amount = models.DecimalField(max_digits=14, decimal_places=2)
    min_periods = models.PositiveSmallIntegerField(default=1)
    max_periods = models.PositiveSmallIntegerField(default=52)
    is_active = models.BooleanField(default=True)
    def __str__(self): return f'{self.code} - {self.name}'

class LoanApplication(models.Model):
    STATUSES = [('submitted','Submitted'),('pending_second_approval','Pending second approval'),('approved','Approved'),('rejected','Rejected'),('disbursed','Disbursed')]
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='loan_applications')
    product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, related_name='applications')
    requested_amount = models.DecimalField(max_digits=14, decimal_places=2)
    requested_periods = models.PositiveSmallIntegerField()
    purpose = models.TextField()
    status = models.CharField(max_length=24, choices=STATUSES, default='submitted')
    applied_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_applications_created')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_applications_reviewed')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    first_approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_applications_first_approved')
    first_approved_at = models.DateTimeField(null=True, blank=True)
    second_approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_applications_second_approved')
    second_approved_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'Application #{self.pk} - {self.member.member_no}'

class LoanAccount(models.Model):
    STATUSES = [('active','Active'),('closed','Closed')]
    application = models.OneToOneField(LoanApplication, on_delete=models.PROTECT, related_name='loan_account')
    account_no = models.CharField(max_length=50, unique=True)
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    total_interest = models.DecimalField(max_digits=14, decimal_places=2)
    disbursed_on = models.DateField()
    status = models.CharField(max_length=10, choices=STATUSES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.account_no

class Installment(models.Model):
    STATUSES = [('pending','Pending'),('partial','Partial'),('paid','Paid')]
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='installments')
    number = models.PositiveSmallIntegerField()
    due_date = models.DateField()
    principal_due = models.DecimalField(max_digits=14, decimal_places=2)
    interest_due = models.DecimalField(max_digits=14, decimal_places=2)
    principal_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    interest_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=10, choices=STATUSES, default='pending')
    class Meta:
        ordering = ['due_date','number']
        constraints = [models.UniqueConstraint(fields=['loan','number'], name='unique_loan_installment_number')]
    @property
    def outstanding(self): return (self.principal_due - self.principal_paid) + (self.interest_due - self.interest_paid)

class Repayment(models.Model):
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='repayments')
    receipt_no = models.CharField(max_length=60, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    received_on = models.DateField()
    payment_channel = models.CharField(max_length=20, choices=[('cash','Cash'),('bank','Bank'),('bkash','bKash'),('nagad','Nagad'),('other','Other')], default='cash')
    reference = models.CharField(max_length=100, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.receipt_no


class RepaymentAllocation(models.Model):
    repayment = models.ForeignKey(Repayment, on_delete=models.PROTECT, related_name='allocations')
    installment = models.ForeignKey(Installment, on_delete=models.PROTECT, related_name='repayment_allocations')
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    interest_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['repayment','installment'], name='unique_repayment_installment_allocation')]


class LoanAdvanceReceipt(models.Model):
    """Cash/bank received ahead of scheduled loan installments; held as a liability until applied."""
    CHANNELS = [('cash','Cash'),('bank','Bank'),('bkash','bKash'),('nagad','Nagad'),('other','Other')]
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='advance_receipts')
    receipt_no = models.CharField(max_length=60, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    received_on = models.DateField()
    payment_channel = models.CharField(max_length=20, choices=CHANNELS, default='cash')
    reference = models.CharField(max_length=100, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_advances_received')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-received_on', '-created_at']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='loan_advance_amount_positive')]
    @property
    def applied_amount(self):
        return self.adjustments.aggregate(total=models.Sum('amount'))['total'] or Decimal('0.00')
    @property
    def available_balance(self):
        return self.amount - self.applied_amount
    def __str__(self): return self.receipt_no


class LoanAdvanceAdjustment(models.Model):
    """Allocation of an advance liability to a future scheduled installment."""
    receipt = models.ForeignKey(LoanAdvanceReceipt, on_delete=models.PROTECT, related_name='adjustments')
    installment = models.ForeignKey(Installment, on_delete=models.PROTECT, related_name='advance_adjustments')
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    interest_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    adjusted_on = models.DateField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_advance_adjustments')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['adjusted_on', 'id']
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name='loan_advance_adjustment_positive'),
            models.CheckConstraint(condition=models.Q(principal_amount__gte=0) & models.Q(interest_amount__gte=0), name='loan_advance_split_nonnegative'),
        ]
    def __str__(self): return f'{self.receipt.receipt_no} -> {self.installment}'


class LoanRebate(models.Model):
    """Maker-checker request to waive unpaid scheduled interest; no cash is received."""
    STATUSES = [('pending','Pending'),('approved','Approved'),('rejected','Rejected')]
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='rebates')
    reference = models.CharField(max_length=60, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField()
    effective_on = models.DateField()
    status = models.CharField(max_length=12, choices=STATUSES, default='pending')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_rebates_requested')
    requested_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_rebates_approved')
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_rebates_rejected')
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    class Meta:
        ordering = ['-requested_at']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='loan_rebate_amount_positive')]
    def __str__(self): return self.reference


class LoanRebateAllocation(models.Model):
    rebate = models.ForeignKey(LoanRebate, on_delete=models.PROTECT, related_name='allocations')
    installment = models.ForeignKey(Installment, on_delete=models.PROTECT, related_name='rebate_allocations')
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['rebate','installment'], name='unique_rebate_installment_allocation')]


class LoanWriteOff(models.Model):
    """Maker-checker principal write-off; interest concessions are handled by LoanRebate."""
    STATUSES = [('pending','Pending'),('approved','Approved'),('rejected','Rejected')]
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='writeoffs')
    reference = models.CharField(max_length=60, unique=True)
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField()
    effective_on = models.DateField()
    status = models.CharField(max_length=12, choices=STATUSES, default='pending')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_writeoffs_requested')
    requested_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_writeoffs_approved')
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_writeoffs_rejected')
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    journal_entry = models.OneToOneField('JournalEntry', on_delete=models.PROTECT, null=True, blank=True, related_name='loan_writeoff')
    class Meta:
        ordering = ['-requested_at']
        constraints = [models.CheckConstraint(condition=models.Q(principal_amount__gt=0), name='loan_writeoff_principal_positive')]
    def __str__(self): return self.reference


class LoanWriteOffAllocation(models.Model):
    writeoff = models.ForeignKey(LoanWriteOff, on_delete=models.PROTECT, related_name='allocations')
    installment = models.ForeignKey(Installment, on_delete=models.PROTECT, related_name='writeoff_allocations')
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['writeoff','installment'], name='unique_writeoff_installment_allocation')]


class SavingsProduct(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=30, unique=True)
    annual_interest_rate = models.DecimalField(max_digits=7, decimal_places=4, default=0)
    minimum_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    is_withdrawable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return f'{self.code} - {self.name}'

class SavingsAccount(models.Model):
    STATUSES = [('active','Active'),('closed','Closed')]
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='savings_accounts')
    product = models.ForeignKey(SavingsProduct, on_delete=models.PROTECT, related_name='accounts')
    account_no = models.CharField(max_length=50, unique=True)
    opened_on = models.DateField()
    status = models.CharField(max_length=10, choices=STATUSES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.account_no
    @property
    def balance(self):
        totals = self.transactions.aggregate(
            deposits=models.Sum('amount', filter=models.Q(transaction_type='deposit')),
            withdrawals=models.Sum('amount', filter=models.Q(transaction_type='withdrawal')),
            interest=models.Sum('amount', filter=models.Q(transaction_type='interest')),
        )
        return (totals['deposits'] or 0) + (totals['interest'] or 0) - (totals['withdrawals'] or 0)

class SavingsTransaction(models.Model):
    TYPES = [('deposit','Deposit'),('withdrawal','Withdrawal'),('interest','Interest')]
    CHANNELS = [('cash','Cash'),('bank','Bank'),('bkash','bKash'),('nagad','Nagad'),('other','Other')]
    account = models.ForeignKey(SavingsAccount, on_delete=models.PROTECT, related_name='transactions')
    transaction_no = models.CharField(max_length=60, unique=True)
    transaction_type = models.CharField(max_length=12, choices=TYPES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    transaction_date = models.DateField()
    channel = models.CharField(max_length=20, choices=CHANNELS, default='cash')
    reference = models.CharField(max_length=100, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ['-transaction_date','-created_at']
    def __str__(self): return self.transaction_no



class SavingsScheme(models.Model):
    FREQUENCIES = [('weekly','Weekly'),('monthly','Monthly')]
    STATUSES = [('active','Active'),('matured','Matured'),('closed','Closed')]
    account = models.OneToOneField(SavingsAccount,on_delete=models.PROTECT,related_name='scheme')
    installment_amount = models.DecimalField(max_digits=14,decimal_places=2)
    frequency = models.CharField(max_length=10,choices=FREQUENCIES)
    installment_count = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    annual_interest_rate = models.DecimalField(max_digits=7,decimal_places=4)
    status = models.CharField(max_length=10,choices=STATUSES,default='active')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='savings_schemes_created')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(installment_amount__gt=0),name='savings_scheme_installment_positive'),
            models.CheckConstraint(condition=models.Q(installment_count__gt=0),name='savings_scheme_term_positive'),
            models.CheckConstraint(condition=models.Q(annual_interest_rate__gte=0),name='savings_scheme_rate_nonnegative'),
        ]
        ordering = ['-start_date','account_id']
    @property
    def maturity_date(self):
        if self.frequency == 'monthly':
            month_index=self.start_date.month-1+self.installment_count
            year=self.start_date.year+month_index//12
            month=month_index%12+1
            from calendar import monthrange
            return self.start_date.replace(year=year,month=month,day=min(self.start_date.day,monthrange(year,month)[1]))
        from datetime import timedelta
        return self.start_date+timedelta(weeks=self.installment_count)
    def __str__(self): return f'{self.account.account_no} - {self.frequency} DPS'


class SavingsMaturityQuote(models.Model):
    STATUSES = [('pending','Pending approval'),('approved','Approved'),('paid','Paid')]
    scheme = models.OneToOneField(SavingsScheme,on_delete=models.PROTECT,related_name='maturity_quote')
    quote_date = models.DateField()
    principal_amount = models.DecimalField(max_digits=14,decimal_places=2)
    accrued_interest = models.DecimalField(max_digits=14,decimal_places=2)
    maturity_amount = models.DecimalField(max_digits=14,decimal_places=2)
    status = models.CharField(max_length=10,choices=STATUSES,default='pending')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='savings_maturity_quotes_created')
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='savings_maturity_quotes_approved')
    approved_at = models.DateTimeField(null=True,blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='savings_maturity_quotes_paid')
    paid_at = models.DateTimeField(null=True,blank=True)
    payout_transaction = models.ForeignKey('SavingsTransaction',on_delete=models.PROTECT,null=True,blank=True,related_name='maturity_payouts')
    interest_transaction = models.ForeignKey('SavingsTransaction',on_delete=models.PROTECT,null=True,blank=True,related_name='maturity_interest_credits')
    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(principal_amount__gt=0),name='savings_maturity_principal_positive'),
            models.CheckConstraint(condition=models.Q(accrued_interest__gte=0),name='savings_maturity_interest_nonnegative'),
            models.CheckConstraint(condition=models.Q(maturity_amount__gt=0),name='savings_maturity_amount_positive'),
        ]
        ordering = ['-quote_date','-created_at']
    def __str__(self): return f'{self.scheme.account.account_no} - {self.quote_date} - {self.status}'


class CollectionTarget(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='collection_targets')
    officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='collection_targets')
    period_start = models.DateField()
    period_end = models.DateField()
    loan_collection_target = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    savings_collection_target = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    member_visit_target = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='collection_targets_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['-period_start','branch_id','officer_id']
        constraints = [
            models.UniqueConstraint(fields=['branch','officer','period_start','period_end'], name='unique_branch_officer_collection_target_period'),
            models.CheckConstraint(condition=models.Q(period_end__gte=models.F('period_start')), name='collection_target_valid_period'),
            models.CheckConstraint(condition=models.Q(loan_collection_target__gte=0), name='collection_target_loan_nonnegative'),
            models.CheckConstraint(condition=models.Q(savings_collection_target__gte=0), name='collection_target_savings_nonnegative'),
        ]
    def __str__(self):
        return f'{self.officer} {self.period_start} - {self.period_end}'


class RecoveryFollowUp(models.Model):
    METHODS = [('visit','Field visit'),('phone','Phone call'),('message','SMS/message'),('meeting','Meeting'),('other','Other')]
    OUTCOMES = [('no_contact','No contact'),('contacted','Contacted'),('promise_to_pay','Promise to pay'),('part_payment','Part payment'),('dispute','Dispute raised'),('legal_review','Escalated for review'),('other','Other')]
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='recovery_followups')
    follow_up_date = models.DateField()
    method = models.CharField(max_length=12, choices=METHODS)
    outcome = models.CharField(max_length=20, choices=OUTCOMES)
    promise_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    promise_date = models.DateField(null=True, blank=True)
    next_follow_up_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_recovery_followups')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['-follow_up_date','-created_at']
        constraints = [
            models.CheckConstraint(condition=models.Q(promise_amount__isnull=True) | models.Q(promise_amount__gt=0), name='recovery_promise_amount_positive'),
        ]
    def __str__(self):
        return f'{self.loan.account_no} - {self.follow_up_date} - {self.outcome}'


class LoanRescheduleRequest(models.Model):
    STATUSES = [('pending','Pending'),('approved','Approved'),('rejected','Rejected')]
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='reschedule_requests')
    reference = models.CharField(max_length=60, unique=True)
    reason = models.TextField()
    effective_on = models.DateField()
    previous_schedule = models.JSONField(default=list)
    proposed_schedule = models.JSONField(default=list)
    status = models.CharField(max_length=12, choices=STATUSES, default='pending')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='loan_reschedules_requested')
    requested_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_reschedules_approved')
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_reschedules_rejected')
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    class Meta:
        ordering = ['-requested_at']
    def __str__(self):
        return self.reference


class TransactionReversal(models.Model):
    """Immutable audit link for an independently performed repayment or savings reversal."""
    repayment = models.OneToOneField('Repayment', on_delete=models.PROTECT, null=True, blank=True, related_name='transaction_reversal')
    savings_transaction = models.OneToOneField('SavingsTransaction', on_delete=models.PROTECT, null=True, blank=True, related_name='transaction_reversal')
    reason = models.TextField()
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sbps_transaction_reversals')
    reversal_journal = models.OneToOneField('JournalEntry', on_delete=models.PROTECT, related_name='source_transaction_reversal')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(repayment__isnull=False, savings_transaction__isnull=True) |
                           models.Q(repayment__isnull=True, savings_transaction__isnull=False)),
                name='transaction_reversal_exactly_one_source',
            )
        ]
        ordering = ['-created_at']

    def __str__(self):
        source = self.repayment.receipt_no if self.repayment_id else self.savings_transaction.transaction_no
        return f'Reversal of {source}'


class ChartOfAccount(models.Model):
    TYPES = [('asset','Asset'),('liability','Liability'),('equity','Equity'),('income','Income'),('expense','Expense')]
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=160)
    account_type = models.CharField(max_length=12, choices=TYPES)
    parent = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='children')
    is_control_account = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    def __str__(self): return f'{self.code} - {self.name}'

class AccountingSettings(models.Model):
    """Organization-wide ledger mapping. Configure once in Django admin before posting operations."""
    cash_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_cash_settings')
    bank_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_bank_settings')
    mobile_money_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_mobile_settings')
    other_receipts_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_other_receipts_settings')
    loan_receivable_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_loan_settings')
    loan_interest_income_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_interest_settings')
    member_savings_liability_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_savings_settings')
    loan_advance_liability_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_loan_advance_settings', null=True, blank=True)
    loan_writeoff_expense_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_loan_writeoff_settings', null=True, blank=True)
    savings_interest_expense_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='accounting_savings_interest_expense_settings', null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return 'SBPS accounting configuration'


class JournalEntry(models.Model):
    STATUSES = [('draft','Draft'),('posted','Posted')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='journal_entries', null=True, blank=True)
    voucher_no = models.CharField(max_length=60, unique=True)
    source_reference = models.CharField(max_length=120, unique=True, null=True, blank=True)
    reversal_of = models.OneToOneField('self', on_delete=models.PROTECT, null=True, blank=True, related_name='reversal_entry')
    entry_date = models.DateField()
    narration = models.TextField()
    status = models.CharField(max_length=10, choices=STATUSES, default='draft')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='journal_entries_created')
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='journal_entries_posted')
    posted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ['-entry_date','-created_at']
    def __str__(self): return self.voucher_no

class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name='lines')
    account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='journal_lines')
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    description = models.CharField(max_length=255, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=(models.Q(debit__gte=0) & models.Q(credit__gte=0)), name='journal_line_nonnegative_amounts')]
    def __str__(self): return f'{self.entry.voucher_no} - {self.account.code}'


class TellerClose(models.Model):
    """Daily branch cash count reconciled against posted cash-ledger movements."""
    STATUSES = [('closed', 'Closed')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='teller_closes')
    business_date = models.DateField()
    cash_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='teller_closes')
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2)
    expected_balance = models.DecimalField(max_digits=14, decimal_places=2)
    counted_balance = models.DecimalField(max_digits=14, decimal_places=2)
    variance = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUSES, default='closed')
    notes = models.TextField(blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='teller_closes')
    closed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-business_date', '-closed_at']
        constraints = [
            models.UniqueConstraint(fields=['branch', 'business_date', 'cash_account'], name='unique_branch_day_cash_close')
        ]

    def __str__(self):
        return f'{self.branch.code} cash close {self.business_date}'


class BankStatementLine(models.Model):
    """Imported bank statement row; matching never changes the general ledger."""
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='bank_statement_lines')
    bank_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='bank_statement_lines')
    transaction_date = models.DateField()
    external_reference = models.CharField(max_length=120, blank=True)
    description = models.CharField(max_length=500, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, help_text='Positive for bank credits/deposits; negative for bank debits/withdrawals.')
    matched_journal_line = models.OneToOneField(JournalLine, on_delete=models.PROTECT, null=True, blank=True, related_name='bank_statement_match')
    matched_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='bank_statement_matches')
    matched_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='bank_statement_lines_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-transaction_date', '-created_at']
        constraints = [
            models.UniqueConstraint(fields=['branch', 'bank_account', 'transaction_date', 'external_reference'], condition=~models.Q(external_reference=''), name='unique_bank_statement_external_ref'),
            models.CheckConstraint(condition=~models.Q(amount=0), name='bank_statement_nonzero_amount'),
        ]

    @property
    def is_matched(self):
        return self.matched_journal_line_id is not None

    def __str__(self):
        return f'{self.bank_account.code} {self.transaction_date} {self.amount}'


class FieldCollectionSheet(models.Model):
    STATUSES = [('draft', 'Draft'), ('submitted', 'Submitted'), ('verified', 'Verified')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='field_collection_sheets')
    samity = models.ForeignKey(Samity, on_delete=models.PROTECT, related_name='collection_sheets')
    business_date = models.DateField()
    field_officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='field_collection_sheets')
    cash_repayment_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cash_savings_deposit_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_cash_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    collection_variance = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    cash_handed_over = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    cash_received = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    handover_variance = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='draft')
    notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='collection_sheets_verified')
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-business_date', '-created_at']
        constraints = [models.UniqueConstraint(fields=['field_officer', 'samity', 'business_date'], name='unique_officer_samity_collection_day')]

    def __str__(self):
        return f'{self.samity.code} {self.business_date} - {self.field_officer}'


# Organization-wide configuration masters inspired by common MFI setup workflows.
class Designation(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'{self.code} - {self.name}'


class Investor(models.Model):
    TYPES = [('individual', 'Individual'), ('institution', 'Institution'), ('other', 'Other')]
    STATUSES = [('active', 'Active'), ('inactive', 'Inactive'), ('closed', 'Closed')]
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=180)
    investor_type = models.CharField(max_length=20, choices=TYPES, default='individual')
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    opening_investment = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'{self.code} - {self.name}'


class LoanPurpose(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'{self.code} - {self.name}'


class Holiday(models.Model):
    TYPES = [('public', 'Public'), ('organizational', 'Organizational'), ('branch', 'Branch-specific')]
    name = models.CharField(max_length=160)
    holiday_date = models.DateField()
    holiday_type = models.CharField(max_length=20, choices=TYPES, default='public')
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True, blank=True, related_name='holidays')
    repeats_annually = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ['holiday_date', 'name']
        constraints = [models.UniqueConstraint(fields=['name', 'holiday_date', 'branch'], name='unique_holiday_name_date_branch')]
    def __str__(self): return f'{self.name} - {self.holiday_date}'


class ProcessConfig(models.Model):
    """Time/process rules stored as validated configuration, not executable code."""
    key = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=140)
    value = models.JSONField(default=dict, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.name


class ApprovalCeiling(models.Model):
    ROLES = [('admin', 'Administrator'), ('manager', 'Branch Manager'), ('accountant', 'Accountant'), ('field_officer', 'Field Officer'), ('cashier', 'Cashier')]
    role = models.CharField(max_length=30, choices=ROLES)
    designation = models.ForeignKey(Designation, on_delete=models.PROTECT, null=True, blank=True, related_name='approval_ceilings')
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='approval_ceilings')
    maximum_amount = models.DecimalField(max_digits=14, decimal_places=2)
    requires_second_approval = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    class Meta:
        ordering = ['role', 'maximum_amount']
        constraints = [models.UniqueConstraint(fields=['role', 'designation', 'loan_product'], name='unique_approval_ceiling_scope')]
    def __str__(self): return f'{self.role} ceiling {self.maximum_amount}'


class ProductMapping(models.Model):
    loan_product = models.OneToOneField(LoanProduct, on_delete=models.PROTECT, related_name='setup_mapping')
    purpose = models.ForeignKey(LoanPurpose, on_delete=models.PROTECT, related_name='product_mappings')
    designation = models.ForeignKey(Designation, on_delete=models.PROTECT, null=True, blank=True, related_name='product_mappings')
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return f'{self.loan_product.code} -> {self.purpose.code}'


class AccountMapping(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=140)
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='account_mappings')
    savings_product = models.ForeignKey(SavingsProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='account_mappings')
    debit_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='setup_debit_mappings')
    credit_account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='setup_credit_mappings')
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.name


class ApplicationSetting(models.Model):
    key = models.SlugField(max_length=100, unique=True)
    value = models.JSONField(default=dict, blank=True)
    description = models.TextField(blank=True)
    is_public = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.key


class FamilyGraceRule(models.Model):
    name = models.CharField(max_length=140, unique=True)
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='family_grace_rules')
    grace_days = models.PositiveSmallIntegerField(default=0)
    eligibility_notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return f'{self.name} ({self.grace_days} days)'


class OpeningBalanceBatch(models.Model):
    """Maker-checker controlled general-ledger opening balance import."""
    STATUSES = [('draft', 'Draft'), ('submitted', 'Submitted'), ('posted', 'Posted')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='opening_balance_batches')
    as_of_date = models.DateField()
    reference = models.CharField(max_length=80)
    narration = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='draft')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='opening_balance_batches_created')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_batches_submitted')
    submitted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_batches_posted')
    posted_at = models.DateTimeField(null=True, blank=True)
    journal_entry = models.OneToOneField('JournalEntry', on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_batch')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-as_of_date', '-created_at']
        constraints = [models.UniqueConstraint(fields=['branch', 'as_of_date'], name='unique_branch_opening_balance_date')]
    def __str__(self): return f'{self.branch.code} opening balances {self.as_of_date}'
    @property
    def debit_total(self): return self.lines.aggregate(total=models.Sum('debit'))['total'] or 0
    @property
    def credit_total(self): return self.lines.aggregate(total=models.Sum('credit'))['total'] or 0


class OpeningBalanceLine(models.Model):
    batch = models.ForeignKey(OpeningBalanceBatch, on_delete=models.PROTECT, related_name='lines')
    account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name='opening_balance_lines')
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    description = models.CharField(max_length=255, blank=True)
    class Meta:
        constraints = [
            models.CheckConstraint(condition=(models.Q(debit__gte=0) & models.Q(credit__gte=0)), name='opening_balance_line_nonnegative'),
            models.UniqueConstraint(fields=['batch', 'account'], name='unique_opening_balance_account_per_batch'),
        ]
    def __str__(self): return f'{self.batch_id} - {self.account.code}'


class MemberOpeningBalanceBatch(models.Model):
    """Controlled import of member loan and savings subledger opening balances."""
    STATUSES = [('draft', 'Draft'), ('submitted', 'Submitted'), ('posted', 'Posted'), ('reconciled', 'Reconciled')]
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name='member_opening_balance_batches')
    as_of_date = models.DateField()
    reference = models.CharField(max_length=80)
    narration = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='draft')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='member_opening_batches_created')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='member_opening_batches_submitted')
    submitted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='member_opening_batches_posted')
    posted_at = models.DateTimeField(null=True, blank=True)
    reconciled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='member_opening_batches_reconciled')
    reconciled_at = models.DateTimeField(null=True, blank=True)
    reconciliation = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-as_of_date', '-created_at']
        constraints = [models.UniqueConstraint(fields=['branch', 'as_of_date'], name='unique_member_opening_branch_date')]
    def __str__(self): return f'{self.branch.code} member opening {self.as_of_date}'


class MemberOpeningBalanceLine(models.Model):
    TYPES = [('loan', 'Loan'), ('savings', 'Savings')]
    batch = models.ForeignKey(MemberOpeningBalanceBatch, on_delete=models.PROTECT, related_name='lines')
    account_type = models.CharField(max_length=10, choices=TYPES)
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='opening_balance_lines')
    account_no = models.CharField(max_length=50)
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_lines')
    savings_product = models.ForeignKey(SavingsProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_lines')
    disbursed_on = models.DateField(null=True, blank=True)
    opened_on = models.DateField(null=True, blank=True)
    principal_outstanding = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    interest_outstanding = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    savings_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    schedule = models.JSONField(default=list, blank=True)
    loan_account = models.OneToOneField(LoanAccount, on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_line')
    savings_account = models.OneToOneField(SavingsAccount, on_delete=models.PROTECT, null=True, blank=True, related_name='opening_balance_line')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['batch', 'account_no'], name='unique_member_opening_account_number')]
        ordering = ['account_type', 'account_no']
    def __str__(self): return f'{self.account_type} {self.account_no}'


class LoanProvisionPolicy(models.Model):
    """Approved, effective-dated SBPS provision rates; rates are policy inputs, not regulatory defaults."""
    STATUSES = [('draft','Draft'),('pending','Pending approval'),('approved','Approved'),('rejected','Rejected')]
    name = models.CharField(max_length=160)
    reference = models.CharField(max_length=60, unique=True)
    effective_from = models.DateField()
    rules = models.JSONField(help_text='Ordered DPD bands: [{min_dpd, max_dpd, rate_percent}]. Use null max_dpd for open-ended band.')
    basis = models.CharField(max_length=30, choices=[('principal_outstanding','Outstanding principal')], default='principal_outstanding')
    status = models.CharField(max_length=12, choices=STATUSES, default='draft')
    notes = models.TextField(blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='provision_policies_requested')
    requested_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='provision_policies_approved')
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='provision_policies_rejected')
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    class Meta:
        ordering = ['-effective_from','-id']
    def __str__(self): return f'{self.reference} - {self.name}'


class LoanProvisionRun(models.Model):
    STATUSES = [('finalized','Finalized')]
    policy = models.ForeignKey(LoanProvisionPolicy, on_delete=models.PROTECT, related_name='runs')
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True, blank=True, related_name='provision_runs')
    as_of = models.DateField()
    status = models.CharField(max_length=12, choices=STATUSES, default='finalized')
    loan_count = models.PositiveIntegerField(default=0)
    principal_outstanding = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    required_provision = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['policy','branch','as_of'], name='unique_provision_run_policy_branch_date')]
        ordering = ['-as_of','-id']
    def __str__(self): return f'{self.policy.reference} / {self.as_of}'


class LoanProvisionLine(models.Model):
    run = models.ForeignKey(LoanProvisionRun, on_delete=models.PROTECT, related_name='lines')
    loan = models.ForeignKey(LoanAccount, on_delete=models.PROTECT, related_name='provision_lines')
    member_no = models.CharField(max_length=50)
    member_name = models.CharField(max_length=180)
    account_no = models.CharField(max_length=50)
    days_past_due = models.PositiveIntegerField(default=0)
    risk_band = models.CharField(max_length=40)
    rate_percent = models.DecimalField(max_digits=7, decimal_places=4)
    principal_outstanding = models.DecimalField(max_digits=16, decimal_places=2)
    interest_outstanding = models.DecimalField(max_digits=16, decimal_places=2)
    provision_amount = models.DecimalField(max_digits=16, decimal_places=2)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['run','loan'], name='unique_provision_run_loan')]
        ordering = ['-days_past_due','account_no']
    def __str__(self): return f'{self.account_no} - {self.provision_amount}'


class LoanInsuranceProduct(models.Model):
    """Configurable cover offered to borrowers; no insurer integration or automatic premium posting."""
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=160)
    provider_name = models.CharField(max_length=160)
    coverage_amount = models.DecimalField(max_digits=14, decimal_places=2)
    premium_amount = models.DecimalField(max_digits=14, decimal_places=2)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['name']
        constraints = [
            models.CheckConstraint(condition=models.Q(coverage_amount__gt=0), name='insurance_coverage_positive'),
            models.CheckConstraint(condition=models.Q(premium_amount__gte=0), name='insurance_premium_nonnegative'),
        ]
    def __str__(self): return f'{self.code} - {self.name}'


class LoanInsuranceEnrollment(models.Model):
    STATUSES = [('active','Active'),('cancelled','Cancelled'),('expired','Expired')]
    loan = models.OneToOneField(LoanAccount, on_delete=models.PROTECT, related_name='insurance_enrollment')
    product = models.ForeignKey(LoanInsuranceProduct, on_delete=models.PROTECT, related_name='enrollments')
    policy_number = models.CharField(max_length=80, unique=True)
    coverage_amount = models.DecimalField(max_digits=14, decimal_places=2)
    premium_amount = models.DecimalField(max_digits=14, decimal_places=2)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUSES, default='active')
    notes = models.TextField(blank=True)
    enrolled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-start_date','-id']
        constraints = [models.CheckConstraint(condition=models.Q(coverage_amount__gt=0), name='insurance_enrollment_coverage_positive')]
    def __str__(self): return self.policy_number


class LoanInsuranceClaim(models.Model):
    TYPES = [('death','Death'),('disability','Disability'),('medical','Medical'),('other','Other')]
    STATUSES = [('submitted','Submitted'),('approved','Approved'),('rejected','Rejected'),('paid','Paid')]
    enrollment = models.ForeignKey(LoanInsuranceEnrollment, on_delete=models.PROTECT, related_name='claims')
    reference = models.CharField(max_length=80, unique=True)
    claim_type = models.CharField(max_length=16, choices=TYPES)
    incident_date = models.DateField()
    claim_amount = models.DecimalField(max_digits=14, decimal_places=2)
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=STATUSES, default='submitted')
    description = models.TextField()
    evidence_reference = models.CharField(max_length=180, blank=True, help_text='Reference to securely stored evidence; do not place sensitive documents here.')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='insurance_claims_submitted')
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='insurance_claims_reviewed')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='insurance_claims_paid')
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_reference = models.CharField(max_length=100, blank=True)
    class Meta:
        ordering = ['-submitted_at']
        constraints = [
            models.CheckConstraint(condition=models.Q(claim_amount__gt=0), name='insurance_claim_amount_positive'),
            models.CheckConstraint(condition=models.Q(paid_amount__gte=0), name='insurance_claim_paid_nonnegative'),
        ]
    def __str__(self): return self.reference
