"""Default lookup values for the sewer network."""

from django.db import migrations

MATERIALS = [
    "Steinzeug (STZ)",
    "Beton (B)",
    "Stahlbeton (STB)",
    "PVC-U",
    "PE-HD",
    "PP",
    "GFK",
    "Gusseisen (GGG)",
    "Mauerwerk",
]
STRUCTURE_TYPES = [
    ("Pumpwerk", False),
    ("Regenüberlaufbecken", False),
    ("Regenrückhaltebecken", False),
    ("Regenüberlauf", False),
    ("Stauraumkanal", False),
    ("Kläranlage", True),
    ("Auslaufbauwerk", True),
]


def seed(apps, schema_editor):
    """Insert the defaults unless they exist."""
    material = apps.get_model("sewer", "SewerMaterial")
    structure = apps.get_model("sewer", "SewerStructureType")
    for name in MATERIALS:
        material.objects.get_or_create(material=name)
    for name, is_outlet in STRUCTURE_TYPES:
        structure.objects.get_or_create(
            structure_type=name, defaults={"is_outlet": is_outlet}
        )


class Migration(migrations.Migration):
    dependencies = [("sewer", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
