from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from billing.models import Client, Invoice, InvoiceLine, Profile
from billing.tests.auth_helpers import authenticated_client


@pytest.fixture
def invoice_context(db):
    owner, _ = get_user_model().objects.get_or_create(username="demo")
    Profile.objects.get_or_create(user=owner)
    client = Client.objects.create(owner=owner, name="Atelier Awa", email="awa@example.ci")
    return owner, client


@pytest.fixture
def web_client(db):
    return authenticated_client()


def invoice_form_data(client_id, **changes):
    data = {
        "client": str(client_id),
        "issue_date": "2026-12-12",
        "due_date": "2027-01-11",
        "vat_enabled": "on",
        "vat_rate": "18",
        "notes": "Merci.",
        "payment_terms": "Paiement sous 30 jours.",
        "lines-TOTAL_FORMS": "1",
        "lines-INITIAL_FORMS": "0",
        "lines-MIN_NUM_FORMS": "1",
        "lines-MAX_NUM_FORMS": "1000",
        "lines-0-description": "Conseil",
        "lines-0-quantity": "1.25",
        "lines-0-unit_price": "10000",
        "subtotal": "1",
        "total": "1",
        "vat_amount": "0",
    }
    data.update(changes)
    return data


@pytest.mark.django_db
def test_invoice_create_uses_server_totals_and_ignores_browser_totals(web_client, invoice_context):
    _, client = invoice_context
    response = web_client.post(reverse("new_invoice"), invoice_form_data(client.pk))
    invoice = Invoice.objects.get()
    line = InvoiceLine.objects.get(invoice=invoice)
    assert response.status_code == 302
    assert invoice.number == "FAC-2026-0001"
    assert invoice.subtotal == 12500
    assert invoice.vat_amount == 2250
    assert invoice.total == 14750
    assert line.line_total == 12500


@pytest.mark.django_db
def test_invoice_create_can_send_and_sets_timestamp(web_client, invoice_context):
    _, client = invoice_context
    data = invoice_form_data(client.pk, action="send")
    response = web_client.post(reverse("new_invoice"), data)
    invoice = Invoice.objects.get()
    assert response.status_code == 302
    assert invoice.status == Invoice.Status.SENT
    assert invoice.sent_at is not None


@pytest.mark.django_db
def test_invalid_form_keeps_values_and_does_not_create_invoice(web_client, invoice_context):
    _, client = invoice_context
    data = invoice_form_data(client.pk, **{"lines-0-quantity": "0"})
    response = web_client.post(reverse("new_invoice"), data)
    assert response.status_code == 200
    assert Invoice.objects.count() == 0
    assert b"quantity" in response.content or b"quantit" in response.content


@pytest.mark.django_db
def test_htmx_line_endpoint_returns_indexed_fragment(web_client, invoice_context):
    response = web_client.get(reverse("htmx_invoice_line"), {"lines-TOTAL_FORMS": "3"})
    assert response.status_code == 200
    assert b'name="lines-3-description"' in response.content
    assert b'name="lines-3-unit_price"' in response.content


@pytest.mark.django_db
def test_quick_client_htmx_endpoint_adds_owner_scoped_option(web_client, invoice_context):
    owner, _ = invoice_context
    response = web_client.post(
        reverse("htmx_quick_client"),
        {"name": "Client rapide", "email": "rapide@example.ci"},
    )
    client = Client.objects.get(email="rapide@example.ci")
    assert client.owner == owner
    assert response["HX-Trigger"].startswith('{"client-added"')


@pytest.mark.django_db
def test_invoice_edit_is_restricted_to_drafts(web_client, invoice_context):
    owner, client = invoice_context
    invoice = Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0042",
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 31),
        status=Invoice.Status.SENT,
    )
    assert web_client.get(reverse("invoice_edit", args=[invoice.pk])).status_code == 404
