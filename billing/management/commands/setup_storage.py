from django.core.management.base import BaseCommand, CommandError

from billing.services.logo_storage import LogoStorageError, SupabaseLogoStorage


class Command(BaseCommand):
    help = "Crée ou met à jour le bucket public logos dans Supabase Storage."

    def handle(self, *args, **options):
        try:
            result = SupabaseLogoStorage().setup_bucket()
        except LogoStorageError as error:
            raise CommandError(str(error)) from error
        if result == "created":
            self.stdout.write(self.style.SUCCESS("Bucket logos créé et configuré."))
        else:
            self.stdout.write(self.style.SUCCESS("Bucket logos vérifié et configuré."))
