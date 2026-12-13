import uuid
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import override_settings

from billing.models import Client, Invoice, Payment, Profile


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_demo_is_idempotent_and_creates_realistic_data(db):
    owner = get_user_model().objects.create_user(
        username="seed-user", email="seed@example.test", password="unused"
    )
    Profile.objects.create(
        user=owner,
        email=owner.email,
        supabase_user_id=uuid.uuid4(),
        company_name="Seed Company",
    )
    call_command("seed_demo", email=owner.email, verbosity=0)
    call_command("seed_demo", email=owner.email, verbosity=0)

    assert Client.objects.count() == 8
    assert Invoice.objects.count() == 20
    assert Payment.objects.count() >= 3
    assert Invoice.objects.filter(status=Invoice.Status.DRAFT).exists()
    assert Invoice.objects.filter(status=Invoice.Status.PAID).exists()
    assert (
        Invoice.objects.filter(status=Invoice.Status.SENT, due_date__lt=date.today()).count() == 3
    )


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_demo_requires_existing_account():
    with pytest.raises(CommandError, match="Aucun compte"):
        call_command("seed_demo", email="missing@example.test", verbosity=0)


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_seed_demo_refuses_production():
    with pytest.raises(CommandError, match="production"):
        call_command("seed_demo", email="existing@example.test", verbosity=0)
