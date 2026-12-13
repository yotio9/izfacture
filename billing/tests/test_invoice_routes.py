from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from billing.models import Client, Invoice, InvoiceLine, Payment, Profile
from billing.tests.auth_helpers import authenticated_client


@pytest.fixture
def demo_invoice_context(db):
    owner, _ = get_user_model().objects.get_or_create(username="demo")
    profile, _ = Profile.objects.get_or_create(user=owner)
    profile.email = "studio@example.ci"
    profile.company_name = "Kora Studio"
    profile.save()
    client = Client.objects.create(
        owner=owner,
        name="Atelier Awa",
        email="awa@example.ci",
        phone="+225 07 08 12 34 56",
        address="Cocody, Abidjan",
    )
    invoice = Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0010",
        issue_date=date.today() - timedelta(days=10),
        due_date=date.today() - timedelta(days=2),
        status=Invoice.Status.SENT,
        subtotal=100000,
        vat_amount=18000,
        total=118000,
    )
    InvoiceLine.objects.create(
        invoice=invoice,
        description="Identité visuelle",
        quantity="1.00",
        unit_price=100000,
        line_total=100000,
    )
    return owner, profile, client, invoice


@pytest.fixture
def web_client(db):
    return authenticated_client()


@pytest.mark.django_db
def test_dashboard_reads_real_owner_scoped_metrics(web_client, demo_invoice_context):
    _, _, _, invoice = demo_invoice_context
    Payment.objects.create(
        owner=invoice.owner,
        invoice=invoice,
        amount=18000,
        paid_on=date.today(),
    )
    response = web_client.get(reverse("dashboard"))
    assert response.status_code == 200
    assert response.context["overdue_count"] == 1
    assert response.context["overdue_total"] == 100000
    assert response.context["monthly_collected"] == 18000
    assert len(response.context["collections_chart"]) == 6


@pytest.mark.django_db
def test_invoice_list_filters_searches_and_paginates(web_client, demo_invoice_context):
    owner, _, client, _ = demo_invoice_context
    for index in range(24):
        Invoice.objects.create(
            owner=owner,
            client=client,
            number=f"FAC-2026-{index + 20:04d}",
            issue_date=date.today() - timedelta(days=index),
            due_date=date.today() + timedelta(days=30),
            status=Invoice.Status.PAID if index % 2 else Invoice.Status.SENT,
            total=1000,
        )
    response = web_client.get(reverse("invoices"), {"statut": "sent", "q": "Atelier"})
    assert response.status_code == 200
    assert response.context["pagination"].paginator.count == 13
    assert len(response.context["invoices"]) == 13
    response = web_client.get(reverse("invoices"), {"q": "0010"})
    assert response.context["pagination"].paginator.count == 1


@pytest.mark.django_db
def test_htmx_invoice_filter_returns_shareable_results_partial(web_client, demo_invoice_context):
    response = web_client.get(
        reverse("invoices"),
        {"statut": "overdue"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert b'id="invoiceResults"' in response.content
    assert b"FAC-2026-0010" in response.content
    assert b"<html" not in response.content.lower()


@pytest.mark.django_db
def test_invoice_detail_is_private_and_shows_lines(web_client, demo_invoice_context):
    owner, _, _, invoice = demo_invoice_context
    response = web_client.get(reverse("invoice_detail", args=[invoice.pk]))
    assert response.status_code == 200
    assert b"Identit" in response.content
    foreign = get_user_model().objects.create_user(username="foreign-invoice-owner")
    other_client = Client.objects.create(owner=foreign, name="Secret")
    private_invoice = Invoice.objects.create(
        owner=foreign,
        client=other_client,
        number="FOREIGN-1",
        issue_date=date.today(),
        due_date=date.today(),
    )
    assert web_client.get(reverse("invoice_detail", args=[private_invoice.pk])).status_code == 404


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_send_invoice_attaches_pdf_and_changes_status(web_client, demo_invoice_context):
    _, _, _, invoice = demo_invoice_context
    invoice.status = Invoice.Status.DRAFT
    invoice.save(update_fields=["status"])
    response = web_client.post(reverse("invoice_send", args=[invoice.pk]))
    invoice.refresh_from_db()
    assert response.status_code == 302
    assert invoice.status == Invoice.Status.SENT
    assert len(mail.outbox) == 1
    assert mail.outbox[0].attachments[0][0] == f"{invoice.number}.pdf"
    assert mail.outbox[0].attachments[0][2] == "application/pdf"


@pytest.mark.django_db
def test_payment_route_accepts_partial_payment_and_returns_remaining_balance(
    web_client, demo_invoice_context
):
    owner, _, _, invoice = demo_invoice_context
    response = web_client.post(
        reverse("invoice_pay", args=[invoice.pk]),
        {
            "amount": "50000",
            "method": Payment.Method.BANK,
            "reference": "TX-01",
            "paid_on": date.today().isoformat(),
        },
    )
    invoice.refresh_from_db()
    assert response.status_code == 302
    assert invoice.status == Invoice.Status.SENT
    assert invoice.balance_due == 68000
    assert Payment.objects.for_owner(owner).filter(invoice=invoice).count() == 1


@pytest.mark.django_db
def test_duplicate_creates_new_draft_with_copy_of_lines(web_client, demo_invoice_context):
    _, _, _, invoice = demo_invoice_context
    response = web_client.post(reverse("invoice_duplicate", args=[invoice.pk]))
    duplicate = Invoice.objects.exclude(pk=invoice.pk).get()
    assert response.status_code == 302
    assert duplicate.status == Invoice.Status.DRAFT
    assert duplicate.client == invoice.client
    assert duplicate.issue_date == date.today()
    assert duplicate.lines.count() == 1
    assert duplicate.total == invoice.total


@pytest.mark.django_db
def test_cancel_and_pdf_routes(web_client, demo_invoice_context):
    _, _, _, invoice = demo_invoice_context
    cancel_response = web_client.post(reverse("invoice_cancel", args=[invoice.pk]))
    invoice.refresh_from_db()
    assert cancel_response.status_code == 302
    assert invoice.status == Invoice.Status.CANCELLED
    pdf = web_client.get(reverse("invoice_pdf", args=[invoice.pk]))
    assert pdf.status_code == 200
    assert pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
