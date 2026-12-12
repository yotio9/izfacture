from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model

from billing.models import Client, Invoice, InvoiceLine, Payment
from billing.services.invoices import save_draft
from billing.services.numbering import next_invoice_number
from billing.services.payments import record_payment
from billing.services.status import (
    InvalidInvoiceTransition,
    InvoiceNotEditable,
    ensure_editable,
    is_overdue,
    transition_invoice,
)
from billing.services.totals import compute_totals, line_total


@pytest.fixture
def owned_invoice(db):
    owner = get_user_model().objects.create_user(username="service-owner")
    client = Client.objects.create(owner=owner, name="Awa")
    invoice = Invoice.objects.create(
        owner=owner,
        client=client,
        number="FAC-2026-0001",
        issue_date=date(2026, 6, 1),
        due_date=date(2026, 6, 30),
        subtotal=1000,
        vat_amount=0,
        total=1000,
    )
    return owner, invoice


def test_line_total_uses_half_up_and_decimal_quantity():
    assert line_total(Decimal("1.50"), 101) == 152
    assert line_total("0", 999999) == 0
    assert line_total("2.25", 100) == 225


def test_compute_totals_default_vat_and_rounds_per_line():
    totals = compute_totals(
        [{"quantity": "1", "unit_price": 103}, {"quantity": "1", "unit_price": 103}]
    )
    assert totals.subtotal == 206
    assert totals.vat_amount == 38
    assert totals.total == 244
    assert totals.line_subtotals == (103, 103)


def test_compute_totals_mixed_rates_and_vat_can_be_disabled():
    lines = [
        {"quantity": "1.25", "unit_price": 1000, "vat_rate": Decimal("18")},
        {"quantity": "2", "unit_price": 500, "vat_rate": Decimal("0")},
    ]
    totals = compute_totals(lines)
    assert (totals.subtotal, totals.vat_amount, totals.total) == (2250, 225, 2475)
    without_vat = compute_totals(lines, vat_enabled=False)
    assert (without_vat.subtotal, without_vat.vat_amount, without_vat.total) == (2250, 0, 2250)


@pytest.mark.django_db
def test_numbering_increments_per_owner_year_with_selected_prefix(owned_invoice):
    owner, _ = owned_invoice
    assert next_invoice_number(owner, 2026) == "FAC-2026-0001"
    assert next_invoice_number(owner, 2026) == "FAC-2026-0002"
    assert next_invoice_number(owner, 2027) == "FAC-2027-0001"
    assert next_invoice_number(owner, 2026, "DEV") == "DEV-2026-0003"


def test_allowed_status_transitions_and_timestamps(owned_invoice):
    _, invoice = owned_invoice
    transition_invoice(invoice, Invoice.Status.SENT)
    invoice.refresh_from_db()
    assert invoice.sent_at is not None
    with pytest.raises(InvalidInvoiceTransition):
        transition_invoice(invoice, Invoice.Status.DRAFT)
    transition_invoice(invoice, Invoice.Status.CANCELLED)
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.CANCELLED


def test_draft_can_be_sent_or_cancelled_only(owned_invoice):
    _, invoice = owned_invoice
    transition_invoice(invoice, Invoice.Status.CANCELLED)
    with pytest.raises(InvalidInvoiceTransition):
        transition_invoice(invoice, Invoice.Status.SENT)


def test_overdue_is_derived_and_uses_strict_date_comparison(owned_invoice):
    _, invoice = owned_invoice
    invoice.status = Invoice.Status.SENT
    assert not is_overdue(invoice, invoice.due_date)
    assert is_overdue(invoice, invoice.due_date + timedelta(days=1))
    invoice.status = Invoice.Status.DRAFT
    assert not is_overdue(invoice, invoice.due_date + timedelta(days=1))


def test_record_partial_then_full_payment_marks_invoice_paid(owned_invoice):
    owner, invoice = owned_invoice
    invoice.status = Invoice.Status.SENT
    invoice.save(update_fields=["status"])
    record_payment(owner, invoice, 400, Payment.Method.MOBILE_MONEY, reference="WAVE-1")
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.SENT
    record_payment(owner, invoice, 600, Payment.Method.CASH)
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.PAID
    assert invoice.paid_at is not None
    assert Payment.objects.for_owner(owner).filter(invoice=invoice).count() == 2


def test_payment_is_owner_scoped_and_positive(owned_invoice):
    owner, invoice = owned_invoice
    invoice.status = Invoice.Status.SENT
    invoice.save(update_fields=["status"])
    other = get_user_model().objects.create_user(username="other-owner")
    with pytest.raises(Invoice.DoesNotExist):
        record_payment(other, invoice, 100)
    with pytest.raises(ValueError):
        record_payment(owner, invoice, 0)


def test_save_draft_recalculates_totals_and_persists_lines(owned_invoice):
    _, invoice = owned_invoice
    save_draft(
        invoice,
        [{"description": "Design", "quantity": Decimal("1.5"), "unit_price": 10000}],
    )
    invoice.refresh_from_db()
    assert (invoice.subtotal, invoice.vat_amount, invoice.total) == (15000, 2700, 17700)
    assert InvoiceLine.objects.filter(invoice=invoice, line_total=15000).count() == 1


def test_non_draft_invoice_cannot_be_edited(owned_invoice):
    _, invoice = owned_invoice
    invoice.status = Invoice.Status.SENT
    with pytest.raises(InvoiceNotEditable):
        ensure_editable(invoice)
