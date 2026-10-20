from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("accounts.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("student/", include("student_portal.urls")),
    path("admin/", admin.site.urls),
]
