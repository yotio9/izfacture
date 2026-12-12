from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from billing.models import Invoice, Payment
from billing.services.status import InvalidInvoiceTransition, transition_invoice


@transaction.atomic
def record_payment(owner, invoice, amount, method=Payment.Method.CASH, reference="", paid_on=None):
    locked_invoice = Invoice.objects.for_owner(owner).select_for_update().get(pk=invoice.pk)
    if locked_invoice.status != Invoice.Status.SENT:
        raise InvalidInvoiceTransition(
            "Un paiement ne peut être enregistré que sur une facture envoyée."
        )
    if amount <= 0:
        raise ValueError("Le montant du paiement doit être supérieur à zéro.")
    payment = Payment.objects.for_owner(owner).create(
        owner=owner,
        invoice=locked_invoice,
        amount=amount,
        method=method,
        reference=reference,
        paid_on=paid_on or timezone.localdate(),
    )
    paid_total = (
        Payment.objects.for_owner(owner)
        .filter(invoice=locked_invoice)
        .aggregate(total=Sum("amount"))["total"]
        or 0
    )
    if paid_total >= locked_invoice.total:
        transition_invoice(locked_invoice, Invoice.Status.PAID)
    return payment
