from django.db.models import BigIntegerField, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from billing.models import Client, Invoice, Payment


def clients_with_balances(owner):
    billed = (
        Invoice.objects.for_owner(owner)
        .filter(status__in=[Invoice.Status.SENT, Invoice.Status.PAID])
        .filter(client_id=OuterRef("pk"))
        .values("client_id")
        .annotate(amount=Sum("total"))
        .values("amount")[:1]
    )
    received = (
        Payment.objects.for_owner(owner)
        .filter(invoice__client_id=OuterRef("pk"))
        .values("invoice__client_id")
        .annotate(amount=Sum("amount"))
        .values("amount")[:1]
    )
    clients = (
        Client.objects.for_owner(owner)
        .filter(archived=False)
        .annotate(
            total_billed=Coalesce(Subquery(billed, output_field=BigIntegerField()), Value(0)),
            total_received=Coalesce(Subquery(received, output_field=BigIntegerField()), Value(0)),
        )
    )
    return clients.annotate(balance_due=F("total_billed") - F("total_received"))
