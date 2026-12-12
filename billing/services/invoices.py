from django.db import transaction

from billing.models import InvoiceLine
from billing.services.status import ensure_editable
from billing.services.totals import compute_totals


@transaction.atomic
def save_draft(invoice, lines, vat_rate=None, vat_enabled=None):
    ensure_editable(invoice)
    if vat_rate is not None:
        invoice.vat_rate = vat_rate
    if vat_enabled is not None:
        invoice.vat_enabled = vat_enabled
    totals = compute_totals(lines, invoice.vat_rate, invoice.vat_enabled)
    invoice.subtotal = totals.subtotal
    invoice.vat_amount = totals.vat_amount
    invoice.total = totals.total
    invoice.save()
    invoice.lines.all().delete()
    for position, (line, amount) in enumerate(zip(lines, totals.line_subtotals, strict=True)):
        InvoiceLine.objects.create(
            invoice=invoice,
            position=position,
            description=line["description"],
            quantity=line["quantity"],
            unit_price=line["unit_price"],
            vat_rate=line.get("vat_rate"),
            line_total=amount,
        )
    return invoice
