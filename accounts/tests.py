"""Phase 1 unit tests for authentication, password change, and role-based access."""
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountsAuthTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="admin_u",
            email="admin@example.com",
            password="StrongPassword!1",
        )
        self.college = User.objects.create_user(
            username="college_u",
            email="college@example.com",
            password="StrongPassword!2",
            role=User.Role.COLLEGE,
        )
        self.staff = User.objects.create_user(
            username="staff_u",
            email="staff@example.com",
            password="StrongPassword!3",
            role=User.Role.STAFF,
        )
        self.student = User.objects.create_user(
            username="student_u",
            email="student@example.com",
            password="StrongPassword!4",
            role=User.Role.STUDENT,
        )

    def test_superuser_defaults_to_admin_role(self):
        self.assertEqual(self.admin.role, User.Role.ADMIN)

    def test_home_redirects_guest_to_login(self):
        response = self.client.get(reverse("accounts:home"))
        self.assertRedirects(response, reverse("accounts:login"))

    def test_login_redirects_each_role_to_own_dashboard(self):
        cases = [
            ("admin_u", "StrongPassword!1", "accounts:admin_dashboard"),
            ("college_u", "StrongPassword!2", "accounts:college_dashboard"),
            ("staff_u", "StrongPassword!3", "accounts:staff_dashboard"),
            ("student_u", "StrongPassword!4", "accounts:student_dashboard"),
        ]
        for username, password, expected_url_name in cases:
            self.client.logout()
            response = self.client.post(
                reverse("accounts:login"),
                {"username": username, "password": password},
            )
            self.assertRedirects(response, reverse(expected_url_name))

    def test_invalid_login_shows_error(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student_u", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct username and password")

    def test_login_blocks_external_next_redirect(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "student_u",
                "password": "StrongPassword!4",
                "next": "https://evil.example.com/phish",
            },
        )
        self.assertRedirects(response, reverse("accounts:student_dashboard"))

    def test_role_required_blocks_other_roles_with_403(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("accounts:admin_dashboard"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Access Restricted", status_code=403)

    def test_anonymous_dashboard_redirects_to_login(self):
        response = self.client.get(reverse("accounts:admin_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_change_password_updates_hash_and_keeps_session(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("accounts:change_password"),
            {
                "old_password": "StrongPassword!3",
                "new_password1": "NewStaffPass!99",
                "new_password2": "NewStaffPass!99",
            },
        )
        self.assertRedirects(response, reverse("accounts:staff_dashboard"))
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("NewStaffPass!99"))
        # User should still be authenticated after password change
        dash = self.client.get(reverse("accounts:staff_dashboard"))
        self.assertEqual(dash.status_code, 200)

    def test_logout_requires_post(self):
        self.client.force_login(self.student)
        get_response = self.client.get(reverse("accounts:logout"))
        self.assertEqual(get_response.status_code, 405)

        post_response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(post_response, reverse("accounts:login"))
        dash = self.client.get(reverse("accounts:student_dashboard"))
        self.assertEqual(dash.status_code, 302)
