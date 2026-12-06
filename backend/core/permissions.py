from rest_framework.permissions import BasePermission, SAFE_METHODS

# Explicit resource/action policy. Keep sensitive configuration and ledger writes
# out of field and cashier roles even when they have general create permissions.
RESOURCE_ROLES = {
    'Branch': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'}, 'create': {'admin'}, 'update': {'admin'}},
    'StaffProfile': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'manager'}, 'update': {'admin', 'manager'}},
    'WorkingAreaLog': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'manager', 'field_officer'}, 'update': {'admin', 'manager', 'field_officer'}, 'submit': {'field_officer'}, 'approve': {'admin', 'manager'}},
    'Samity': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'},
               'create': {'admin', 'manager', 'field_officer'}, 'update': {'admin', 'manager', 'field_officer'}},
    'Member': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'},
               'create': {'admin', 'manager', 'field_officer'}, 'update': {'admin', 'manager', 'field_officer'}, 'approve': {'admin', 'manager'}},
    'MemberGroup': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'manager'}, 'update': {'admin', 'manager'}},
    'MemberCategory': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'MemberDetail': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'manager', 'field_officer'}, 'update': {'admin', 'manager', 'field_officer'}, 'verify': {'admin', 'manager'}},
    'MemberPassbookStock': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}},
    'MemberPassbook': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'}, 'create': {'admin', 'manager', 'cashier'}},
    'LoanProduct': {'read': {'admin', 'manager', 'accountant', 'auditor'},
                    'create': {'admin', 'manager', 'accountant'}, 'update': {'admin', 'manager', 'accountant'}},
    'LoanApplication': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'},
                        'create': {'admin', 'manager', 'field_officer'}, 'update': {'admin', 'manager'},
                        'approve': {'admin', 'manager'}, 'disburse': {'admin', 'manager', 'accountant'}},
    'LoanAccount': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'},
                    'collect': {'admin', 'manager', 'field_officer', 'cashier'}, 'reverse_repayment': {'admin', 'accountant'}},
    'LoanAdvanceReceipt': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'},
                           'create': {'admin', 'manager', 'accountant', 'field_officer', 'cashier'}, 'apply': {'admin', 'manager', 'accountant', 'cashier'}},
    'LoanRebate': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'manager', 'accountant'}, 'approve': {'admin', 'accountant'}},
    'LoanWriteOff': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'manager', 'accountant'}, 'approve': {'admin', 'accountant'}},
    'RecoveryFollowUp': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'manager', 'field_officer'}, 'update': {'admin', 'manager', 'field_officer'}},
    'CollectionTarget': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'manager'}, 'update': {'admin', 'manager'}},
    'LoanRescheduleRequest': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'manager', 'accountant'}, 'approve': {'admin', 'accountant'}},
    'SavingsProduct': {'read': {'admin', 'manager', 'accountant', 'auditor'},
                       'create': {'admin', 'manager', 'accountant'}, 'update': {'admin', 'manager', 'accountant'}},
    'SavingsScheme': {'read': {'admin','manager','accountant','field_officer','auditor'}, 'create': {'admin','manager','accountant'}, 'quote': {'admin','manager','accountant'}},
    'SavingsMaturityQuote': {'read': {'admin','manager','accountant','auditor'}, 'approve': {'admin','accountant'}, 'pay': {'admin','accountant'}},
    'SavingsAccount': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'},
                       'create': {'admin', 'manager', 'accountant'}, 'update': {'admin', 'manager'},
                       'transact': {'admin', 'manager', 'field_officer', 'cashier'}, 'reverse_transaction': {'admin', 'accountant'}},
    'AccountingSettings': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'ChartOfAccount': {'read': {'admin', 'manager', 'accountant', 'auditor'},
                       'create': {'admin', 'manager', 'accountant'}, 'update': {'admin', 'manager', 'accountant'}},
    'JournalEntry': {'read': {'admin', 'manager', 'accountant', 'auditor'},
                     'create': {'admin', 'manager', 'accountant'}, 'update': {'admin', 'manager', 'accountant'},
                     'post': {'admin', 'manager', 'accountant'}, 'reverse': {'admin', 'accountant'}},
    'TellerClose': {'read': {'admin', 'manager', 'accountant', 'cashier', 'auditor'}, 'create': {'admin', 'manager', 'accountant', 'cashier'}},
    'BankStatementLine': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'match': {'admin', 'accountant'}},
    'OpeningBalanceBatch': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}, 'submit': {'admin', 'accountant'}, 'post': {'admin', 'accountant'}},
    'MemberOpeningBalanceBatch': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}, 'submit': {'admin', 'accountant'}, 'post': {'admin', 'accountant'}, 'reconcile': {'admin', 'accountant'}},
    'Designation': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'Investor': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'LoanPurpose': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'Holiday': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'ProcessConfig': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin'}, 'update': {'admin'}},
    'ApprovalCeiling': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin'}, 'update': {'admin'}},
    'ProductMapping': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'AccountMapping': {'read': {'admin', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'ApplicationSetting': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin'}, 'update': {'admin'}},
    'FamilyGraceRule': {'read': {'admin', 'manager', 'accountant', 'auditor'}, 'create': {'admin', 'accountant'}, 'update': {'admin', 'accountant'}},
    'FieldCollectionSheet': {'read': {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'}, 'create': {'field_officer'}, 'update': {'field_officer'}, 'submit': {'field_officer'}, 'verify': {'admin', 'manager', 'accountant', 'cashier'}},
}

class SBPSPermission(BasePermission):
    """Require an active SBPS staff profile and apply resource-specific role rules."""
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        profile = getattr(user, 'staffprofile', None)
        if not profile or not profile.is_active or profile.employment_status != 'active':
            return False
        role = profile.role
        action = getattr(view, 'action', None)
        model = getattr(getattr(view, 'queryset', None), 'model', None)
        resource = model.__name__ if model else None

        if request.method in SAFE_METHODS:
            required = 'read'
        elif action in ('approve', 'reject', 'pay'):
            required = 'approve'
        elif action in ('disburse', 'collect', 'transact', 'post', 'reverse', 'reverse_repayment', 'reverse_transaction', 'quote', 'submit', 'verify', 'verify_kyc', 'match', 'reconcile', 'apply'):
            required = 'verify' if action == 'verify_kyc' else action
        elif action in ('create', 'update', 'partial_update', 'destroy'):
            required = 'update' if action in ('update', 'partial_update') else action
        else:
            required = 'read'

        if resource == 'ChartOfAccount' and profile.branch_id is not None:
            return False  # The chart of accounts is shared; branch staff do not administer it.
        if resource:
            allowed = RESOURCE_ROLES.get(resource, {})
            return role in allowed.get(required, set())

        # Financial report APIViews have no model queryset.
        if view.__class__.__name__ in ('ApprovalQueueView',):
            return request.method in SAFE_METHODS and role in {'admin', 'manager', 'accountant'}
        if view.__class__.__name__.endswith('ReportView'):
            return role in {'admin', 'manager', 'accountant', 'auditor'} if required == 'read' else False
        return required == 'read' and role in {'admin', 'manager', 'accountant', 'field_officer', 'cashier', 'auditor'}


def staff_branch(user):
    if user.is_superuser:
        return None
    profile = getattr(user, 'staffprofile', None)
    if not profile or not profile.is_active or profile.employment_status != 'active':
        return False
    # Only trusted administrators/managers may operate organization-wide.
    if profile.branch_id is None and profile.role not in ('admin', 'manager'):
        return False
    return profile.branch_id


def scope_queryset(queryset, user, relation='branch'):
    branch_id = staff_branch(user)
    if branch_id is None:
        return queryset
    if branch_id is False:
        return queryset.none()

    # Branch records are the scope boundary themselves; they do not have
    # a foreign-key field named "branch". Return only the staff member's
    # assigned branch rather than applying the related-model filter below.
    if queryset.model.__name__ == 'Branch' and relation == 'branch':
        return queryset.filter(pk=branch_id)

    return queryset.filter(**{relation: branch_id})
