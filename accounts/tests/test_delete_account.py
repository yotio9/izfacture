import uuid

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts import supabase_auth
from billing.models import Client, Invoice, InvoiceCounter, InvoiceLine, Payment, Profile
from billing.tests.auth_helpers import authenticated_client


@pytest.fixture
def account_with_data(db):
    owner = get_user_model().objects.create_user(
        username="account-owner", email="owner@example.test"
    )
    profile = Profile.objects.create(
        user=owner,
        email=owner.email,
        supabase_user_id=uuid.uuid4(),
        company_name="Atelier Awa",
    )
    client = Client.objects.create(owner=owner, name="Client test")
    invoice = Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0001",
        issue_date="2026-12-01",
        due_date="2026-12-31",
    )
    line = InvoiceLine.objects.create(invoice=invoice, description="Service", unit_price=1000)
    payment = Payment.objects.create(owner=owner, invoice=invoice, amount=100, paid_on="2026-12-02")
    counter = InvoiceCounter.objects.create(owner=owner, year=2026, last_number=1)
    return owner, profile, client, invoice, line, payment, counter


def auth_mocks(monkeypatch, profile):
    monkeypatch.setattr(
        supabase_auth, "sign_in", lambda email, password: {"access_token": "verified"}
    )
    monkeypatch.setattr(
        supabase_auth, "get_user", lambda token: {"id": str(profile.supabase_user_id)}
    )


@pytest.mark.django_db
def test_account_deletion_removes_owned_records_and_supabase_user(account_with_data, monkeypatch):
    owner, profile, client_obj, invoice, line, payment, counter = account_with_data
    auth_mocks(monkeypatch, profile)
    deleted = []
    monkeypatch.setattr(
        supabase_auth,
        "admin_delete_user",
        lambda user_id: deleted.append(user_id) or {},
    )
    response = authenticated_client(owner).post(
        reverse("delete_account"), {"email": owner.email, "password": "verified-password"}
    )
    assert response.status_code == 302
    assert not get_user_model().objects.filter(pk=owner.pk).exists()
    for model, obj in (
        (Profile, profile),
        (Client, client_obj),
        (Invoice, invoice),
        (InvoiceLine, line),
        (Payment, payment),
        (InvoiceCounter, counter),
    ):
        assert not model.objects.filter(pk=obj.pk).exists()
    assert deleted == [str(profile.supabase_user_id)]
    assert response.cookies["sb_access"]["max-age"] == 0


@pytest.mark.django_db
def test_supabase_delete_failure_rolls_back_all_local_deletions(account_with_data, monkeypatch):
    owner, profile, client_obj, invoice, line, payment, counter = account_with_data
    auth_mocks(monkeypatch, profile)

    def fail_delete(user_id):
        raise supabase_auth.SupabaseAuthError("Le service est temporairement indisponible.")

    monkeypatch.setattr(supabase_auth, "admin_delete_user", fail_delete)
    response = authenticated_client(owner).post(
        reverse("delete_account"), {"email": owner.email, "password": "verified-password"}
    )
    assert response.status_code == 302
    assert get_user_model().objects.filter(pk=owner.pk).exists()
    assert Profile.objects.filter(pk=profile.pk).exists()
    assert Client.objects.filter(pk=client_obj.pk).exists()
    assert Invoice.objects.filter(pk=invoice.pk).exists()
    assert InvoiceLine.objects.filter(pk=line.pk).exists()
    assert Payment.objects.filter(pk=payment.pk).exists()
    assert InvoiceCounter.objects.filter(pk=counter.pk).exists()
