"""Safeguards for expensive or sensitive endpoints.

* :func:`statement_timeout` - caps the run time of database queries, so one
  large analysis cannot block the database.
* :func:`audit` - writes who exported or changed what to the audit log
  (logger ``apps.audit``, stored in :model:`api.LogEntry`).
"""

from __future__ import annotations

import logging
from contextlib import contextmanager

from django.db import connection, transaction

audit_logger = logging.getLogger("apps.audit")


@contextmanager
def statement_timeout(seconds: int):
    """Run the block in a transaction whose queries stop after ``seconds``."""
    with transaction.atomic():
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = %s", [f"{int(seconds)}s"])
        yield


def is_timeout(exc: Exception) -> bool:
    """Whether a database error was raised by the statement timeout."""
    return (
        "statement timeout" in str(exc).lower()
        or "canceling statement" in str(exc).lower()
    )


def audit(request, action: str, **details) -> None:
    """Record an action with the user, the request and details."""
    text = ", ".join(f"{k}={v}" for k, v in details.items())
    audit_logger.info(
        f"{action}: {text}",
        extra={
            "user": getattr(request, "user", None),
            "request": request,
            **{f"audit_{key}": value for key, value in details.items()},
        },
    )
