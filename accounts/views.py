from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .forms import EmailAuthenticationForm, RegistrationForm
from .models import School
from .roles import home_url
from .services import PACKAGE_CRITERIA, PasswordAnalysisError, analyze_password, min_score

MAX_PASSWORD_LENGTH = 256


@login_required
def home(request):
    """Send each signed-in user to the dashboard for their role."""
    return redirect(home_url(request.user))


@sensitive_post_parameters("password1", "password2")
@never_cache
def register(request):
    if request.user.is_authenticated:
        return redirect(home_url(request.user))

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Welcome! Your account has been created.")
            return redirect(home_url(user))
    else:
        form = RegistrationForm()

    return render(
        request,
        "accounts/register.html",
        {
            "form": form,
            "criteria": PACKAGE_CRITERIA,
            "min_score": min_score(),
            "has_schools": School.objects.exists(),
        },
    )


@method_decorator(sensitive_post_parameters("password"), name="dispatch")
class PrincipalLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        # Used when there's no safe ?next= URL: go to the role's dashboard.
        return home_url(self.request.user)


class PrincipalLogoutView(LogoutView):
    # Django's LogoutView only accepts POST, so logout is CSRF-protected.
    pass


def _client_key(request):
    return "pwcheck:" + request.META.get("REMOTE_ADDR", "unknown")


def _rate_limited(request):
    key = _client_key(request)
    window = settings.PASSWORD_CHECK_RATE_WINDOW
    cache.add(key, 0, timeout=window)
    try:
        count = cache.incr(key)
    except ValueError:  # key expired between add and incr
        cache.set(key, 1, timeout=window)
        count = 1
    return count > settings.PASSWORD_CHECK_RATE_LIMIT


@sensitive_variables("password")
@sensitive_post_parameters("password")
@never_cache
@require_POST
def password_strength(request):
    """Score a password with passwordkelia. Read-only: never stores, logs or
    echoes the password and never touches account state. CSRF-protected."""
    if _rate_limited(request):
        return JsonResponse(
            {"error": "Too many requests. Please wait a moment and try again."}, status=429
        )

    password = request.POST.get("password", "")
    if len(password) > MAX_PASSWORD_LENGTH:
        return JsonResponse({"error": "Password is too long."}, status=400)

    try:
        strength = analyze_password(password)
    except PasswordAnalysisError:
        return JsonResponse(
            {"error": "Password strength check is temporarily unavailable."}, status=503
        )
    return JsonResponse(strength.as_dict())
