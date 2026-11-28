import json
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from .models import Branch, Organization, StaffProfile

class WebSessionAuthenticationTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        org = Organization.objects.create(name="Auth Test", short_name="AUTH")
        self.branch = Branch.objects.create(organization=org, name="Auth Branch", code="AUTH-01")
        self.user = get_user_model().objects.create_user(username="web-staff", password="Strong-test-password-123")
        StaffProfile.objects.create(user=self.user, branch=self.branch, role="accountant", employment_status="active", is_active=True)

    def _csrf(self):
        response = self.client.get(reverse("auth-csrf"))
        self.assertEqual(response.status_code, 200)
        return response.json()["csrfToken"]

    def test_login_me_logout_session_and_csrf(self):
        response = self.client.post(reverse("auth-login"), data=json.dumps({"username":"web-staff","password":"Strong-test-password-123"}), content_type="application/json", HTTP_X_CSRFTOKEN=self._csrf())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["branch_id"], self.branch.pk)
        self.assertIn("sessionid", self.client.cookies)
        me = self.client.get(reverse("auth-me"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "accountant")
        signed_out = self.client.post(reverse("auth-logout"), data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=response.json()["csrfToken"])
        self.assertEqual(signed_out.status_code, 200)
        self.assertEqual(self.client.get(reverse("auth-me")).status_code, 401)

    def test_resigned_staff_cannot_login_even_if_profile_flag_is_active(self):
        self.user.staffprofile.employment_status = "resigned"
        self.user.staffprofile.save(update_fields=["employment_status"])
        response = self.client.post(reverse("auth-login"), data=json.dumps({"username":"web-staff","password":"Strong-test-password-123"}), content_type="application/json", HTTP_X_CSRFTOKEN=self._csrf())
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("sessionid", self.client.cookies)

    def test_login_requires_csrf_token(self):
        response = self.client.post(reverse("auth-login"), data=json.dumps({"username":"web-staff","password":"Strong-test-password-123"}), content_type="application/json")
        self.assertEqual(response.status_code, 403)
