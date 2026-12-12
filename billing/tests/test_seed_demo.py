from datetime import date

import pytest
from django.core.management import call_command

from billing.models import Client, Invoice, Payment


@pytest.mark.django_db
def test_seed_demo_is_idempotent_and_creates_realistic_data():
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)

    assert Client.objects.count() == 8
    assert Invoice.objects.count() == 20
    assert Payment.objects.count() >= 3
    assert Invoice.objects.filter(status=Invoice.Status.DRAFT).exists()
    assert Invoice.objects.filter(status=Invoice.Status.PAID).exists()
    assert (
        Invoice.objects.filter(status=Invoice.Status.SENT, due_date__lt=date.today()).count() == 3
    )
