"""Make the audit table append-only inside the database."""

from django.db import migrations

FORWARD = """
CREATE FUNCTION audit_reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_auditlog is append-only';
END $$;

CREATE TRIGGER audit_no_update_delete BEFORE UPDATE OR DELETE ON audit_auditlog
    FOR EACH ROW EXECUTE FUNCTION audit_reject_change();

CREATE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit_auditlog
    FOR EACH STATEMENT EXECUTE FUNCTION audit_reject_change();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'filmshield_app') THEN
        REVOKE UPDATE, DELETE, TRUNCATE ON audit_auditlog FROM filmshield_app;
    END IF;
END $$;
"""

REVERSE = """
DROP TRIGGER audit_no_update_delete ON audit_auditlog;
DROP TRIGGER audit_no_truncate ON audit_auditlog;
DROP FUNCTION audit_reject_change();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
