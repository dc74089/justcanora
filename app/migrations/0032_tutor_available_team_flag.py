from django.db import migrations

FLAG = "tutor_available_team"


def add_flag(apps, schema_editor):
    """Create the robotics-team tutor switch, on, so it appears on the staff
    admin page (which only lists existing flags) and the FTC mentor is live."""
    FeatureFlag = apps.get_model("app", "FeatureFlag")
    FeatureFlag.objects.get_or_create(id=FLAG, defaults={"enabled": True})


def remove_flag(apps, schema_editor):
    apps.get_model("app", "FeatureFlag").objects.filter(id=FLAG).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0031_musicsuggestion_ai_claims_appropriate_and_more"),
    ]

    operations = [
        migrations.RunPython(add_flag, remove_flag),
    ]
