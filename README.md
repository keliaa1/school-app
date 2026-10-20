# School Desk: School Dashboard

A Django web app with two roles, stored as Django Groups. **Administration**
users create a school and manage its dashboard. **Students** join a school
and get their own dashboard. For a full walkthrough of how it works, see
**[HOW_IT_WORKS.md](HOW_IT_WORKS.md)**.
During registration, passwords are scored live by the
[`passwordkelia`](https://test.pypi.org/project/passwordkelia/0.0.2/) package.

## Features

- **Signup with a role** (`/register/`): *Administration* (creates a school) or
  *Student* (picks a school + class). Live password-strength
  feedback from `passwordkelia`, re-checked on the server when you submit.
- **Login / logout** with email + password (Django sessions, CSRF, hashed passwords).
- **Dashboard** (`/dashboard/`): summary cards, recent students with search,
  class filter and empty state.
- **Students** (`/dashboard/students/`): search, class filter, pagination,
  and a detail page per student.
- **Classes, Teachers, Attendance, Settings** pages for administrators.
- **Student dashboard** (`/student/`): profile, class, homeroom teacher,
  teachers and classmates.
- Each role is redirected away from the other's pages. Everyone sees only their own school.
- Students who sign up appear in their school administrator's student list.
- Responsive light-green UI with the Outfit font and Lucide icons.

## Requirements

- **Python 3.12 or newer** (Django 6.1 requires it; developed on 3.14).
- Internet access on first page load, for Google Fonts and Lucide icons (unpkg CDN).

## Setup (Windows PowerShell)

```powershell
cd school_dashboard
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

macOS/Linux: use `python3 -m venv .venv` and `source .venv/bin/activate`.

Then open **http://127.0.0.1:8000/**. You'll be redirected to the login page.

### Installing passwordkelia

`requirements.txt` already handles this. It adds TestPyPI as an *extra*
index, and pins every package (Django included) with sha256 hashes from its
official index. That way pip can't pick up a look-alike package that someone
uploaded to TestPyPI. To install only the package by hand:

```bash
pip install --index-url https://test.pypi.org/simple/ --no-deps passwordkelia==0.0.2
```

Note: the distribution is called `passwordkelia`, but you import it as **`kelissword`**.

## Creating accounts

Create an **Administration** account first: a student can only join a school
that already exists.

1. Go to http://127.0.0.1:8000/register/ and choose **Administration**.
2. Fill in your name, school, email and a password. Watch the strength meter;
   the **Create account** button unlocks when the password scores **5/5**
   and the confirmation matches. Example that passes: `Green#Hills2026`.
3. You're signed in and taken to `/dashboard/`.
4. Log out, register again as **Student**, and pick that school and a class.
   You land on `/student/`, and the administrator now sees you in their student list.

The public form always creates normal (non-staff, non-superuser) accounts. For
the Django admin (`/admin/`), create a superuser separately with
`python manage.py createsuperuser`. Admin accounts have no school, so they
get a "No school profile" page on the dashboard.

## Running the tests

```powershell
python manage.py test
```

72 tests cover the real `passwordkelia` integration (not mocked), registration
rules, login/logout, access control, the analysis endpoint (no password echo,
CSRF, rate limit, POST-only), and mock-data search/filtering. The package is
mocked only in tests that check how the app behaves when the package fails.

## Architecture

```
config/            settings, root URLs
accounts/
  services.py      ← the ONLY module that imports passwordkelia (adapter)
  forms.py         registration (server-side re-validation) + email login form
  views.py         register, login, logout, password-strength API
  models.py        School, PrincipalProfile, StudentProfile
  roles.py         role = Django Group; role_required decorator; home_url
  tests/
dashboard/
  mock_data.py     generated school records + signed-up students; search/filter/summary
  views.py         admin pages; `principal_required` scopes data to the user's school
  tests/
student_portal/    student dashboard (/student/)
templates/         base, app_layout (shared shell), auth pages, dashboard layout + pages, partials
static/css/styles.css
static/js/password-checker.js   debounced calls to the strength API (no scoring in JS)
static/js/app.js                icons, sidebar, profile menu, password show/hide
```

### passwordkelia integration

Verified API (v0.0.2 source):

```python
from kelissword.operations import evaluate_password
evaluate_password("Abcdefg1!")  # -> {"score": 5, "rating": "Very Strong"}
```

It awards 1 point each for: length ≥ 8, a lowercase letter, an uppercase letter,
a digit, and a punctuation character. Ratings are Very Weak (0), Weak, Fair,
Good, Strong, Very Strong (5). It never raises: non-strings and empty strings
score 0. It runs **locally**, with no network calls or external service.

It does **not** report *which* criteria were met. So the registration page
shows the package's five criteria as fixed guidance text and never ticks them
off itself. That would mean re-implementing the scoring in JavaScript.

`accounts/services.py`:
- calls `evaluate_password` and checks the result is in the documented shape
  (anything else, or an exception, becomes `PasswordAnalysisError`);
- adds `level` for the meter colour: score 0–1 → weak, 2–3 → moderate, 4–5 → strong.
  The UI also keeps the bar amber until the password meets the policy;
- adds `acceptable = score >= PASSWORDKELIA_MIN_SCORE`.

**Acceptance policy: score 5 by default** (`PASSWORDKELIA_MIN_SCORE` in
settings or env var). Why not 4? `"Aa1!"` scores 4 without meeting the
length rule, so only 5 guarantees ≥ 8 characters.

On submit, Django also runs two of its own validators: common passwords, and
similarity to your name/email. They catch passwords like `Password1!`, which
scores 5/5 but is one of the most common passwords. These checks run only on
submit, not in the live meter.

### Password privacy

- `POST /api/password-strength/` is CSRF-protected and POST-only. It is
  rate-limited (60 requests/min per IP) and caps input at 256 characters.
  The response is marked `Cache-Control: no-store`.
- The response contains only `score, max_score, rating, level, acceptable,
  min_score`, never the password. Nothing is stored or logged, and the
  endpoint never touches accounts.
- The password is sent form-encoded, so Django's `sensitive_post_parameters` /
  `sensitive_variables` hide it from error reports.
- Accounts are created with `create_user` (PBKDF2 hashing). Password fields
  are never re-filled after a failed submit, and the page redirects after success.

### School data

`dashboard/mock_data.py` generates 64 students, 12 teachers and 8 classes per
school, seeded from the school's ID, so each school gets its own stable set.
The names are random combinations of generic names, not real people.
`get_school_dataset()` puts students who signed up with the Student role in
front of the generated ones. The site no longer labels this data as demo
data, but in the code it is still generated. See HOW_IT_WORKS.md for how to
replace it with real records.

## Production notes

Set these environment variables:

| Variable | Example |
|---|---|
| `DJANGO_DEBUG` | `0` |
| `DJANGO_SECRET_KEY` | a long random string (required when DEBUG=0) |
| `DJANGO_ALLOWED_HOSTS` | `principal.example.org` |

With `DEBUG=0` the app forces HTTPS redirects, secure cookies and HSTS. Run
`python manage.py collectstatic`, serve over HTTPS behind a real web server,
and use a shared cache such as Redis instead of LocMemCache. Otherwise the
rate limit only applies per process.
