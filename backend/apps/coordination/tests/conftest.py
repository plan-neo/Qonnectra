"""Seed data the tests rely on.

Some test cases of the suite flush the database, which removes rows that data
migrations created (roles, role permissions, distance rules). Recreate them
before every test of this app from the data migrations themselves.
"""

import importlib
import pkgutil

import pytest
from django.apps import apps as django_apps

SEED_APPS = ("water", "sewer", "heat", "netinfo", "coordination", "analysis")


def _migration_modules(app: str):
    try:
        package = importlib.import_module(f"apps.{app}.migrations")
    except ModuleNotFoundError:
        return []
    return [
        importlib.import_module(f"apps.{app}.migrations.{info.name}")
        for info in pkgutil.iter_modules(package.__path__)
    ]


@pytest.fixture(autouse=True)
def seeded_roles_and_rules(db):
    from django.contrib.auth.models import Group
    from django.core.cache import cache

    if Group.objects.filter(name__in=["Admin", "Editor", "Viewer"]).count() < 3:
        importlib.import_module(
            "apps.api.migrations.0058_seed_permission_data"
        ).create_groups_and_permissions(django_apps, None)
    for app in SEED_APPS:
        for module in _migration_modules(app):
            for name in ("seed", "add_rules"):
                if hasattr(module, name):
                    getattr(module, name)(django_apps, None)
    cache.clear()
