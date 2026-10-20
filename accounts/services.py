"""
Adapter around the passwordkelia package.

passwordkelia (distribution name) installs the import package ``kelissword``.
Its only public function, verified against v0.0.2 source:

    kelissword.operations.evaluate_password(password: str) -> dict
        returns {"score": int 0..5, "rating": str}

It awards one point for each of: length >= 8, a lowercase letter, an
uppercase letter, a digit, and a character from string.punctuation. Ratings
are "Very Weak", "Weak", "Fair", "Good", "Strong", "Very Strong". It runs
locally, makes no network calls, and does not return per-criterion feedback.

This module is the ONLY place in the project that imports the package. It
does not re-implement any of the scoring; it only translates the package's
result into a stable shape for views and templates.
"""

from dataclasses import dataclass

from django.conf import settings
from kelissword.operations import evaluate_password

MAX_SCORE = 5

# The scoring rules, copied from the package's README so the UI can show
# them as guidance. This is static text: the UI never evaluates these rules
# itself because the package does not report which ones were met.
PACKAGE_CRITERIA = (
    "At least 8 characters",
    "A lowercase letter",
    "An uppercase letter",
    "A number",
    "A special character (e.g. ! @ # $ %)",
)

# Display level for the meter, derived from the package's 0-5 score.
# 0-1 (Very Weak / Weak) -> weak, 2-3 (Fair / Good) -> moderate,
# 4-5 (Strong / Very Strong) -> strong.
_LEVELS = {0: "weak", 1: "weak", 2: "moderate", 3: "moderate", 4: "strong", 5: "strong"}


class PasswordAnalysisError(Exception):
    """passwordkelia failed or returned something we don't understand."""


@dataclass(frozen=True)
class PasswordStrength:
    score: int
    rating: str
    level: str
    acceptable: bool
    min_score: int
    max_score: int = MAX_SCORE

    def as_dict(self):
        # Deliberately excludes the password itself.
        return {
            "score": self.score,
            "max_score": self.max_score,
            "rating": self.rating,
            "level": self.level,
            "acceptable": self.acceptable,
            "min_score": self.min_score,
        }


def min_score():
    return settings.PASSWORDKELIA_MIN_SCORE


def analyze_password(password):
    """Score ``password`` with passwordkelia.

    Raises PasswordAnalysisError if the package fails or its result does not
    match the documented shape. The password is never included in the
    exception message.
    """
    if not isinstance(password, str):
        raise PasswordAnalysisError("Password must be a string.")

    try:
        result = evaluate_password(password)
    except Exception as exc:
        raise PasswordAnalysisError("Password analysis failed.") from exc

    if not isinstance(result, dict):
        raise PasswordAnalysisError("Unexpected result type from passwordkelia.")
    score = result.get("score")
    rating = result.get("rating")
    if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= MAX_SCORE:
        raise PasswordAnalysisError("Unexpected score from passwordkelia.")
    if not isinstance(rating, str):
        raise PasswordAnalysisError("Unexpected rating from passwordkelia.")

    required = min_score()
    return PasswordStrength(
        score=score,
        rating=rating,
        level=_LEVELS[score],
        acceptable=score >= required,
        min_score=required,
    )
