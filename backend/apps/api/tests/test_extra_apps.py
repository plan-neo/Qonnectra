"""Optional plugin apps from QONNECTRA_EXTRA_APPS / QONNECTRA_PLUGIN_PATHS."""

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]


def _installed_apps(env_extra: dict) -> str:
    env = {**os.environ, **env_extra}
    code = (
        "import django, os; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings');"
        "from django.conf import settings; print(','.join(settings.INSTALLED_APPS))"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_extra_apps_are_appended(tmp_path):
    plugin = tmp_path / "demo_plugin"
    plugin.mkdir()
    (plugin / "__init__.py").write_text("")
    apps = _installed_apps(
        {
            "QONNECTRA_PLUGIN_PATHS": str(tmp_path),
            "QONNECTRA_EXTRA_APPS": "demo_plugin, ",
        }
    )
    assert apps.strip().split(",")[-1] == "demo_plugin"


def test_no_extra_apps_by_default():
    apps = _installed_apps({"QONNECTRA_EXTRA_APPS": ""})
    assert "demo_plugin" not in apps
