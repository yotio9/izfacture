from django.db import migrations

DJANGO_PUBLIC_TABLES = [
    "auth_group",
    "auth_group_permissions",
    "auth_permission",
    "auth_user",
    "auth_user_groups",
    "auth_user_user_permissions",
    "billing_client",
    "billing_invoice",
    "billing_invoicecounter",
    "billing_invoiceline",
    "billing_payment",
    "billing_profile",
    "django_admin_log",
    "django_content_type",
    "django_migrations",
    "django_session",
]


class PostgreSQLRunSQL(migrations.RunSQL):
    """Run PostgreSQL-specific SQL while keeping local SQLite migrations usable."""

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == "postgresql":
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == "postgresql":
            super().database_backwards(app_label, schema_editor, from_state, to_state)


FORWARD_SQL = """
DO $$
DECLARE table_name text;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'auth_group', 'auth_group_permissions', 'auth_permission', 'auth_user',
        'auth_user_groups', 'auth_user_user_permissions', 'billing_client',
        'billing_invoice', 'billing_invoicecounter', 'billing_invoiceline',
        'billing_payment', 'billing_profile', 'django_admin_log',
        'django_content_type', 'django_migrations', 'django_session'
    ] LOOP
        IF to_regclass(format('public.%I', table_name)) IS NOT NULL THEN
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', table_name);
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE public.%I FROM anon', table_name);
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE public.%I FROM authenticated', table_name);
            END IF;
        END IF;
    END LOOP;
END $$;
"""

REVERSE_SQL = """
DO $$
DECLARE table_name text;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'auth_group', 'auth_group_permissions', 'auth_permission', 'auth_user',
        'auth_user_groups', 'auth_user_user_permissions', 'billing_client',
        'billing_invoice', 'billing_invoicecounter', 'billing_invoiceline',
        'billing_payment', 'billing_profile', 'django_admin_log',
        'django_content_type', 'django_migrations', 'django_session'
    ] LOOP
        IF to_regclass(format('public.%I', table_name)) IS NOT NULL THEN
            EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY', table_name);
        END IF;
    END LOOP;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [
        (
            "billing",
            "0002_remove_invoicecounter_unique_invoice_counter_per_owner_year_prefix_and_more",
        )
    ]

    operations = [PostgreSQLRunSQL(FORWARD_SQL, REVERSE_SQL)]
