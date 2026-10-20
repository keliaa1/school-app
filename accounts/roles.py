"""
Roles are Django auth Groups.

    "Administration"  -> school dashboard at /dashboard/
    "Student"         -> student dashboard at /student/

A user's role is decided ONLY by group membership. The profile models
(PrincipalProfile / StudentProfile) hold the data each role needs. The groups
themselves are created by migration accounts/0003_create_role_groups.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.shortcuts import redirect, render
from django.urls import reverse

ADMINISTRATION = "Administration"
STUDENT = "Student"

# Value submitted by the signup form -> group name.
ROLE_CHOICES = (("administration", ADMINISTRATION), ("student", STUDENT))
ROLE_GROUPS = dict(ROLE_CHOICES)


def get_role(user):
    """Return ADMINISTRATION, STUDENT or None for ``user``."""
    if not user.is_authenticated:
        return None
    names = set(user.groups.values_list("name", flat=True))
    if ADMINISTRATION in names:
        return ADMINISTRATION
    if STUDENT in names:
        return STUDENT
    return None


def assign_role(user, role_key):
    group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role_key])
    user.groups.add(group)


def home_url(user):
    """Where a signed-in user belongs."""
    role = get_role(user)
    if role == STUDENT:
        return reverse("student:index")
    # Administrators, and users with no role (who then see the no-role page).
    return reverse("dashboard:index")


def no_role_response(request):
    return render(request, "accounts/no_role.html", status=403)


def role_required(role):
    """Require login and membership of ``role``'s group.

    Signed-in users with the other role are sent to their own dashboard;
    users with no role at all get a 403 page.
    """

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user_role = get_role(request.user)
            if user_role == role:
                return view(request, *args, **kwargs)
            if user_role is not None:
                return redirect(home_url(request.user))
            return no_role_response(request)

        return wrapper

    return decorator
