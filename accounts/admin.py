from django.contrib import admin

from .models import PrincipalProfile, School, StudentProfile


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")


@admin.register(PrincipalProfile)
class PrincipalProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "school", "user")


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "school", "class_name", "user", "created_at")
    list_filter = ("school", "class_name")
