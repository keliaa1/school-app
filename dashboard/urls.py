from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("students/", views.students, name="students"),
    path("students/<str:student_id>/", views.student_detail, name="student_detail"),
    path("classes/", views.classes, name="classes"),
    path("teachers/", views.teachers, name="teachers"),
    path("attendance/", views.attendance, name="attendance"),
    path("settings/", views.settings_page, name="settings"),
]
