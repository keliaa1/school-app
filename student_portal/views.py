from functools import wraps

from django.shortcuts import render

from accounts.models import StudentProfile
from accounts.roles import STUDENT, no_role_response, role_required
from dashboard import mock_data


def student_required(view):
    """Require the Student role AND a student profile, then pass the profile
    and its school's dataset to the view."""

    @role_required(STUDENT)
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            profile = request.user.student
        except StudentProfile.DoesNotExist:
            return no_role_response(request)
        dataset = mock_data.get_school_dataset(profile.school)
        return view(request, profile, dataset, *args, **kwargs)

    return wrapper


def _context(profile, dataset, active, **extra):
    homeroom = next((t for t in dataset.teachers if t.homeroom == profile.class_name), None)
    classmates = [
        s
        for s in dataset.students
        if s.class_name == profile.class_name and s.student_id != profile.student_id
    ]
    return {
        "profile": profile,
        "school": profile.school,
        "role": STUDENT,
        "active_nav": active,
        "homeroom": homeroom,
        "classmates": classmates,
        **extra,
    }


@student_required
def index(request, profile, dataset):
    return render(
        request,
        "student/index.html",
        _context(profile, dataset, "overview", teachers=dataset.teachers),
    )


@student_required
def my_class(request, profile, dataset):
    return render(request, "student/my_class.html", _context(profile, dataset, "class"))
