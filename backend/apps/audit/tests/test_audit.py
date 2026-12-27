import pytest
from django.db import DatabaseError, connection, transaction

from apps.audit.models import AuditLog
from apps.audit.services import record, verify_chain

pytestmark = pytest.mark.django_db


def test_chain_links_rows_and_verifies():
    first = record("test.one", ip="10.0.0.1", metadata={"n": 1})
    second = record("test.two", ip="2001:db8::1")
    assert second.previous_hash == first.entry_hash
    assert verify_chain() is None


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_auditlog SET action = 'x'",
        "DELETE FROM audit_auditlog",
        "TRUNCATE audit_auditlog",
    ],
)
def test_database_rejects_changes(sql):
    record("test.one")
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql)
    assert AuditLog.objects.get().action == "test.one"


def test_tampering_by_a_privileged_user_is_detected():
    first = record("test.one")
    record("test.two")
    with connection.cursor() as cursor:
        # Simulates someone with owner rights switching the protection off.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER USER")
        cursor.execute("UPDATE audit_auditlog SET action = 'forged' WHERE id = %s", [first.id])
    assert verify_chain() == first.id
