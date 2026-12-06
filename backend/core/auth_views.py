import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST


def _user_payload(user):
    if user.is_superuser:
        return {
            "id": user.pk,
            "username": user.get_username(),
            "display_name": user.get_full_name() or user.get_username(),
            "role": "admin",
            "branch_id": None,
        }
    profile = getattr(user, "staffprofile", None)
    return {
        "id": user.pk,
        "username": user.get_username(),
        "display_name": user.get_full_name() or user.get_username(),
        "role": profile.role,
        "branch_id": profile.branch_id,
    }


@require_GET
@ensure_csrf_cookie
def csrf_cookie(request):
    """Issue a CSRF cookie and return its masked token for same-origin requests."""
    return JsonResponse({"csrfToken": get_token(request)})


@require_POST
@csrf_protect
def session_login(request):
    """Authenticate a staff user and establish a Django session."""
    try:
        payload = json.loads(request.body or b"{}")
    except (TypeError, ValueError, UnicodeDecodeError):
        return JsonResponse({"detail": "Invalid JSON request."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"detail": "Invalid JSON request."}, status=400)

    username = str(payload.get("username", "")).strip()
    password = payload.get("password", "")
    if not username or not isinstance(password, str) or not password:
        return JsonResponse({"detail": "Username and password are required."}, status=400)

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse({"detail": "Invalid username or password."}, status=401)

    if not user.is_superuser:
        profile = getattr(user, "staffprofile", None)
        if not profile or not profile.is_active or profile.employment_status != "active":
            return JsonResponse({"detail": "This staff account is inactive or not configured."}, status=403)

    login(request, user)
    return JsonResponse({"user": _user_payload(user)})


@require_GET
def session_me(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)
    if not request.user.is_superuser:
        profile = getattr(request.user, "staffprofile", None)
        if not profile or not profile.is_active or profile.employment_status != "active":
            logout(request)
            return JsonResponse({"detail": "Staff account is inactive."}, status=403)
    return JsonResponse({"user": _user_payload(request.user)})


@require_POST
@csrf_protect
def session_logout(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)
    logout(request)
    return JsonResponse({"detail": "Signed out."})
