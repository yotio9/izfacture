from datetime import date

from django.utils import timezone

from billing.models import Invoice


class InvalidInvoiceTransition(ValueError):
    pass


class InvoiceNotEditable(ValueError):
    pass


ALLOWED_TRANSITIONS = {
    Invoice.Status.DRAFT: {Invoice.Status.SENT, Invoice.Status.CANCELLED},
    Invoice.Status.SENT: {Invoice.Status.PAID, Invoice.Status.CANCELLED},
    Invoice.Status.PAID: set(),
    Invoice.Status.CANCELLED: set(),
}


def transition_invoice(invoice, target_status):
    if target_status not in ALLOWED_TRANSITIONS.get(invoice.status, set()):
        raise InvalidInvoiceTransition(f"Transition interdite : {invoice.status} → {target_status}")
    invoice.status = target_status
    if target_status == Invoice.Status.SENT:
        invoice.sent_at = timezone.now()
        invoice.save(update_fields=["status", "sent_at"])
    elif target_status == Invoice.Status.PAID:
        invoice.paid_at = timezone.now()
        invoice.save(update_fields=["status", "paid_at"])
    else:
        invoice.save(update_fields=["status"])
    return invoice


def is_overdue(invoice, today: date):
    return invoice.status == Invoice.Status.SENT and invoice.due_date < today


def ensure_editable(invoice):
    if invoice.pk and invoice.status != Invoice.Status.DRAFT:
        raise InvoiceNotEditable("Seules les factures brouillon peuvent être modifiées.")
