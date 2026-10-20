"""
School data for the dashboards.

Two sources are merged per school by ``get_school_dataset``:
  1. Generated records (this module). These are FICTIONAL: names are randomly
     combined from generic name lists, and no real person is represented.
  2. Real students who signed up with the "Student" role (StudentProfile rows).

Approach: a Python data module (not a fixture). Each school gets its own
deterministic dataset, generated from the school's primary key as the random
seed, so:
  * every principal sees a stable dataset across requests and restarts,
  * different schools see different students (and can't open each other's
    student IDs), which mirrors how real per-school records will behave.

To drop the generated records later, make ``get_school_dataset`` return only
database rows in the same Student/Teacher shapes; views and templates won't
need to change.
"""

import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import lru_cache

from accounts.models import CLASS_NAMES, StudentProfile

STUDENTS_PER_SCHOOL = 64
STATUSES = (("Active", 50), ("On leave", 5), ("Transferred", 4), ("Graduated", 5))
REFERENCE_DATE = date(2026, 9, 1)  # fixed so data doesn't drift day to day

FIRST_NAMES_F = (
    "Amina", "Grace", "Sofia", "Leila", "Nadia", "Chloe", "Imani", "Maya", "Aisha",
    "Clara", "Zara", "Esther", "Ines", "Ruth", "Hana", "Joy", "Mira", "Tessa",
)
FIRST_NAMES_M = (
    "Daniel", "Eli", "Kofi", "Liam", "Omar", "Noah", "Jonah", "Samuel", "Yusuf",
    "Theo", "Arun", "Felix", "Isaac", "Marco", "Peter", "Kenji", "David", "Leo",
)
LAST_NAMES = (
    "Mugisha", "Okafor", "Bennett", "Haddad", "Novak", "Kariuki", "Larsen", "Mensah",
    "Silva", "Tanaka", "Moreau", "Ndayishimiye", "Rossi", "Adeyemi", "Fischer",
    "Iradukunda", "Park", "Costa", "Uwimana", "Kowalski", "Nyambura", "Hughes",
)
SUBJECTS = (
    "Mathematics", "English", "Biology", "Chemistry", "Physics", "History",
    "Geography", "French", "Computer Science", "Art", "Music", "Physical Education",
)


@dataclass(frozen=True)
class Student:
    student_id: str
    full_name: str
    class_name: str
    gender: str
    status: str
    enrollment_date: date
    attendance_rate: float | None  # percentage 0-100; None = no record yet
    registered: bool = False  # True for students who signed up themselves

    @property
    def grade(self):
        return "Grade " + self.class_name.rstrip("AB")

    @property
    def initials(self):
        return "".join(p[0] for p in self.full_name.split()[:2]).upper()


@dataclass(frozen=True)
class Teacher:
    teacher_id: str
    full_name: str
    subject: str
    homeroom: str | None


@dataclass(frozen=True)
class Dataset:
    students: tuple
    teachers: tuple

    @property
    def classes(self):
        return CLASS_NAMES

    def get_student(self, student_id):
        return next((s for s in self.students if s.student_id == student_id), None)


@lru_cache(maxsize=128)
def get_dataset(school_id):
    rng = random.Random(f"school-{school_id}")
    statuses, weights = zip(*STATUSES)

    students = []
    for i in range(STUDENTS_PER_SCHOOL):
        gender = rng.choice(("Female", "Male"))
        first = rng.choice(FIRST_NAMES_F if gender == "Female" else FIRST_NAMES_M)
        enrolled = REFERENCE_DATE - timedelta(days=rng.randint(0, 4 * 365))
        students.append(
            Student(
                student_id=f"STU-{enrolled.year % 100:02d}{i + 1:03d}",
                full_name=f"{first} {rng.choice(LAST_NAMES)}",
                class_name=CLASS_NAMES[i % len(CLASS_NAMES)],
                gender=gender,
                status=rng.choices(statuses, weights)[0],
                enrollment_date=enrolled,
                attendance_rate=round(rng.uniform(78, 100), 1),
            )
        )
    students.sort(key=lambda s: (s.enrollment_date, s.student_id), reverse=True)

    teachers = []
    for i, subject in enumerate(SUBJECTS):
        first = rng.choice(FIRST_NAMES_F + FIRST_NAMES_M)
        teachers.append(
            Teacher(
                teacher_id=f"TCH-{i + 1:03d}",
                full_name=f"{first} {rng.choice(LAST_NAMES)}",
                subject=subject,
                homeroom=CLASS_NAMES[i] if i < len(CLASS_NAMES) else None,
            )
        )

    return Dataset(students=tuple(students), teachers=tuple(teachers))


def student_from_profile(profile):
    return Student(
        student_id=profile.student_id,
        full_name=profile.full_name,
        class_name=profile.class_name,
        gender="Not specified",
        status="Active",
        enrollment_date=profile.created_at.date(),
        attendance_rate=None,
        registered=True,
    )


def get_school_dataset(school):
    """Everything a dashboard shows for ``school``: signed-up students (newest
    first) followed by the school's generated records."""
    profiles = StudentProfile.objects.filter(school=school).order_by("-created_at", "-pk")
    registered = tuple(student_from_profile(p) for p in profiles)
    base = get_dataset(school.pk)
    return replace(base, students=registered + base.students)


def filter_students(students, query="", class_name=""):
    """Case-insensitive search on name or ID, optionally limited to a class."""
    query = (query or "").strip().lower()
    result = students
    if class_name:
        result = [s for s in result if s.class_name == class_name]
    if query:
        result = [
            s for s in result if query in s.full_name.lower() or query in s.student_id.lower()
        ]
    return list(result)


def average_attendance(students):
    """Mean attendance of active students that have an attendance record."""
    active = [
        s.attendance_rate
        for s in students
        if s.status == "Active" and s.attendance_rate is not None
    ]
    return round(sum(active) / len(active), 1) if active else 0.0


def summary(dataset):
    return {
        "total_students": len(dataset.students),
        "active_students": sum(s.status == "Active" for s in dataset.students),
        "total_classes": len(dataset.classes),
        "total_teachers": len(dataset.teachers),
        "attendance_rate": average_attendance(dataset.students),
    }


def class_overview(dataset):
    homerooms = {t.homeroom: t for t in dataset.teachers if t.homeroom}
    rows = []
    for name in dataset.classes:
        members = [s for s in dataset.students if s.class_name == name]
        rows.append(
            {
                "name": name,
                "grade": "Grade " + name.rstrip("AB"),
                "student_count": len(members),
                "active_count": sum(s.status == "Active" for s in members),
                "homeroom_teacher": homerooms.get(name),
                "attendance_rate": average_attendance(members),
            }
        )
    return rows
