"""Access levels for the network analyses.

``networkanalysis`` is no table but names the analyses of the water, sewer
and heat networks.

Only rows that do not exist yet are created, so levels an administrator set
by hand are kept. Roles that were deleted are skipped.
"""

from django.db import migrations

DATA_MODELS = []
EDIT_LEVELS = {"Admin": "full", "Editor": "edit", "Viewer": "view"}
READ_MODELS = {"networkanalysis": {"Admin": "full", "Editor": "view", "Viewer": "view"}}


def seed(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    ModelPermission = apps.get_model("api", "ModelPermission")
    for group in Group.objects.filter(name__in=EDIT_LEVELS):
        for model_name in DATA_MODELS:
            ModelPermission.objects.get_or_create(
                group=group,
                model_name=model_name,
                defaults={"access_level": EDIT_LEVELS[group.name]},
            )
        for model_name, levels in READ_MODELS.items():
            ModelPermission.objects.get_or_create(
                group=group,
                model_name=model_name,
                defaults={"access_level": levels[group.name]},
            )


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0078_seed_missing_model_permissions"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
