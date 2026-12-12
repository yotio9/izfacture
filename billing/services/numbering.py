from django.db import transaction

from billing.models import InvoiceCounter


@transaction.atomic
def next_invoice_number(owner, year, prefix="FAC"):
    """Increment a per-owner/year counter; call inside the invoice creation transaction."""
    counter, _ = InvoiceCounter.objects.for_owner(owner).get_or_create(
        year=year,
        prefix=prefix,
        defaults={"owner": owner, "last_number": 0},
    )
    counter = InvoiceCounter.objects.for_owner(owner).select_for_update().get(pk=counter.pk)
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return f"{prefix}-{year}-{counter.last_number:04d}"
