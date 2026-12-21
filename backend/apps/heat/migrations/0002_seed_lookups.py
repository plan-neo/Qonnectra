"""Default lookup values for the district heating network."""

from django.db import migrations

PIPE_SYSTEMS = [
    "KMR (Kunststoffmantelrohr, Stahl)",
    "KMR Doppelrohr",
    "PMR (flexibles Kunststoffmediumrohr)",
    "Stahlmantelrohr",
    "Kanalverlegung (Betonkanal)",
]
FITTING_TYPES = [
    ("Absperrarmatur", True),
    ("Hausanschlussarmatur", True),
    ("Entleerung", False),
    ("Entlüftung", False),
    ("Kompensator", False),
    ("Festpunkt", False),
    ("Leckmeldestelle", False),
]
STRUCTURE_TYPES = [
    ("Heizwerk", True),
    ("BHKW", True),
    ("Übergabestation Fernwärme", True),
    ("Wärmespeicher", False),
    ("Pumpstation", False),
    ("Druckhaltung", False),
    ("Schacht", False),
]


def seed(apps, schema_editor):
    """Insert the defaults unless they exist."""
    system = apps.get_model("heat", "HeatPipeSystem")
    fitting = apps.get_model("heat", "HeatFittingType")
    structure = apps.get_model("heat", "HeatStructureType")
    for name in PIPE_SYSTEMS:
        system.objects.get_or_create(pipe_system=name)
    for name, is_valve in FITTING_TYPES:
        fitting.objects.get_or_create(
            fitting_type=name, defaults={"is_valve": is_valve}
        )
    for name, is_source in STRUCTURE_TYPES:
        structure.objects.get_or_create(
            structure_type=name, defaults={"is_source": is_source}
        )


class Migration(migrations.Migration):
    dependencies = [("heat", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
