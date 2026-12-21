"""Guide values for the minimum horizontal distances between utilities.

These are common planning guide values (parallel routing, horizontal clear
distance) and can be changed in the collision check at any time; they do not
replace the applicable rules (DVGW, DWA, AGFW, network operator).
"""

from django.db import migrations

RULES = [
    ("water", "sewer", 1.0, "Trinkwasser parallel zu Abwasser"),
    ("water", "heat", 1.0, "Trinkwasser parallel zu Fernwärme (Erwärmung)"),
    ("water", "fiber", 0.4, "Trinkwasser parallel zu Glasfaser"),
    ("sewer", "heat", 0.5, "Abwasser parallel zu Fernwärme"),
    ("sewer", "fiber", 0.3, "Abwasser parallel zu Glasfaser"),
    ("heat", "fiber", 0.3, "Fernwärme parallel zu Glasfaser (Wärmeeinfluss)"),
]


def add_rules(apps, schema_editor):
    rule = apps.get_model("coordination", "DistanceRule")
    for a, b, distance, note in RULES:
        rule.objects.get_or_create(
            utility_a=a,
            utility_b=b,
            defaults={"min_distance": distance, "note": note},
        )


class Migration(migrations.Migration):
    dependencies = [("coordination", "0001_initial")]

    operations = [migrations.RunPython(add_rules, migrations.RunPython.noop)]
