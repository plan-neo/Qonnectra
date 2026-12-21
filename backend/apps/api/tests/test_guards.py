"""Audit log, statement timeout and method-level permissions."""

import logging

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.db import DatabaseError, connection
from rest_framework.test import APIRequestFactory

from apps.api.guards import audit, is_timeout, statement_timeout
from apps.api.models import LogEntry, ModelPermission
from apps.api.permissions import MethodLevelPermission


class ExportView:
    """Stands in for a view whose POST only reads."""

    permission_model = "networkexportdemo"
    required_levels = {"POST": "view", "GET": "full"}


@pytest.mark.django_db
def test_method_levels_override_the_http_method():
    cache.clear()
    group = Group.objects.create(name="Demo-Viewer")
    ModelPermission.objects.create(
        group=group, model_name="networkexportdemo", access_level="view"
    )
    user = get_user_model().objects.create_user("viewer-demo", password="x")
    user.groups.add(group)
    factory = APIRequestFactory()
    permission = MethodLevelPermission()

    post = factory.post("/")
    post.user = user
    assert permission.has_permission(post, ExportView())

    get = factory.get("/")
    get.user = user
    assert not permission.has_permission(get, ExportView())


@pytest.mark.django_db(transaction=True)
def test_statement_timeout_stops_long_queries():
    with pytest.raises(DatabaseError) as excinfo:
        with statement_timeout(1):
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_sleep(3)")
    assert is_timeout(excinfo.value)


@pytest.mark.django_db
def test_audit_entries_are_stored(caplog):
    user = get_user_model().objects.create_user("auditor", password="x")
    request = APIRequestFactory().get("/export/")
    request.user = user
    with caplog.at_level(logging.INFO, logger="apps.audit"):
        audit(request, "Export", project=7, name="Test")
    entry = LogEntry.objects.filter(logger_name="apps.audit").latest("timestamp")
    assert entry.message == "Export: project=7, name=Test"
    assert entry.user == user
