from django.db import migrations

FLAG = "tutor_available_final_project"


def add_flag(apps, schema_editor):
    """Create the CS2 Final Project switch, on, so it appears on the staff
    admin page (which only lists existing flags) and the helper is live."""
    FeatureFlag = apps.get_model("app", "FeatureFlag")
    FeatureFlag.objects.get_or_create(id=FLAG, defaults={"enabled": True})


def remove_flag(apps, schema_editor):
    apps.get_model("app", "FeatureFlag").objects.filter(id=FLAG).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0033_course_is_manual"),
    ]

    operations = [
        migrations.RunPython(add_flag, remove_flag),
    ]
