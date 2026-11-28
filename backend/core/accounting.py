from decimal import Decimal

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import AccountingSettings, JournalEntry, JournalLine


EXPECTED_TYPES = {
    'cash_account': 'asset',
    'bank_account': 'asset',
    'mobile_money_account': 'asset',
    'other_receipts_account': 'asset',
    'loan_receivable_account': 'asset',
    'loan_interest_income_account': 'income',
    'member_savings_liability_account': 'liability',
    'loan_advance_liability_account': 'liability',
    'loan_writeoff_expense_account': 'expense',
    'savings_interest_expense_account': 'expense',
}


def post_operational_journal(*, source_reference, voucher_no, entry_date, narration,
                             branch, actor, debit_items, credit_items):
    """
    Create and post a balanced journal in the caller's database transaction.
    Each item is (AccountingSettings field name, Decimal amount).
    """
    existing = JournalEntry.objects.filter(source_reference=source_reference).first()
    if existing:
        return existing

    settings = AccountingSettings.objects.filter(pk=1).first()
    if not settings:
        raise ValidationError({
            'accounting': 'Accounting mappings are not configured. Ask an administrator to configure Accounting Settings before processing transactions.'
        })

    lines = []
    debit_total = Decimal('0.00')
    credit_total = Decimal('0.00')
    for side, items in (('debit', debit_items), ('credit', credit_items)):
        for field_name, raw_amount in items:
            amount = Decimal(raw_amount).quantize(Decimal('0.01'))
            if amount <= 0:
                raise ValidationError({'accounting': 'Generated journal amounts must be greater than zero.'})
            account = getattr(settings, field_name, None)
            if not account or not account.is_active:
                raise ValidationError({'accounting': f'The configured {field_name} must reference an active chart-of-account.'})
            expected = EXPECTED_TYPES[field_name]
            if account.account_type != expected:
                raise ValidationError({'accounting': f'{field_name} must use an account classified as {expected}.'})
            lines.append((account, side, amount))
            if side == 'debit':
                debit_total += amount
            else:
                credit_total += amount

    if len(lines) < 2 or debit_total <= 0 or debit_total != credit_total:
        raise ValidationError({
            'accounting': f'Generated journal is not balanced (debit {debit_total}, credit {credit_total}).'
        })

    entry = JournalEntry.objects.create(
        branch=branch,
        voucher_no=voucher_no,
        source_reference=source_reference,
        entry_date=entry_date,
        narration=narration,
        status='posted',
        created_by=actor,
        posted_by=actor,
        posted_at=timezone.now(),
    )
    JournalLine.objects.bulk_create([
        JournalLine(entry=entry, account=account,
                    debit=amount if side == 'debit' else Decimal('0.00'),
                    credit=amount if side == 'credit' else Decimal('0.00'),
                    description=narration[:255])
        for account, side, amount in lines
    ])
    return entry
