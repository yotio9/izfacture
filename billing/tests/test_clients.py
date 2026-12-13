from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from billing.models import Client, Invoice, Payment
from billing.tests.auth_helpers import authenticated_client


@pytest.fixture
def demo_owner(db):
    user, _ = get_user_model().objects.get_or_create(username="demo")
    return user


@pytest.fixture
def web_client(db):
    return authenticated_client()


@pytest.mark.django_db
def test_create_client_assigns_demo_owner(web_client, demo_owner):
    response = web_client.post(
        reverse("client_create"),
        {"name": "Atelier Awa", "email": "awa@atelier.ci", "phone": "+225 07 00 00 00 00"},
    )
    client = Client.objects.get(email="awa@atelier.ci")
    assert response.status_code == 302
    assert client.owner == demo_owner
    assert client.archived is False


@pytest.mark.django_db
def test_client_list_searches_and_aggregates_without_cross_owner_leak(web_client, demo_owner):
    awa = Client.objects.create(owner=demo_owner, name="Atelier Awa", email="awa@atelier.ci")
    other = get_user_model().objects.create_user(username="other-client-owner")
    Client.objects.create(owner=other, name="Atelier Awa secret", email="secret@example.ci")
    invoice = Invoice.objects.create(
        owner=demo_owner,
        client=awa,
        number="FAC-2026-0099",
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 31),
        status=Invoice.Status.SENT,
        subtotal=1000,
        total=1180,
        vat_amount=180,
    )
    Payment.objects.create(
        owner=demo_owner,
        invoice=invoice,
        amount=480,
        paid_on=date(2026, 12, 2),
    )

    response = web_client.get(reverse("clients"), {"q": "Awa"})
    clients = response.context["clients"]
    assert response.status_code == 200
    assert len(clients) == 1
    assert clients[0].total_billed == 1180
    assert clients[0].balance_due == 700
    assert "secret@example.ci" not in response.content.decode()


@pytest.mark.django_db
def test_client_detail_is_owner_scoped(web_client, demo_owner):
    other = get_user_model().objects.create_user(username="foreign-owner")
    client = Client.objects.create(owner=other, name="Private Client")
    response = web_client.get(reverse("client_detail", args=[client.pk]))
    assert response.status_code == 404


@pytest.mark.django_db
def test_client_can_be_edited_and_archived_without_deletion(web_client, demo_owner):
    client = Client.objects.create(owner=demo_owner, name="Before")
    response = web_client.post(reverse("client_edit", args=[client.pk]), {"name": "After"})
    client.refresh_from_db()
    assert response.status_code == 302
    assert client.name == "After"

    response = web_client.post(reverse("client_archive", args=[client.pk]))
    client.refresh_from_db()
    assert response.status_code == 302
    assert client.archived is True
    assert Client.objects.filter(pk=client.pk).exists()
