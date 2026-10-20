"""Create the two role groups and put existing accounts into them."""

from django.db import migrations

ADMINISTRATION = "Administration"
STUDENT = "Student"


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    PrincipalProfile = apps.get_model("accounts", "PrincipalProfile")
    StudentProfile = apps.get_model("accounts", "StudentProfile")

    admin_group, _ = Group.objects.get_or_create(name=ADMINISTRATION)
    student_group, _ = Group.objects.get_or_create(name=STUDENT)

    # Accounts created before roles existed were all principals.
    for profile in PrincipalProfile.objects.select_related("user"):
        profile.user.groups.add(admin_group)
    for profile in StudentProfile.objects.select_related("user"):
        profile.user.groups.add(student_group)


def remove_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=[ADMINISTRATION, STUDENT]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_student_profile"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(create_groups, remove_groups)]
