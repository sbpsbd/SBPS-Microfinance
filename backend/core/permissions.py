from rest_framework.permissions import BasePermission, SAFE_METHODS

ROLE_ACTIONS = {
    'admin': {'*'},
    'manager': {'*'},
    'accountant': {'read', 'create', 'update', 'journal_post', 'report', 'loan_disburse'},
    'field_officer': {'read', 'create', 'update', 'loan_create', 'loan_collect', 'savings_transact'},
    'cashier': {'read', 'create', 'loan_collect', 'savings_transact'},
    'auditor': {'read', 'report', 'audit_read'},
}

class SBPSPermission(BasePermission):
    """Require an active SBPS staff profile and enforce role/action permissions."""
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        profile = getattr(user, 'staffprofile', None)
        if not profile or not profile.is_active:
            return False
        role = profile.role
        action = getattr(view, 'action', None)
        if request.method in SAFE_METHODS:
            required = 'read'
        elif action in ('approve', 'reject', 'post'):
            required = 'journal_post' if action == 'post' else 'loan_approve'
        elif action == 'disburse':
            required = 'loan_disburse'
        elif action == 'collect':
            required = 'loan_collect'
        elif action == 'transact':
            required = 'savings_transact'
        elif action in ('list', 'retrieve'):
            required = 'read'
        elif action == 'create':
            required = 'create'
        elif action in ('update', 'partial_update'):
            required = 'update'
        elif action == 'destroy':
            required = 'delete'
        else:
            required = 'read'
        allowed = ROLE_ACTIONS.get(role, set())
        if '*' in allowed or required in allowed:
            return True
        # Managers and administrators may approve loans; field staff may submit them.
        if required == 'loan_approve' and role in ('admin', 'manager'):
            return True
        if required == 'loan_create' and role in ('field_officer', 'manager', 'admin'):
            return True
        return False


def staff_branch(user):
    if user.is_superuser:
        return None
    profile = getattr(user, 'staffprofile', None)
    if not profile or not profile.is_active:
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
    return queryset.filter(**{relation: branch_id})
