from django.conf import settings
from django.db import models

# The classes every school runs. Students pick one at signup.
CLASS_NAMES = ("7A", "7B", "8A", "8B", "9A", "9B", "10A", "10B")


class School(models.Model):
    name = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class BaseProfile(models.Model):
    full_name = models.CharField(max_length=150)

    class Meta:
        abstract = True

    @property
    def first_name(self):
        return self.full_name.split()[0] if self.full_name.strip() else ""


class PrincipalProfile(BaseProfile):
    """Profile of a user in the Administration group. One per school."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="principal"
    )
    school = models.OneToOneField(School, on_delete=models.PROTECT, related_name="principal")

    def __str__(self):
        return f"{self.full_name} ({self.school})"


class StudentProfile(BaseProfile):
    """Profile of a user in the Student group. Many per school."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student"
    )
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="students")
    class_name = models.CharField(max_length=10, choices=[(c, c) for c in CLASS_NAMES])
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.full_name} ({self.school}, {self.class_name})"

    @property
    def student_id(self):
        # "R" keeps signed-up students' IDs distinct from the generated ones.
        return f"STU-R{self.pk:04d}"
