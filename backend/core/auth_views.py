import json
from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from .models import StaffProfile

def _staff_payload(user):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return {"id": user.pk, "username": user.get_username(), "role": "admin", "branch_id": None, "branch_name": None}
    try:
        profile = user.staffprofile
    except StaffProfile.DoesNotExist:
        return None
    if not profile.is_active or profile.employment_status != "active":
        return None
    return {"id": user.pk, "username": user.get_username(), "role": profile.role, "branch_id": profile.branch_id, "branch_name": profile.branch.name if profile.branch_id else None}

@require_GET
@ensure_csrf_cookie
def csrf_cookie(request):
    return JsonResponse({"csrfToken": get_token(request)})

@require_POST
def session_login(request):
    try:
        data = json.loads(request.body or b"{}")
    except (TypeError, ValueError, UnicodeDecodeError):
        return JsonResponse({"detail": "Invalid JSON request."}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"detail": "Invalid JSON request."}, status=400)
    username, password = str(data.get("username", "")).strip(), data.get("password", "")
    if not username or not isinstance(password, str) or not password:
        return JsonResponse({"detail": "Username and password are required."}, status=400)
    user = authenticate(request, username=username, password=password)
    payload = _staff_payload(user)
    if payload is None:
        return JsonResponse({"detail": "Invalid credentials or inactive staff account."}, status=401)
    login(request, user)
    payload["csrfToken"] = get_token(request)
    return JsonResponse(payload)

@require_GET
def session_me(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)
    payload = _staff_payload(request.user)
    if payload is None:
        logout(request)
        return JsonResponse({"detail": "Staff account is inactive or not authorized."}, status=403)
    return JsonResponse(payload)

@require_POST
def session_logout(request):
    logout(request)
    return JsonResponse({"detail": "Signed out."})
