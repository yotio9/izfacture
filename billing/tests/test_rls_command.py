from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command


def test_check_rls_refuses_non_postgresql_backend():
    with patch("billing.management.commands.check_rls.connection") as mocked_connection:
        mocked_connection.vendor = "sqlite"
        with pytest.raises(CommandError, match="PostgreSQL"):
            call_command("check_rls", stdout=StringIO())


def test_check_rls_reports_tables_without_rls():
    output = StringIO()
    with patch("billing.management.commands.check_rls.connection") as mocked_connection:
        mocked_connection.vendor = "postgresql"
        cursor = mocked_connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [("public_table",)]

        with pytest.raises(CommandError, match="public_table"):
            call_command("check_rls", stdout=output)


def test_check_rls_succeeds_when_all_tables_are_protected():
    output = StringIO()
    with patch("billing.management.commands.check_rls.connection") as mocked_connection:
        mocked_connection.vendor = "postgresql"
        cursor = mocked_connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []

        call_command("check_rls", stdout=output)

    assert "RLS activée" in output.getvalue()
