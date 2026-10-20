from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from accounts.models import PrincipalProfile, School, StudentProfile
from accounts.roles import assign_role
from dashboard import mock_data

User = get_user_model()
PASSWORD = "Kelia#School2026"


def make_principal(email, school_name, full_name="Amina Uwase"):
    user = User.objects.create_user(email, email, PASSWORD)
    school = School.objects.create(name=school_name)
    PrincipalProfile.objects.create(user=user, full_name=full_name, school=school)
    assign_role(user, "administration")
    return user


class MockDataTests(SimpleTestCase):
    def setUp(self):
        self.ds = mock_data.get_dataset(1)

    def test_deterministic_per_school_and_different_between_schools(self):
        self.assertEqual(self.ds, mock_data.get_dataset(1))
        other = mock_data.get_dataset(2)
        self.assertNotEqual(
            [s.full_name for s in self.ds.students], [s.full_name for s in other.students]
        )

    def test_unique_ids(self):
        ids = [s.student_id for s in self.ds.students]
        self.assertEqual(len(ids), len(set(ids)))

    def test_class_filter(self):
        result = mock_data.filter_students(self.ds.students, class_name="7A")
        self.assertTrue(result)
        self.assertTrue(all(s.class_name == "7A" for s in result))
        self.assertEqual(
            len(result), sum(s.class_name == "7A" for s in self.ds.students)
        )

    def test_search_by_name_and_id_case_insensitive(self):
        target = self.ds.students[5]
        by_name = mock_data.filter_students(self.ds.students, target.full_name.upper())
        self.assertIn(target, by_name)
        by_id = mock_data.filter_students(self.ds.students, target.student_id.lower())
        self.assertEqual(by_id, [target])

    def test_search_and_class_combined(self):
        target = self.ds.students[0]
        result = mock_data.filter_students(
            self.ds.students, target.full_name, target.class_name
        )
        self.assertIn(target, result)
        self.assertTrue(all(s.class_name == target.class_name for s in result))

    def test_no_match(self):
        self.assertEqual(mock_data.filter_students(self.ds.students, "zzzz-nobody"), [])

    def test_summary_is_derived_from_data(self):
        stats = mock_data.summary(self.ds)
        self.assertEqual(stats["total_students"], len(self.ds.students))
        self.assertEqual(stats["total_classes"], len(set(s.class_name for s in self.ds.students)))
        self.assertEqual(stats["total_teachers"], len(self.ds.teachers))
        active = [s.attendance_rate for s in self.ds.students if s.status == "Active"]
        self.assertAlmostEqual(stats["attendance_rate"], round(sum(active) / len(active), 1))


class AccessControlTests(TestCase):
    def test_unauthenticated_redirected_to_login(self):
        for name in ("index", "students", "classes", "teachers", "attendance", "settings"):
            with self.subTest(page=name):
                url = reverse(f"dashboard:{name}")
                response = self.client.get(url)
                self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_user_without_role_forbidden(self):
        User.objects.create_superuser("admin@s.test", "admin@s.test", PASSWORD)
        self.client.login(username="admin@s.test", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("dashboard:index")).status_code, 403)


class DashboardTests(TestCase):
    def setUp(self):
        self.user = make_principal("amina@s.test", "Green Hills Academy")
        self.other = make_principal("ben@s.test", "Riverside School", "Ben Okafor")
        self.client.login(username="amina@s.test", password=PASSWORD)
        self.ds = mock_data.get_school_dataset(self.user.principal.school)

    def test_overview_shows_own_school_and_name(self):
        response = self.client.get(reverse("dashboard:index"))
        self.assertContains(response, "Welcome back, Amina")
        self.assertContains(response, "Green Hills Academy")
        self.assertNotContains(response, "Riverside School")
        stats = response.context["stats"]
        self.assertEqual(stats["total_students"], len(self.ds.students))

    def test_all_pages_render(self):
        for name in ("index", "students", "classes", "teachers", "attendance", "settings"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(f"dashboard:{name}")).status_code, 200)

    def test_students_class_filter(self):
        response = self.client.get(reverse("dashboard:students"), {"class": "8B"})
        shown = response.context["page"].object_list
        self.assertTrue(shown)
        self.assertTrue(all(s.class_name == "8B" for s in shown))

    def test_students_search(self):
        target = self.ds.students[10]
        response = self.client.get(reverse("dashboard:students"), {"q": target.student_id})
        self.assertEqual(list(response.context["page"].object_list), [target])

    def test_invalid_class_ignored(self):
        response = self.client.get(reverse("dashboard:students"), {"class": "<script>"})
        self.assertEqual(response.context["selected_class"], "")

    def test_empty_state(self):
        response = self.client.get(reverse("dashboard:index"), {"q": "zzzz-nobody"})
        self.assertContains(response, "No students match")

    def test_pagination(self):
        response = self.client.get(reverse("dashboard:students"), {"page": 2})
        self.assertEqual(response.context["page"].number, 2)

    def test_student_detail(self):
        s = self.ds.students[0]
        response = self.client.get(reverse("dashboard:student_detail", args=[s.student_id]))
        self.assertContains(response, s.full_name)

    def test_cannot_open_student_from_another_school(self):
        own_ids = {s.student_id for s in self.ds.students}
        other_ds = mock_data.get_dataset(self.other.principal.school_id)
        foreign = next(s for s in other_ds.students if s.student_id not in own_ids)
        response = self.client.get(reverse("dashboard:student_detail", args=[foreign.student_id]))
        self.assertEqual(response.status_code, 404)

    def test_no_demo_labels_on_any_page(self):
        for name in ("index", "students", "classes", "teachers", "attendance", "settings"):
            response = self.client.get(reverse(f"dashboard:{name}"))
            for word in ("Demo", "demo", "fictional", "Fictional", "Illustrative"):
                with self.subTest(page=name, word=word):
                    self.assertNotContains(response, word)

    def test_signed_up_student_appears_in_admin_lists(self):
        student = User.objects.create_user("g@s.test", "g@s.test", PASSWORD)
        profile = StudentProfile.objects.create(
            user=student, full_name="Grace Mensah", school=self.user.principal.school, class_name="9A"
        )
        assign_role(student, "student")

        response = self.client.get(reverse("dashboard:index"))
        self.assertContains(response, "Grace Mensah")  # newest first in "Recent students"
        self.assertEqual(response.context["stats"]["total_students"], len(self.ds.students) + 1)

        response = self.client.get(reverse("dashboard:students"), {"q": "grace mensah"})
        self.assertIn(profile.student_id, [s.student_id for s in response.context["page"].object_list])

        response = self.client.get(reverse("dashboard:student_detail", args=[profile.student_id]))
        self.assertContains(response, "Grace Mensah")
        self.assertContains(response, "No record yet")

    def test_student_from_other_school_not_visible(self):
        student = User.objects.create_user("x@s.test", "x@s.test", PASSWORD)
        profile = StudentProfile.objects.create(
            user=student, full_name="Xavier Elsewhere", school=self.other.principal.school, class_name="7A"
        )
        response = self.client.get(reverse("dashboard:students"), {"q": "Xavier"})
        self.assertEqual(response.context["match_count"], 0)
        self.assertNotContains(response, "Xavier Elsewhere")
        response = self.client.get(reverse("dashboard:student_detail", args=[profile.student_id]))
        self.assertEqual(response.status_code, 404)

    def test_student_role_redirected_away_from_admin_dashboard(self):
        student = User.objects.create_user("g2@s.test", "g2@s.test", PASSWORD)
        StudentProfile.objects.create(
            user=student, full_name="Grace", school=self.user.principal.school, class_name="7A"
        )
        assign_role(student, "student")
        self.client.force_login(student)
        for name in ("index", "students", "settings"):
            with self.subTest(page=name):
                response = self.client.get(reverse(f"dashboard:{name}"))
                self.assertRedirects(response, reverse("student:index"))
