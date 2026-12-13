from django.core.management.base import BaseCommand, CommandError
from django.db import connection


class Command(BaseCommand):
    help = "Vérifie que toutes les tables du schéma public ont la RLS activée."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError("check_rls nécessite une connexion PostgreSQL.")

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT relation.relname
                FROM pg_class AS relation
                JOIN pg_namespace AS schema ON schema.oid = relation.relnamespace
                WHERE schema.nspname = 'public'
                  AND relation.relkind IN ('r', 'p')
                  AND NOT relation.relrowsecurity
                ORDER BY relation.relname
                """
            )
            unprotected = [row[0] for row in cursor.fetchall()]

        if unprotected:
            names = ", ".join(unprotected)
            raise CommandError(f"RLS désactivée sur ces tables de public : {names}")

        self.stdout.write(self.style.SUCCESS("Toutes les tables de public ont la RLS activée."))
