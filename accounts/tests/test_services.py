"""Integration tests against the REAL passwordkelia package (no mocking)."""

from unittest import mock

from django.test import SimpleTestCase, override_settings

from accounts.services import PasswordAnalysisError, analyze_password


@override_settings(PASSWORDKELIA_MIN_SCORE=5)
class PasswordkeliaIntegrationTests(SimpleTestCase):
    def test_known_inputs(self):
        cases = {
            "": (0, "Very Weak", "weak"),
            "abc": (1, "Weak", "weak"),
            "abcdefgh": (2, "Fair", "moderate"),
            "Abcdefgh": (3, "Good", "moderate"),
            "Abcdefg1": (4, "Strong", "strong"),
            "Abcdefg1!": (5, "Very Strong", "strong"),
        }
        for password, (score, rating, level) in cases.items():
            with self.subTest(password=password):
                result = analyze_password(password)
                self.assertEqual(result.score, score)
                self.assertEqual(result.rating, rating)
                self.assertEqual(result.level, level)

    def test_short_password_can_score_four_so_policy_requires_five(self):
        result = analyze_password("Aa1!")
        self.assertEqual(result.score, 4)
        self.assertFalse(result.acceptable)

    def test_acceptable_only_at_min_score(self):
        self.assertFalse(analyze_password("Abcdefg1").acceptable)
        self.assertTrue(analyze_password("Abcdefg1!").acceptable)

    @override_settings(PASSWORDKELIA_MIN_SCORE=4)
    def test_min_score_is_configurable(self):
        self.assertTrue(analyze_password("Abcdefg1").acceptable)

    def test_as_dict_never_contains_password(self):
        data = analyze_password("Secret#Pass9").as_dict()
        self.assertNotIn("Secret#Pass9", str(data))
        self.assertEqual(
            set(data), {"score", "max_score", "rating", "level", "acceptable", "min_score"}
        )

    def test_non_string_rejected(self):
        with self.assertRaises(PasswordAnalysisError):
            analyze_password(None)


class PasswordkeliaFailureTests(SimpleTestCase):
    """Mocked: verify how Django behaves when the package misbehaves."""

    def test_package_exception_is_wrapped_without_password(self):
        with mock.patch(
            "accounts.services.evaluate_password", side_effect=RuntimeError("boom")
        ):
            with self.assertRaises(PasswordAnalysisError) as ctx:
                analyze_password("Hunter2!xyz")
        self.assertNotIn("Hunter2!xyz", str(ctx.exception))

    def test_malformed_result_rejected(self):
        for bad in (None, {}, {"score": 9, "rating": "x"}, {"score": "5", "rating": "x"}):
            with self.subTest(bad=bad):
                with mock.patch("accounts.services.evaluate_password", return_value=bad):
                    with self.assertRaises(PasswordAnalysisError):
                        analyze_password("anything")
