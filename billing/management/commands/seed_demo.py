import os
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction

from billing.models import Client, Invoice, InvoiceLine, Payment, Profile
from billing.services.totals import compute_totals


class Command(BaseCommand):
    help = "Create repeatable demo data for an existing Supabase account (local/dev only)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Email d’un compte déjà créé.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG or os.environ.get("ENVIRONMENT", "").lower() == "production":
            raise CommandError("seed_demo est désactivé en production.")
        email = options["email"].strip()
        profile = (
            Profile.objects.filter(supabase_user_id__isnull=False)
            .filter(models.Q(email__iexact=email) | models.Q(user__email__iexact=email))
            .select_related("user")
            .first()
        )
        if not profile:
            raise CommandError("Aucun compte KoraFacture existant ne correspond à cet email.")
        owner = profile.user
        clients = [
            (
                "Awa Traoré",
                "awa@atelier.ci",
                "+225 07 08 12 34 56",
                "Cocody, Abidjan, Côte d’Ivoire",
            ),
            ("Moussa Koné", "moussa@kone.ci", "+225 05 44 21 09 88", "Bouaké, Côte d’Ivoire"),
            ("Fatou Diallo", "fatou@studio.sn", "+221 77 123 45 67", "Plateau, Dakar, Sénégal"),
            (
                "Jean-Baptiste N’Guessan",
                "jb@conseil.ci",
                "+225 01 02 03 04 05",
                "Marcory, Abidjan, Côte d’Ivoire",
            ),
            ("Nadia Mbarga", "nadia@design.cm", "+237 6 70 12 34 56", "Bonanjo, Douala, Cameroun"),
            (
                "Ibrahim Ouédraogo",
                "ibrahim@artisan.bf",
                "+226 70 12 34 56",
                "Ouagadougou, Burkina Faso",
            ),
            ("Mariam Touré", "mariam@commerce.ml", "+223 76 12 34 56", "Hamdallaye, Bamako, Mali"),
            (
                "Koffi Yao",
                "koffi@yao.ci",
                "+225 07 88 12 34 56",
                "Yopougon, Abidjan, Côte d’Ivoire",
            ),
        ]
        client_objects = []
        for name, email, phone, address in clients:
            client, _ = Client.objects.for_owner(owner).get_or_create(
                email=email,
                defaults={"owner": owner, "name": name, "phone": phone, "address": address},
            )
            client_objects.append(client)

        today = date.today()
        if not Invoice.objects.for_owner(owner).exists():
            for index in range(20):
                issue_date = today - timedelta(days=9 * index)
                status = Invoice.Status.DRAFT if index in {3, 11, 18} else Invoice.Status.SENT
                if index in {0, 2, 4, 6, 8, 10, 12, 14, 16}:
                    status = Invoice.Status.PAID
                due_date = issue_date + timedelta(days=30)
                if status == Invoice.Status.SENT:
                    due_date = today + timedelta(days=30)
                    if index in {1, 5, 9}:
                        due_date = today - timedelta(days=2 + index)
                line_specs = [
                    {
                        "quantity": Decimal("1.00"),
                        "unit_price": 125000 + index * 8500,
                        "vat_rate": Decimal("18"),
                    },
                    {
                        "quantity": Decimal("2.50"),
                        "unit_price": 24000 + index * 1000,
                        "vat_rate": Decimal("18") if index % 3 else Decimal("0"),
                    },
                ]
                totals = compute_totals(line_specs, Decimal("18"), vat_enabled=True)
                invoice = Invoice.objects.create(
                    owner=owner,
                    client=client_objects[index % len(client_objects)],
                    number=f"DEMO-{today.year}-{index + 1:04d}",
                    issue_date=issue_date,
                    due_date=due_date,
                    status=status,
                    subtotal=totals.subtotal,
                    vat_amount=totals.vat_amount,
                    total=totals.total,
                    notes="Merci pour votre confiance.",
                    payment_terms="Paiement sous 30 jours.",
                )
                for position, spec in enumerate(line_specs):
                    InvoiceLine.objects.create(
                        invoice=invoice,
                        position=position,
                        description=(
                            "Conseil et accompagnement" if position == 0 else "Création de supports"
                        ),
                        quantity=spec["quantity"],
                        unit_price=spec["unit_price"],
                        vat_rate=spec["vat_rate"],
                        line_total=totals.line_subtotals[position],
                    )
                if status == Invoice.Status.PAID:
                    Payment.objects.create(
                        owner=owner,
                        invoice=invoice,
                        amount=invoice.total,
                        method=Payment.Method.MOBILE_MONEY,
                        paid_on=issue_date + timedelta(days=8),
                    )
                elif status == Invoice.Status.SENT and index % 5 == 0:
                    Payment.objects.create(
                        owner=owner,
                        invoice=invoice,
                        amount=invoice.total // 3,
                        method=Payment.Method.MOBILE_MONEY,
                        paid_on=issue_date + timedelta(days=8),
                    )
        self.stdout.write(
            self.style.SUCCESS("Données de démonstration prêtes : 8 clients, 20 factures.")
        )
