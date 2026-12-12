from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from billing.models import Client, Invoice, InvoiceCounter, InvoiceLine, Payment, Profile


@pytest.fixture
def owner(db):
    return get_user_model().objects.create_user(username="owner")


@pytest.fixture
def client(owner):
    return Client.objects.create(owner=owner, name="Awa Traoré", email="awa@example.ci")


def test_models_use_integer_amounts_and_decimal_quantities(owner, client):
    invoice = Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0001",
        issue_date=date(2026, 1, 1),
        due_date=date(2026, 1, 31),
    )
    line = InvoiceLine.objects.create(
        invoice=invoice, description="Conseil", quantity="1.25", unit_price=10000
    )
    line.refresh_from_db()
    payment = Payment.objects.create(
        owner=owner, invoice=invoice, amount=1000, paid_on=date(2026, 1, 2)
    )
    counter = InvoiceCounter.objects.create(owner=owner, year=2026, prefix="FAC")
    assert isinstance(invoice.total, int)
    assert line.quantity.as_tuple().exponent == -2
    assert isinstance(payment.amount, int)
    assert counter.last_number == 0


def test_owned_queryset_filters_by_owner(owner, client):
    other = get_user_model().objects.create_user(username="other")
    Client.objects.create(owner=other, name="Autre client")
    assert list(Client.objects.for_owner(owner)) == [client]


def test_invoice_number_unique_per_owner(owner, client):
    Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0001",
        issue_date=date.today(),
        due_date=date.today(),
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.create(
            owner=owner,
            client=client,
            number="FAC-2026-0001",
            issue_date=date.today(),
            due_date=date.today(),
        )


def test_client_with_invoice_is_protected(owner, client):
    Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0001",
        issue_date=date.today(),
        due_date=date.today(),
    )
    with pytest.raises(ProtectedError):
        client.delete()


def test_profile_defaults(owner):
    profile = Profile.objects.create(user=owner)
    assert profile.default_vat_rate == 18
    assert profile.invoice_prefix == "FAC"
    assert profile.default_payment_terms_days == 30
    assert profile.currency == "XOF"
