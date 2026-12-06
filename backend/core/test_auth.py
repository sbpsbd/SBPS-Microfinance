from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .models import Branch, Organization, StaffProfile


class StaffSessionAuthenticationTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.password = "A-strong-test-password-938!"
        self.user = get_user_model().objects.create_user(
            username="session-staff",
            password=self.password,
        )
        organization = Organization.objects.create(name="Auth Test", short_name="AUTH")
        self.branch = Branch.objects.create(
            organization=organization,
            name="Auth Test Branch",
            code="AUTH-01",
        )
        StaffProfile.objects.create(
            user=self.user,
            role="accountant",
            branch=self.branch,
            is_active=True,
            employment_status="active",
        )

    def _csrf_token(self):
        response = self.client.get("/api/auth/csrf/")
        self.assertEqual(response.status_code, 200)
        return response.json()["csrfToken"]

    def _login(self):
        token = self._csrf_token()
        return self.client.post(
            "/api/auth/login/",
            data={"username": self.user.username, "password": self.password},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

    def test_login_requires_csrf_token(self):
        response = self.client.post(
            "/api/auth/login/",
            data={"username": self.user.username, "password": self.password},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_active_staff_can_login_and_access_authenticated_api(self):
        response = self._login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "accountant")
        self.assertEqual(response.json()["user"]["branch_id"], self.branch.pk)

        branches = self.client.get("/api/branches/")
        self.assertEqual(branches.status_code, 200)

    def test_anonymous_user_cannot_access_operational_api(self):
        response = self.client.get("/api/branches/")
        self.assertIn(response.status_code, (401, 403))

    def test_inactive_staff_cannot_login(self):
        profile = self.user.staffprofile
        profile.is_active = False
        profile.save(update_fields=["is_active"])

        response = self._login()
        self.assertEqual(response.status_code, 403)

    def test_employment_status_change_revokes_existing_api_access(self):
        response = self._login()
        self.assertEqual(response.status_code, 200)

        profile = self.user.staffprofile
        profile.employment_status = "inactive"
        profile.save(update_fields=["employment_status"])

        branches = self.client.get("/api/branches/")
        self.assertEqual(branches.status_code, 403)

    def test_logout_ends_session(self):
        response = self._login()
        self.assertEqual(response.status_code, 200)

        token = self._csrf_token()
        logout_response = self.client.post(
            "/api/auth/logout/",
            data="{}",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(logout_response.status_code, 200)

        me_response = self.client.get("/api/auth/me/")
        self.assertEqual(me_response.status_code, 401)
