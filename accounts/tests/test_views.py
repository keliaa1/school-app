from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import PrincipalProfile, School, StudentProfile
from accounts.roles import ADMINISTRATION, STUDENT, get_role

User = get_user_model()

STRONG = "Kelia#School2026"  # real passwordkelia score: 5


def registration_data(**overrides):
    data = {
        "role": "administration",
        "full_name": "Amina Uwase",
        "school_name": "Green Hills Academy",
        "email": "amina@school.test",
        "password1": STRONG,
        "password2": STRONG,
    }
    data.update(overrides)
    return data


@override_settings(PASSWORDKELIA_MIN_SCORE=5)
class RegistrationTests(TestCase):
    url = reverse("accounts:register")

    def test_page_loads(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create your account")
        self.assertContains(response, 'value="student"')
        self.assertContains(response, "password-checker.js")

    def test_success_creates_hashed_non_staff_account_and_logs_in(self):
        response = self.client.post(self.url, registration_data())
        self.assertRedirects(response, reverse("dashboard:index"))

        user = User.objects.get(email="amina@school.test")
        self.assertNotEqual(user.password, STRONG)
        self.assertTrue(user.check_password(STRONG))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.principal.school.name, "Green Hills Academy")
        self.assertEqual(get_role(user), ADMINISTRATION)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_cannot_escalate_privileges_via_extra_fields(self):
        self.client.post(self.url, registration_data(is_staff="on", is_superuser="on"))
        user = User.objects.get(email="amina@school.test")
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_weak_password_rejected_by_passwordkelia_policy(self):
        # "Abcdefg1" really scores 4/5 ("Strong"), below the policy of 5.
        response = self.client.post(
            self.url, registration_data(password1="Abcdefg1", password2="Abcdefg1")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "It needs a score of at least 5/5")
        self.assertFalse(User.objects.exists())

    def test_short_password_scoring_four_rejected(self):
        response = self.client.post(self.url, registration_data(password1="Aa1!", password2="Aa1!"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_browser_supplied_strength_is_ignored(self):
        self.client.post(
            self.url,
            registration_data(password1="abc", password2="abc", score="5", acceptable="true"),
        )
        self.assertFalse(User.objects.exists())

    def test_mismatched_passwords_rejected(self):
        response = self.client.post(self.url, registration_data(password2=STRONG + "x"))
        self.assertContains(response, "Passwords do not match.")
        self.assertFalse(User.objects.exists())

    def test_duplicate_email_rejected_case_insensitively(self):
        self.client.post(self.url, registration_data())
        self.client.logout()
        response = self.client.post(
            self.url, registration_data(email="AMINA@School.test", school_name="Other School")
        )
        self.assertContains(response, "An account with this email already exists.")
        self.assertEqual(User.objects.count(), 1)

    def test_missing_fields_and_invalid_email(self):
        response = self.client.post(self.url, registration_data(full_name="", email="not-an-email"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.context["form"].errors), {"full_name", "email"}
        )
        self.assertFalse(User.objects.exists())

    def test_passwords_not_rendered_back_after_failed_submit(self):
        response = self.client.post(self.url, registration_data(password2="different"))
        self.assertNotContains(response, STRONG)

    def test_package_failure_shows_friendly_error(self):
        with mock.patch(
            "accounts.services.evaluate_password", side_effect=RuntimeError("boom")
        ):
            response = self.client.post(self.url, registration_data())
        self.assertContains(response, "couldn")
        self.assertFalse(User.objects.exists())


@override_settings(PASSWORDKELIA_MIN_SCORE=5)
class RoleRegistrationTests(TestCase):
    url = reverse("accounts:register")

    def setUp(self):
        self.school = School.objects.create(name="Green Hills Academy")

    def student_data(self, **overrides):
        data = registration_data(
            role="student", full_name="Grace Mensah", email="grace@student.test",
            school_name="", school=str(self.school.pk), class_name="8A",
        )
        data.update(overrides)
        return data

    def test_role_groups_created_by_migration(self):
        self.assertTrue(Group.objects.filter(name=ADMINISTRATION).exists())
        self.assertTrue(Group.objects.filter(name=STUDENT).exists())

    def test_student_signup_joins_school_and_goes_to_student_dashboard(self):
        response = self.client.post(self.url, self.student_data())
        self.assertRedirects(response, reverse("student:index"))
        user = User.objects.get(email="grace@student.test")
        self.assertEqual(get_role(user), STUDENT)
        self.assertEqual(user.student.school, self.school)
        self.assertEqual(user.student.class_name, "8A")
        self.assertFalse(PrincipalProfile.objects.filter(user=user).exists())
        self.assertFalse(user.is_staff)

    def test_student_needs_school_and_class(self):
        response = self.client.post(self.url, self.student_data(school="", class_name=""))
        self.assertEqual(set(response.context["form"].errors), {"school", "class_name"})
        self.assertFalse(User.objects.exists())

    def test_student_unknown_school_or_class_rejected(self):
        response = self.client.post(self.url, self.student_data(school="99999", class_name="12Z"))
        self.assertEqual(set(response.context["form"].errors), {"school", "class_name"})
        self.assertFalse(StudentProfile.objects.exists())

    def test_administration_needs_school_name(self):
        response = self.client.post(self.url, registration_data(school_name=""))
        self.assertEqual(set(response.context["form"].errors), {"school_name"})

    def test_invalid_role_rejected(self):
        response = self.client.post(self.url, registration_data(role="superuser"))
        self.assertIn("role", response.context["form"].errors)
        self.assertFalse(User.objects.exists())

    def test_student_signup_does_not_create_a_school(self):
        self.client.post(self.url, self.student_data(school_name="Sneaky School"))
        self.assertEqual(School.objects.count(), 1)

    def test_page_explains_when_no_schools_exist(self):
        self.school.delete()
        response = self.client.get(self.url)
        self.assertContains(response, "No schools have signed up yet")


class PasswordStrengthEndpointTests(TestCase):
    url = reverse("accounts:password_strength")

    def setUp(self):
        cache.clear()

    def test_returns_package_result_without_the_password(self):
        response = self.client.post(self.url, {"password": STRONG})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["score"], 5)
        self.assertEqual(data["rating"], "Very Strong")
        self.assertTrue(data["acceptable"])
        self.assertNotIn(STRONG, response.content.decode())
        self.assertEqual(
            set(data), {"score", "max_score", "rating", "level", "acceptable", "min_score"}
        )
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_weak_result(self):
        data = self.client.post(self.url, {"password": "abc"}).json()
        self.assertEqual((data["score"], data["rating"], data["level"]), (1, "Weak", "weak"))
        self.assertFalse(data["acceptable"])

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(self.url, {"password": "x"}).status_code, 405)

    def test_requires_csrf(self):
        client = self.client_class(enforce_csrf_checks=True)
        self.assertEqual(client.post(self.url, {"password": "x"}).status_code, 403)

    def test_does_not_create_accounts(self):
        self.client.post(self.url, {"password": STRONG, "email": "x@y.test"})
        self.assertFalse(User.objects.exists())

    @override_settings(PASSWORD_CHECK_RATE_LIMIT=3)
    def test_rate_limited(self):
        codes = [self.client.post(self.url, {"password": "a"}).status_code for _ in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429])

    def test_overlong_password_rejected(self):
        response = self.client.post(self.url, {"password": "a" * 1000})
        self.assertEqual(response.status_code, 400)

    def test_package_failure_returns_503_without_password(self):
        with mock.patch("accounts.services.evaluate_password", side_effect=RuntimeError):
            response = self.client.post(self.url, {"password": STRONG})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(STRONG, response.content.decode())


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.client.post(reverse("accounts:register"), registration_data())
        self.client.logout()

    def test_login_success_redirects_to_dashboard(self):
        response = self.client.post(
            reverse("accounts:login"), {"username": "Amina@School.test", "password": STRONG}
        )
        self.assertRedirects(response, reverse("dashboard:index"))

    def test_invalid_credentials_show_error(self):
        response = self.client.post(
            reverse("accounts:login"), {"username": "amina@school.test", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "match an account")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_ends_session_and_redirects(self):
        self.client.login(username="amina@school.test", password=STRONG)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get(reverse("dashboard:index")).status_code, 302)

    def test_logout_requires_post(self):
        self.client.login(username="amina@school.test", password=STRONG)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)


class ProfileModelTests(TestCase):
    def test_first_name(self):
        user = User.objects.create_user("p@s.test", "p@s.test", STRONG)
        profile = PrincipalProfile.objects.create(
            user=user, full_name="Grace  Mensah", school=School.objects.create(name="S")
        )
        self.assertEqual(profile.first_name, "Grace")
