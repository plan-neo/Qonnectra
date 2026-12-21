"""Default lookup values for the water network."""

from django.db import migrations

MATERIALS = [
    "PE-HD",
    "PE-Xa",
    "PVC-U",
    "GGG (duktiler Guss)",
    "GG (Grauguss)",
    "Stahl",
    "AZ (Asbestzement)",
]
FITTING_TYPES = [
    ("Schieber", True),
    ("Absperrklappe", True),
    ("Hausanschlussschieber", True),
    ("Hydrant Unterflur", False),
    ("Hydrant Überflur", False),
    ("Be-/Entlüftung", False),
    ("Entleerung", False),
    ("Druckminderventil", False),
]
STRUCTURE_TYPES = [
    ("Schacht", False),
    ("Pumpwerk", True),
    ("Hochbehälter", True),
    ("Druckminderstation", False),
    ("Wasserwerk", True),
]


def seed(apps, schema_editor):
    """Insert the defaults unless they exist."""
    material = apps.get_model("water", "WaterPipeMaterial")
    fitting = apps.get_model("water", "WaterFittingType")
    structure = apps.get_model("water", "WaterStructureType")
    for name in MATERIALS:
        material.objects.get_or_create(material=name)
    for name, is_valve in FITTING_TYPES:
        fitting.objects.get_or_create(
            fitting_type=name, defaults={"is_valve": is_valve}
        )
    for name, is_source in STRUCTURE_TYPES:
        structure.objects.get_or_create(
            structure_type=name, defaults={"is_source": is_source}
        )


class Migration(migrations.Migration):
    dependencies = [("water", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
