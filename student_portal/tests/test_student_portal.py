from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import PrincipalProfile, School, StudentProfile
from accounts.roles import assign_role
from dashboard import mock_data

User = get_user_model()
PASSWORD = "Kelia#School2026"


def make_student(email, school, class_name="8A", full_name="Grace Mensah"):
    user = User.objects.create_user(email, email, PASSWORD)
    StudentProfile.objects.create(user=user, full_name=full_name, school=school, class_name=class_name)
    assign_role(user, "student")
    return user


class StudentPortalTests(TestCase):
    def setUp(self):
        self.school = School.objects.create(name="Green Hills Academy")
        self.other_school = School.objects.create(name="Riverside School")
        self.student = make_student("grace@s.test", self.school)
        self.client.force_login(self.student)

    def test_requires_login(self):
        self.client.logout()
        url = reverse("student:index")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_dashboard_shows_own_details(self):
        response = self.client.get(reverse("student:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome back, Grace")
        self.assertContains(response, "Green Hills Academy")
        self.assertContains(response, self.student.student.student_id)
        self.assertContains(response, "grace@s.test")
        self.assertNotContains(response, "Riverside School")

    def test_dashboard_has_student_nav_not_admin_nav(self):
        response = self.client.get(reverse("student:index"))
        self.assertContains(response, reverse("student:my_class"))
        self.assertNotContains(response, reverse("dashboard:students"))
        self.assertNotContains(response, reverse("dashboard:settings"))

    def test_classmates_are_same_school_and_class_only(self):
        same = make_student("a@s.test", self.school, "8A", "Amani Classmate")
        other_class = make_student("b@s.test", self.school, "9B", "Bea Otherclass")
        other_school = make_student("c@s.test", self.other_school, "8A", "Cy Otherschool")

        response = self.client.get(reverse("student:my_class"))
        names = [s.full_name for s in response.context["classmates"]]
        self.assertIn("Amani Classmate", names)
        self.assertNotIn("Bea Otherclass", names)
        self.assertNotIn("Cy Otherschool", names)
        self.assertNotIn("Grace Mensah", names)  # not listed as own classmate
        expected = [
            s for s in mock_data.get_school_dataset(self.school).students
            if s.class_name == "8A" and s.student_id != self.student.student.student_id
        ]
        self.assertEqual(len(names), len(expected))

    def test_administration_role_redirected_away(self):
        admin = User.objects.create_user("p@s.test", "p@s.test", PASSWORD)
        PrincipalProfile.objects.create(user=admin, full_name="Amina", school=self.other_school)
        assign_role(admin, "administration")
        self.client.force_login(admin)
        for name in ("index", "my_class"):
            with self.subTest(page=name):
                self.assertRedirects(
                    self.client.get(reverse(f"student:{name}")), reverse("dashboard:index")
                )

    def test_no_role_gets_403(self):
        self.client.force_login(User.objects.create_user("n@s.test", "n@s.test", PASSWORD))
        self.assertEqual(self.client.get(reverse("student:index")).status_code, 403)


class RoleRoutingTests(TestCase):
    def setUp(self):
        self.school = School.objects.create(name="Green Hills Academy")
        make_student("grace@s.test", self.school)
        admin = User.objects.create_user("amina@s.test", "amina@s.test", PASSWORD)
        PrincipalProfile.objects.create(
            user=admin, full_name="Amina", school=School.objects.create(name="Other")
        )
        assign_role(admin, "administration")

    def login(self, email):
        return self.client.post(reverse("accounts:login"), {"username": email, "password": PASSWORD})

    def test_student_login_lands_on_student_dashboard(self):
        self.assertRedirects(self.login("grace@s.test"), reverse("student:index"))

    def test_admin_login_lands_on_admin_dashboard(self):
        self.assertRedirects(self.login("amina@s.test"), reverse("dashboard:index"))

    def test_root_url_routes_by_role(self):
        self.login("grace@s.test")
        self.assertRedirects(self.client.get("/"), reverse("student:index"))

    def test_root_url_anonymous_goes_to_login(self):
        response = self.client.get("/")
        self.assertRedirects(response, f"{reverse('accounts:login')}?next=/")
