from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction

from .models import CLASS_NAMES, PrincipalProfile, School, StudentProfile
from .roles import ROLE_CHOICES, assign_role
from .services import PasswordAnalysisError, analyze_password

User = get_user_model()


class RegistrationForm(forms.Form):
    """Signup for both roles.

    Administration: creates a new School and a PrincipalProfile.
    Student: joins an existing School in one of its classes (StudentProfile).
    The chosen role is stored as Django Group membership (see roles.py).
    """

    role = forms.ChoiceField(
        label="I am signing up as", choices=ROLE_CHOICES, widget=forms.RadioSelect,
        initial="administration",
    )
    full_name = forms.CharField(
        label="Full name",
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "e.g. Amina Uwase"}),
    )
    # Administration only.
    school_name = forms.CharField(
        label="School name",
        max_length=150,
        required=False,
        widget=forms.TextInput(
            attrs={"autocomplete": "organization", "placeholder": "e.g. Green Hills Academy"}
        ),
    )
    # Student only.
    school = forms.ModelChoiceField(
        label="Your school",
        queryset=School.objects.order_by("name"),
        required=False,
        empty_label="Select your school",
    )
    class_name = forms.ChoiceField(
        label="Your class",
        choices=[("", "Select your class")] + [(c, f"Class {c}") for c in CLASS_NAMES],
        required=False,
    )
    email = forms.EmailField(
        label="Email address",
        max_length=150,
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "you@school.org"}),
    )
    password1 = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean_full_name(self):
        name = self.cleaned_data["full_name"].strip()
        if not name:
            raise forms.ValidationError("Please enter your full name.")
        return name

    def clean_school_name(self):
        # Required-ness depends on the role, so it's checked in clean().
        return self.cleaned_data["school_name"].strip()

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"]).lower()
        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(
            email__iexact=email
        ).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        # Re-evaluated on the server; any strength value from the browser is ignored.
        try:
            strength = analyze_password(password)
        except PasswordAnalysisError:
            raise forms.ValidationError(
                "We couldn't check your password strength right now. Please try again."
            )
        if not strength.acceptable:
            raise forms.ValidationError(
                f"Password is rated “{strength.rating}” ({strength.score}/{strength.max_score}). "
                f"It needs a score of at least {strength.min_score}/{strength.max_score}."
            )
        return password

    def clean(self):
        cleaned = super().clean()

        role = cleaned.get("role")
        if role == "administration" and not cleaned.get("school_name"):
            self.add_error("school_name", "Please enter your school's name.")
        if role == "student":
            if not cleaned.get("school") and "school" not in self.errors:
                self.add_error("school", "Please choose your school.")
            if not cleaned.get("class_name"):
                self.add_error("class_name", "Please choose your class.")

        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Passwords do not match.")
        elif p1 and cleaned.get("email"):
            # Django's built-in checks (common passwords, similarity to email/name).
            probe = User(
                username=cleaned["email"],
                email=cleaned["email"],
                first_name=cleaned.get("full_name", ""),
            )
            try:
                password_validation.validate_password(p1, probe)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return cleaned

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        # create_user hashes the password; is_staff/is_superuser stay False.
        user = User.objects.create_user(
            username=data["email"],
            email=data["email"],
            password=data["password1"],
            first_name=data["full_name"][:150],
        )
        if data["role"] == "administration":
            school = School.objects.create(name=data["school_name"])
            PrincipalProfile.objects.create(user=user, full_name=data["full_name"], school=school)
        else:
            StudentProfile.objects.create(
                user=user,
                full_name=data["full_name"],
                school=data["school"],
                class_name=data["class_name"],
            )
        assign_role(user, data["role"])
        return user


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "That email and password don't match an account. "
        "Check for typos and try again.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()
