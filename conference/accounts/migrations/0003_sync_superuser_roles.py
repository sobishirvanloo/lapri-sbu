from django.db import migrations


def forwards(apps, schema_editor):
    """Give pre-existing Django superusers the explicit ``superadmin`` role.

    Accounts created with ``createsuperuser`` before the role field existed
    still carry the default ``student`` role. Without this they would be
    demoted the first time their record is saved through the admin.
    """
    User = apps.get_model("accounts", "User")
    User.objects.filter(is_superuser=True).exclude(role="superadmin").update(
        role="superadmin", is_staff=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_alter_user_managers"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
