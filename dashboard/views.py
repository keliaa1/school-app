from functools import wraps

from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render

from accounts.models import PrincipalProfile
from accounts.roles import ADMINISTRATION, no_role_response, role_required

from . import mock_data

RECENT_LIMIT = 8
STUDENTS_PER_PAGE = 12


def principal_required(view):
    """Require the Administration role AND a principal profile, then pass the
    school's dataset to the view so every page is scoped to that school."""

    @role_required(ADMINISTRATION)
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            profile = request.user.principal
        except PrincipalProfile.DoesNotExist:
            return no_role_response(request)
        request.principal = profile
        dataset = mock_data.get_school_dataset(profile.school)
        return view(request, dataset, *args, **kwargs)

    return wrapper


def _context(request, active, **extra):
    return {
        "profile": request.principal,
        "school": request.principal.school,
        "role": ADMINISTRATION,
        "active_nav": active,
        **extra,
    }


def _filters(request, dataset):
    q = request.GET.get("q", "").strip()[:100]
    class_name = request.GET.get("class", "")
    if class_name not in dataset.classes:
        class_name = ""
    return q, class_name


@principal_required
def index(request, dataset):
    q, class_name = _filters(request, dataset)
    matches = mock_data.filter_students(dataset.students, q, class_name)
    return render(
        request,
        "dashboard/index.html",
        _context(
            request,
            "overview",
            stats=mock_data.summary(dataset),
            students=matches[:RECENT_LIMIT],
            match_count=len(matches),
            classes=dataset.classes,
            q=q,
            selected_class=class_name,
        ),
    )


@principal_required
def students(request, dataset):
    q, class_name = _filters(request, dataset)
    matches = mock_data.filter_students(dataset.students, q, class_name)
    page = Paginator(matches, STUDENTS_PER_PAGE).get_page(request.GET.get("page"))
    return render(
        request,
        "dashboard/students.html",
        _context(
            request,
            "students",
            page=page,
            match_count=len(matches),
            classes=dataset.classes,
            q=q,
            selected_class=class_name,
        ),
    )


@principal_required
def student_detail(request, dataset, student_id):
    student = dataset.get_student(student_id)
    if student is None:
        # Also covers IDs that belong to another principal's school.
        raise Http404("Student not found.")
    homeroom = next((t for t in dataset.teachers if t.homeroom == student.class_name), None)
    return render(
        request,
        "dashboard/student_detail.html",
        _context(request, "students", student=student, homeroom=homeroom),
    )


@principal_required
def classes(request, dataset):
    return render(
        request,
        "dashboard/classes.html",
        _context(request, "classes", rows=mock_data.class_overview(dataset)),
    )


@principal_required
def teachers(request, dataset):
    return render(
        request,
        "dashboard/teachers.html",
        _context(request, "teachers", teachers=dataset.teachers),
    )


@principal_required
def attendance(request, dataset):
    return render(
        request,
        "dashboard/attendance.html",
        _context(
            request,
            "attendance",
            overall=mock_data.average_attendance(dataset.students),
            rows=mock_data.class_overview(dataset),
        ),
    )


@principal_required
def settings_page(request, dataset):
    return render(request, "dashboard/settings.html", _context(request, "settings"))
