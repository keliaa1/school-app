# How School Desk Works: A Deep Walkthrough

This guide explains the whole project from the ground up: how a request moves
through Django, how the two roles work, how `passwordkelia` scores passwords,
where the data comes from, and how each page gets built. Read it top to bottom
the first time. After that, use it as a reference.

---

## Contents

1. [The big picture](#1-the-big-picture)
2. [Project layout: what every file does](#2-project-layout-what-every-file-does)
3. [How a request travels through Django](#3-how-a-request-travels-through-django)
4. [The database: models and how they connect](#4-the-database-models-and-how-they-connect)
5. [Roles with Django Groups](#5-roles-with-django-groups)
6. [Sign-up, step by step](#6-sign-up-step-by-step)
7. [Password strength with passwordkelia](#7-password-strength-with-passwordkelia)
8. [Login, logout and redirects](#8-login-logout-and-redirects)
9. [Protecting pages: the decorators](#9-protecting-pages-the-decorators)
10. [Where the school data comes from](#10-where-the-school-data-comes-from)
11. [The administration dashboard](#11-the-administration-dashboard)
12. [The student dashboard](#12-the-student-dashboard)
13. [Templates: how pages are assembled](#13-templates-how-pages-are-assembled)
14. [Front-end: CSS and JavaScript](#14-front-end-css-and-javascript)
15. [Security, end to end](#15-security-end-to-end)
16. [Tests](#16-tests)
17. [Common tasks: how to change things](#17-common-tasks-how-to-change-things)
18. [Known limitations](#18-known-limitations)

---

## 1. The big picture

School Desk is a single Django project with three apps:

| App | URL prefix | Job |
|---|---|---|
| `accounts` | `/`, `/register/`, `/login/`, `/logout/`, `/api/password-strength/` | Sign-up, login, roles, password scoring |
| `dashboard` | `/dashboard/...` | The **Administration** dashboard (whole school) |
| `student_portal` | `/student/...` | The **Student** dashboard (one student's view) |

Everything is server-rendered: Django builds the full HTML for each page. The
only JavaScript that talks to the server is the live password-strength meter.
There's no React and no separate front-end build. The browser loads HTML,
one CSS file, and three small JS files.

```
             ┌──────────────────────── Browser ────────────────────────┐
             │  HTML pages (Django templates)   +  styles.css          │
             │  app.js  (menus, icons)                                 │
             │  register-role.js  (show/hide role fields)              │
             │  password-checker.js ──── POST /api/password-strength/ ─┼──┐
             └─────────────────────────────────────────────────────────┘  │
                                   │ normal page requests                 │
                                   ▼                                      ▼
┌─────────────────────────────── Django ─────────────────────────────────────┐
│ config/urls.py ─► accounts / dashboard / student_portal views              │
│                                                                            │
│ accounts/roles.py      who is this user? (Group membership)                │
│ accounts/services.py   the ONLY place that calls passwordkelia             │
│ dashboard/mock_data.py the school's students/teachers/classes              │
│                                                                            │
│ SQLite (db.sqlite3): users, groups, schools, profiles, sessions            │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Project layout: what every file does

```
school_dashboard/
├── manage.py                     Django's command-line entry point
├── requirements.txt              Pinned + hashed dependencies (incl. passwordkelia)
├── db.sqlite3                    The development database (created by `migrate`)
│
├── config/                       Project-level configuration
│   ├── settings.py               Apps, database, security, password policy
│   ├── urls.py                   Top-level URL routing → each app's urls.py
│   ├── wsgi.py / asgi.py         Entry points for production servers
│
├── accounts/                     Everything about who you are
│   ├── models.py                 School, PrincipalProfile, StudentProfile, CLASS_NAMES
│   ├── roles.py                  Roles = Groups; get_role, assign_role, role_required, home_url
│   ├── services.py               Adapter around passwordkelia (analyze_password)
│   ├── forms.py                  RegistrationForm (both roles), EmailAuthenticationForm
│   ├── views.py                  home, register, login, logout, password_strength API
│   ├── urls.py                   URL patterns for the views above
│   ├── admin.py                  Makes the models editable in /admin/
│   ├── migrations/
│   │   ├── 0001_initial.py           School + PrincipalProfile tables
│   │   ├── 0002_student_profile.py   StudentProfile table
│   │   └── 0003_create_role_groups.py Creates the two Groups (data migration)
│   └── tests/                    test_services.py (package), test_views.py (flows)
│
├── dashboard/                    Administration role
│   ├── mock_data.py              Generated school records + merging in real students
│   ├── views.py                  Overview, Students, Student detail, Classes, Teachers, Attendance, Settings
│   ├── urls.py
│   └── tests/test_dashboard.py
│
├── student_portal/               Student role
│   ├── views.py                  My dashboard, My class
│   ├── urls.py
│   └── tests/test_student_portal.py
│
├── templates/
│   ├── base.html                 <html>, fonts, CSS, scripts — every page extends this
│   ├── app_layout.html           Signed-in shell: sidebar, top bar, profile menu
│   ├── accounts/                 auth_layout, register, login, field partial, no_role
│   ├── dashboard/                layout (admin nav) + one template per admin page + partials
│   └── student/                  layout (student nav) + index + my_class
│
└── static/
    ├── css/styles.css            The whole design system (colors, layout, components)
    └── js/
        ├── app.js                Icons, sidebar, profile menu, show/hide password, auto-filter
        ├── register-role.js      Shows the fields for the chosen role on the sign-up form
        └── password-checker.js   Debounced calls to the strength API, updates the meter
```

---

## 3. How a request travels through Django

Here is what happens when a signed-in administrator opens
`http://127.0.0.1:8000/dashboard/students/?q=grace&class=8A`:

```
1. Browser sends GET /dashboard/students/?q=grace&class=8A  (+ session cookie)
2. MIDDLEWARE (config/settings.py, runs top → bottom)
     SecurityMiddleware        security headers, HTTPS redirect in production
     SessionMiddleware         reads the session cookie → loads the session from the DB
     CsrfViewMiddleware        checks CSRF tokens on POST requests
     AuthenticationMiddleware  turns the session into request.user
     MessageMiddleware         one-time "flash" messages ("Welcome! ...")
     XFrameOptionsMiddleware   forbids embedding the site in iframes
3. URL ROUTING
     config/urls.py      "dashboard/"  → include("dashboard.urls")
     dashboard/urls.py   "students/"   → views.students
4. DECORATORS wrapped around the view (section 9)
     login_required        not signed in?  → redirect to /login/?next=...
     role_required(ADMIN)  wrong role?     → redirect to your own dashboard
     principal_required    loads the profile + the school's dataset
5. THE VIEW  dashboard.views.students(request, dataset)
     reads q / class from the URL, filters the students, paginates 12 per page
6. TEMPLATE  templates/dashboard/students.html → layout.html → app_layout.html → base.html
7. RESPONSE  finished HTML goes back to the browser, which then loads CSS/JS/icons
```

Every page follows the same pattern: **URL → decorators → view → template.**

---

## 4. The database: models and how they connect

Django's built-in `User` model holds login information (email as username,
hashed password). The project adds three models in `accounts/models.py`:

```
                ┌──────────────┐        ┌─────────────────┐
                │  auth.Group  │◄──M2M──│    auth.User    │
                │──────────────│        │─────────────────│
                │ Administration│       │ username (=email)│
                │ Student      │        │ email           │
                └──────────────┘        │ password (hash) │
                                        └───┬─────────┬───┘
                               one-to-one   │         │  one-to-one
                       ┌────────────────────┘         └──────────────────┐
                       ▼                                                 ▼
          ┌────────────────────────┐                        ┌────────────────────────┐
          │   PrincipalProfile     │                        │    StudentProfile      │
          │────────────────────────│                        │────────────────────────│
          │ user  (→ User)         │                        │ user  (→ User)         │
          │ full_name              │                        │ full_name              │
          │ school (one-to-one)    │                        │ school (foreign key)   │
          └───────────┬────────────┘                        │ class_name  "8A" …     │
                      │ exactly one                         │ created_at             │
                      ▼                                     └───────────┬────────────┘
               ┌─────────────┐          many students per school        │
               │   School    │◄─────────────────────────────────────────┘
               │─────────────│
               │ name        │
               │ created_at  │
               └─────────────┘
```

Key points:

- **`BaseProfile`** is an *abstract* model. It creates no table of its own; it
  just shares the `full_name` field and the `first_name` property ("Amina
  Uwase" → "Amina") with both profiles.
- **One administrator per school.** `PrincipalProfile.school` is a
  `OneToOneField`, so each administrator creates a brand-new school at sign-up.
- **Many students per school.** `StudentProfile.school` is a `ForeignKey`.
- **`on_delete=PROTECT`** on `school` means you can't delete a school while
  profiles still point to it. That prevents orphaned accounts.
- **`related_name`** lets you go backwards: `user.principal`, `user.student`,
  `school.students.all()`.
- **`StudentProfile.student_id`** is a computed property, `STU-R0007` for
  profile #7. The "R" (registered) keeps these IDs from ever clashing with
  generated IDs like `STU-25001`.
- **`CLASS_NAMES`** (`7A` … `10B`) lives in `accounts/models.py` because both
  the sign-up form and the dashboards need it.

**Migrations** are Django's version history for the database. `0001` and
`0002` create tables. `0003_create_role_groups` is a *data migration*: it
inserts the two Group rows and puts existing accounts into the right group.
That's why your pre-roles account was automatically made an administrator.
Run them with `python manage.py migrate`.

---

## 5. Roles with Django Groups

Django has a built-in `Group` model. A user can belong to any number of
groups. This project uses exactly two, as **roles**:

| Group name | Dashboard | Profile it needs |
|---|---|---|
| `Administration` | `/dashboard/` | `PrincipalProfile` |
| `Student` | `/student/` | `StudentProfile` |

All role logic lives in **`accounts/roles.py`**:

```python
get_role(user)            # → "Administration", "Student", or None
assign_role(user, "student")   # adds the user to the Student group
home_url(user)            # → "/student/" for students, "/dashboard/" otherwise
role_required(STUDENT)    # decorator: only this role may open the view
```

**Why both a Group and a Profile?** They answer different questions:

- The **Group** answers *"what is this person allowed to see?"* It's the
  single source of truth for the role. You can also see and change it in
  `/admin/` under *Users → Groups*.
- The **Profile** answers *"what is this person's data?"* (name, school, class).

The decorators check **both**. If someone is in the Student group but somehow
has no StudentProfile, they get the "No dashboard for this account" page (403)
instead of a crash.

**Superusers** you create with `createsuperuser` have no group. They can use
`/admin/`, but visiting a dashboard shows the no-role page. That's on purpose:
an admin-site account isn't a school account.

---

## 6. Sign-up, step by step

Sign-up is handled by `RegistrationForm` (`accounts/forms.py`) and the
`register` view (`accounts/views.py`).

### 6.1 The form fields

| Field | Shown for | Required when |
|---|---|---|
| `role` (radio cards) | everyone | always: must be `administration` or `student` |
| `full_name` | everyone | always |
| `school_name` (text) | Administration | role = administration |
| `school` (dropdown of existing schools) | Student | role = student |
| `class_name` (dropdown 7A…10B) | Student | role = student |
| `email`, `password1`, `password2` | everyone | always |

`school_name`, `school` and `class_name` are declared with `required=False`,
because whether they're needed depends on the role. The form's `clean()`
method enforces that afterwards.

### 6.2 What happens in the browser

1. The page loads. `register-role.js` reads the selected role and hides the
   section (`data-role-section="..."`) for the other role. If JavaScript is
   off, both sections stay visible and everything still works.
2. You type a password. `password-checker.js` waits 300 ms after your last
   keystroke, then asks the server for a score (section 7) and updates the meter.
3. **Create account** stays disabled until the server says the password is
   acceptable **and** the two password fields match.

### 6.3 What happens on the server when you submit

```
POST /register/
  │
  ├─ CsrfViewMiddleware: is the hidden csrfmiddlewaretoken valid?  no → 403
  │
  ├─ register view → RegistrationForm(request.POST).is_valid()
  │     field by field:
  │       role         must be one of the two choices
  │       full_name    stripped, must not be blank
  │       school       must be the ID of an existing School (if given)
  │       class_name   must be one of CLASS_NAMES (if given)
  │       email        valid format, lower-cased, not already used (case-insensitive)
  │       password1    ★ re-scored with passwordkelia ON THE SERVER (section 7)
  │     then clean():
  │       role-specific required fields
  │       password1 == password2
  │       Django's validators: not a common password, not too similar to your email/name
  │
  ├─ invalid → re-render the page with error messages (passwords are NOT re-filled)
  │
  └─ valid → form.save()  — inside one database transaction:
        User.objects.create_user(...)      password is hashed (PBKDF2), never stored plain
        Administration: School.create + PrincipalProfile.create
        Student:        StudentProfile.create (joins the chosen school)
        assign_role(user, role)            add to the Group
     then login(request, user) and redirect to home_url(user)
```

Things worth noticing:

- **The browser's opinion is ignored.** Even if someone edits the page and
  submits `score=5`, the server scores the password again itself.
- **`@transaction.atomic`** on `save()` means that if any step fails, none of
  it is saved. You never get a user without a profile.
- **Students can't create schools.** The student branch never reads
  `school_name`, even if someone submits it.
- **Nobody can become staff or superuser** through sign-up.
  `create_user` always creates ordinary users, and the form has no such fields.

---

## 7. Password strength with passwordkelia

### 7.1 What the package actually does

The package is installed as `passwordkelia` but imported as **`kelissword`**.
Its only function:

```python
from kelissword.operations import evaluate_password

evaluate_password("Abcdefg1!")   # {'score': 5, 'rating': 'Very Strong'}
```

It gives one point for each of these (maximum 5):

1. at least 8 characters
2. a lowercase letter
3. an uppercase letter
4. a digit
5. a punctuation character (`!@#$%...`)

| Score | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| Rating | Very Weak | Weak | Fair | Good | Strong | Very Strong |

It runs entirely on your machine, with no internet calls. It never raises an
error (non-text input just scores 0). It does **not** tell you *which* rules
passed, only the total.

### 7.2 The adapter: `accounts/services.py`

This is the **only file that imports the package**. `analyze_password(pw)`:

1. calls `evaluate_password(pw)`;
2. checks the result has the documented shape (a dict, `score` an int from 0
   to 5, `rating` a string). If the package ever crashes or changes, this
   raises `PasswordAnalysisError` instead of letting garbage through;
3. returns a `PasswordStrength` object with:
   - `score`, `rating`: straight from the package
   - `level`: for the meter colour (0–1 weak, 2–3 moderate, 4–5 strong)
   - `acceptable`: `score >= PASSWORDKELIA_MIN_SCORE`
   - `min_score`, `max_score`

If the package is ever swapped or upgraded, only this file changes.

### 7.3 The policy: why 5/5

`PASSWORDKELIA_MIN_SCORE = 5` in `config/settings.py`. Here's why not 4:
`"Aa1!"` scores **4** (lower + upper + digit + symbol) while being only 4
characters long. Only a score of 5 guarantees the length rule. You can change
the policy in settings or with the `PASSWORDKELIA_MIN_SCORE` environment
variable.

### 7.4 The live meter: `POST /api/password-strength/`

```
password-checker.js                          accounts.views.password_strength
───────────────────                          ────────────────────────────────
user stops typing for 300 ms
POST password=… (form-encoded)
  header X-CSRFToken: …          ──────►     @require_POST       GET → 405
                                             CSRF check          missing → 403
                                             rate limit          >60/min per IP → 429
                                             length check        >256 chars → 400
                                             analyze_password()  package error → 503
                                 ◄──────     JSON: {score, max_score, rating,
                                                    level, acceptable, min_score}
update bar, label, "4/5 — needs 5/5"
enable/disable the submit button
```

Details:

- **Out-of-order replies are ignored.** Each request gets an increasing
  `requestId`. If an older reply arrives after a newer one, it's thrown away,
  so the meter always matches what's in the box.
- **The bar stays amber below the policy.** The package calls 4/5 "Strong",
  so the label says "Strong", but the bar stays amber because 4 doesn't meet
  the 5/5 policy. This avoids a green bar next to a locked button.
- **The response never contains the password**, and it's marked
  `Cache-Control: no-store`.
- **The rate limiter** (`_rate_limited`) counts requests per IP address in
  Django's cache, with a 60-second window.
- **The five rules are shown as plain hints**, copied from the package's
  README (`PACKAGE_CRITERIA`). The page never ticks them off individually,
  because that would mean re-implementing the scoring in JavaScript.

---

## 8. Login, logout and redirects

- **Login** (`PrincipalLoginView`, based on Django's `LoginView`) uses
  `EmailAuthenticationForm`. It's the standard form with an email field that's
  lower-cased, so `Amina@School.test` works too. Wrong credentials show a
  friendly message, and it doesn't say whether the email or the password was wrong.
- **After login** Django normally goes to `LOGIN_REDIRECT_URL`. Our view
  overrides `get_default_redirect_url()` to return `home_url(user)`, so
  students land on `/student/` and administrators on `/dashboard/`. If you
  were sent to login from a protected page (`?next=/dashboard/students/`),
  you go back there instead.
- **`/`** (the `home` view) also just redirects to `home_url(user)`.
  Anonymous visitors go to the login page.
- **Logout** only accepts **POST** (Django's rule). That's why the sidebar's
  Logout is a small form with a CSRF token rather than a link: a malicious
  site can't log you out with an `<img src="/logout/">`. Afterwards you're
  sent to `/login/`.
- **Sessions:** after login, Django stores a session ID in a cookie
  (`HttpOnly`, so JavaScript can't read it). The session data itself lives in
  the database. Logging out deletes it.

---

## 9. Protecting pages: the decorators

Decorators are functions that wrap a view and run checks before it. They stack
like layers of an onion:

```
dashboard pages:   login_required → role_required(ADMINISTRATION) → principal_required → view
student pages:     login_required → role_required(STUDENT)        → student_required   → view
```

**`role_required(role)`** (`accounts/roles.py`):

| Situation | Result |
|---|---|
| not logged in | redirect to `/login/?next=<page>` |
| has the right role | the view runs |
| has the *other* role | redirect to their own dashboard |
| has no role at all | 403 "No dashboard for this account" |

**`principal_required`** (`dashboard/views.py`) then loads
`request.user.principal`, builds that school's dataset, and passes it to the
view as an argument. **`student_required`** (`student_portal/views.py`) does
the same with `request.user.student`.

Because the dataset is always built from **the logged-in user's own school**,
a view physically can't show another school's data. For example, the
student-detail page looks the ID up *inside your school's dataset*. Another
school's student ID simply isn't found, so you get a 404.

---

## 10. Where the school data comes from

File: `dashboard/mock_data.py`. There are **two sources**, merged per school.

### 10.1 Generated records

`get_dataset(school_id)` builds, for each school:

- **64 students** spread evenly over 8 classes (`7A` … `10B`), each with a
  name, gender, status (mostly Active, some On leave / Transferred /
  Graduated), enrollment date and attendance rate (78–100%);
- **12 teachers**, one per subject. The first 8 are homeroom teachers for
  the 8 classes.

The randomness is **seeded with the school's ID**
(`random.Random("school-7")`). Same seed means the same "random" numbers, so:

- a school's data is identical on every page load and after restarts;
- different schools get different data.

`@lru_cache` remembers each school's dataset after the first time, so it isn't
rebuilt on every request. The names are combined from generic lists; they
aren't real people. The site no longer labels them as demo data, but this is
still generated data, not records you've entered.

### 10.2 Students who actually signed up

`get_school_dataset(school)` (the function every view uses):

```python
profiles = StudentProfile.objects.filter(school=school)  # real sign-ups, newest first
registered = [student_from_profile(p) for p in profiles]
return dataset with students = registered + generated
```

`student_from_profile` converts a database row into the same `Student` shape
the generated records use, so templates don't care where a student came from.
Signed-up students have `attendance_rate=None` (shown as "No record yet") and
gender "Not specified", because the sign-up form doesn't ask for those.

### 10.3 The data shapes

```python
Student(student_id, full_name, class_name, gender, status,
        enrollment_date, attendance_rate, registered)
Teacher(teacher_id, full_name, subject, homeroom)
Dataset(students, teachers)  # + .classes, .get_student(id)
```

These are frozen `dataclass`es: plain read-only objects with no database
behind them.

### 10.4 Helper functions

| Function | Used by | What it does |
|---|---|---|
| `filter_students(students, query, class_name)` | Overview, Students | Case-insensitive search in name **or** ID, plus class filter |
| `summary(dataset)` | Overview cards | Totals; attendance = average of *active* students *with* a record |
| `class_overview(dataset)` | Classes, Attendance | Per class: count, active, homeroom teacher, attendance |
| `average_attendance(students)` | several | Mean attendance, skipping `None` |

Every number on the dashboard is **computed from this data**, so the cards,
tables and bars always agree with each other.

---

## 11. The administration dashboard

All views are in `dashboard/views.py`. Every view gets `dataset` from
`principal_required`.

| URL | View | What it shows |
|---|---|---|
| `/dashboard/` | `index` | 4 summary cards + "Recent students" (8 newest, filterable) |
| `/dashboard/students/` | `students` | All students, search + class filter, 12 per page |
| `/dashboard/students/<id>/` | `student_detail` | One student's profile + homeroom teacher |
| `/dashboard/classes/` | `classes` | Table of the 8 classes |
| `/dashboard/teachers/` | `teachers` | Staff table |
| `/dashboard/attendance/` | `attendance` | Attendance bar per class |
| `/dashboard/settings/` | `settings_page` | Your account details |

**Search and filter** use plain GET parameters (`?q=grace&class=8A`), so
results can be bookmarked and the browser's back button works. `_filters()`
cleans them: `q` is trimmed and capped at 100 characters, and `class` is
ignored unless it's one of the real class names.

**Pagination** uses Django's `Paginator`. The Previous/Next links keep your
`q` and `class` values.

The top-bar search box always searches the Students page.

---

## 12. The student dashboard

Views in `student_portal/views.py`. `student_required` gives each view the
student's `profile` and their school's `dataset`.

| URL | View | What it shows |
|---|---|---|
| `/student/` | `index` | Cards (class, classmates count, homeroom teacher, member since), My profile, My teachers |
| `/student/class/` | `my_class` | Everyone else in the same class at the same school |

`_context()` works out:

- **homeroom**: the teacher whose `homeroom` equals the student's class;
- **classmates**: students with the same `class_name` in the same school's
  dataset, **excluding the student themselves**.

A student sees **names only** for classmates, never their status, attendance
or IDs. Students get no search, no other classes and no settings: the
student navigation (`templates/student/layout.html`) simply doesn't link to
admin pages, and the decorators would redirect them anyway.

---

## 13. Templates: how pages are assembled

Django templates use **inheritance**. A child template fills in named
`{% block %}`s of its parent:

```
base.html                      <html>, <head>, Outfit font, styles.css, Lucide, app.js
├── accounts/auth_layout.html  two-column sign-in look (green panel + card)
│   ├── accounts/register.html
│   └── accounts/login.html
├── accounts/no_role.html
└── app_layout.html            signed-in shell: sidebar, top bar, profile menu, messages
    ├── dashboard/layout.html  fills {% block nav %} with admin links + search box
    │   ├── dashboard/index.html, students.html, student_detail.html, ...
    └── student/layout.html    fills {% block nav %} with student links
        ├── student/index.html
        └── student/my_class.html
```

`app_layout.html` expects four context variables, which both apps provide:
`profile` (has `full_name`, `first_name`), `school`, `role`, `active_nav`
(to highlight the current menu item).

**Partials** are small reusable snippets pulled in with `{% include %}`:

| Partial | Used for |
|---|---|
| `accounts/field.html` | label + input with icon + error messages |
| `dashboard/_student_filters.html` | search box + class dropdown |
| `dashboard/_student_table.html` | the student table, or the "No students match" empty state |
| `dashboard/_status.html` | coloured status badge with a text label |

**Auto-escaping:** Django escapes everything printed with `{{ }}`, so a
student named `<script>` would show up as text, not run as code.

---

## 14. Front-end: CSS and JavaScript

### `static/css/styles.css`

- **Design tokens** at the top (`:root { --green-500: …; --radius: 12px; … }`).
  Change a colour once and it updates everywhere.
- Sections in order: buttons, forms, alerts, role picker, password meter,
  auth pages, app shell (sidebar/top bar), cards, tables, badges, student
  dashboard, attendance bars, then **responsive rules**:
  - ≤ 1180 px: summary cards go 2 × 2
  - ≤ 900 px: sign-in side panel hides; sidebar becomes a slide-in drawer
    (☰ button); search moves to its own row
  - ≤ 560 px: one column everywhere, tighter padding
- Status badges always show **text plus colour**, never colour alone, for
  accessibility.
- `prefers-reduced-motion` turns transitions off for people who ask their OS
  for less motion.

### `static/js/app.js` (every page)

Draws the Lucide icons (`<i data-lucide="users">` → SVG). Also handles
show/hide password buttons, the mobile sidebar (open, close on backdrop or
Esc), the profile drop-down, and applying the class filter as soon as you
change the dropdown.

### `static/js/register-role.js` (sign-up only)

Shows the fields for the selected role and hides the other role's section.

### `static/js/password-checker.js` (sign-up only)

The debounced strength checks and submit-button logic described in section 7.4.

**Progressive enhancement:** all three scripts only *improve* the page. With
JavaScript disabled, forms still submit and the server still enforces every
rule.

---

## 15. Security, end to end

| Threat | Protection | Where |
|---|---|---|
| Stolen database leaks passwords | Only PBKDF2 hashes are stored | `create_user`, Django default hasher |
| Weak passwords | passwordkelia 5/5 + Django's common/similarity checks, **on the server** | `forms.py` |
| Faking a strong score in the browser | Server re-scores; browser values ignored | `clean_password1` |
| Password leaking through the API | Response holds only score fields; `no-store`; never logged | `views.password_strength` |
| Password in error reports | `sensitive_post_parameters` / `sensitive_variables` | `views.py` |
| Hammering the strength API | 60 req/min per IP, 256-char cap | `_rate_limited` |
| Cross-site request forgery | CSRF token on every POST form and the API | `CsrfViewMiddleware` |
| Logging people out remotely | Logout is POST-only | `LogoutView` |
| Students opening admin pages | `role_required` redirects them | `roles.py` |
| Seeing another school's data | Data always built from *your* profile's school; unknown IDs → 404 | `principal_required`, `student_required` |
| Becoming admin via sign-up | Form has no staff/superuser fields; `create_user` | `forms.py` |
| Duplicate accounts | Email uniqueness check, case-insensitive | `clean_email` |
| XSS through names | Template auto-escaping | Django templates |
| Clickjacking | `X-Frame-Options: DENY` | settings |
| Production | `DEBUG=0` turns on HTTPS redirect, secure cookies, HSTS; secret key required | `settings.py` |

---

## 16. Tests

Run everything with:

```powershell
.venv\Scripts\python manage.py test
```

There are 72 tests in four files:

| File | What it proves |
|---|---|
| `accounts/tests/test_services.py` | The **real** passwordkelia returns the expected scores for known passwords; `"Aa1!"` scores 4 and is rejected; malformed package output is caught |
| `accounts/tests/test_views.py` | Sign-up for both roles; missing/invalid fields; duplicate emails; mismatched passwords; weak passwords; no privilege escalation; the API never echoes the password, needs CSRF and POST, is rate-limited; login/logout |
| `dashboard/tests/test_dashboard.py` | Search/filter/pagination; summary maths; pages need login + Administration role; no demo labels anywhere; signed-up students appear for *their* school only |
| `student_portal/tests/test_student_portal.py` | Student pages need the Student role; classmates are same school + same class only; login and `/` route by role |

Each test runs against a fresh, empty test database that Django creates and
then deletes, so your real `db.sqlite3` is never touched. The package is only
mocked in the tests that check what happens when it *fails*. Everywhere else
the real package is used.

The test run takes about 80 seconds, mostly because password hashing is
deliberately slow (that's what makes hashes hard to crack).

---

## 17. Common tasks: how to change things

**Change the password policy.** Edit `PASSWORDKELIA_MIN_SCORE` in
`config/settings.py` (or set the env var). The page text, meter and server
check all follow automatically.

**Add or rename classes.** Edit `CLASS_NAMES` in `accounts/models.py`, then
run `python manage.py makemigrations && python manage.py migrate` (the
choices are recorded in a migration).

**Add a third role (e.g. Teacher).**
1. Add the group name and a `ROLE_CHOICES` entry in `accounts/roles.py`.
2. Create the group in a new data migration (copy `0003`).
3. Add a `TeacherProfile` model if teachers need their own data.
4. Handle the new role in `RegistrationForm.clean()` and `save()`.
5. Make `home_url()` return the teacher dashboard's URL.
6. Create a new app with views decorated by `role_required(TEACHER)`.

**Add a page to the admin dashboard.** Write a view in `dashboard/views.py`
decorated with `@principal_required`, add a path in `dashboard/urls.py`, make a
template that extends `dashboard/layout.html`, and add a link in its
`{% block nav %}`.

**Replace generated data with real records.** Create models (e.g. `Teacher`,
`AttendanceRecord`). Then change `get_school_dataset()` to build `Student` and
`Teacher` objects from database queries instead of `get_dataset()`. Views and
templates don't need to change, because they only see the dataclass shapes.

**Check or change someone's role by hand.** Create a superuser
(`python manage.py createsuperuser`), open `/admin/` → Users → pick a user →
Groups.

---

## 18. Known limitations

- **Anyone can sign up as Administration**, and **anyone can join any school
  as a Student**. There's no invitation or approval step yet. For real use,
  add one: for example, administrators approve students, or students need a
  school code.
- **One administrator per school.** Supporting more would mean changing
  `PrincipalProfile.school` to a `ForeignKey` and deciding who "creates" the school.
- **Teachers, other students' attendance and the generated students are not
  stored in the database.** They're generated per school (section 10). Only
  schools, accounts and signed-up students are real database rows.
- **Settings pages are read-only.** Nobody can edit their name, class or email
  after signing up (an admin can, via `/admin/`).
- **The rate limiter uses in-memory cache**, so with several server processes
  each has its own count. Use Redis or Memcached in production.
- **Fonts and icons load from CDNs** (Google Fonts, unpkg), so the very first
  page load needs internet access.
