from datetime import date

from django.db.models import BigIntegerField, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce, Greatest

from billing.models import Client, Invoice, Payment


def clients_with_balances(owner):
    billed = (
        Invoice.objects.for_owner(owner)
        .filter(status__in=[Invoice.Status.SENT, Invoice.Status.PAID])
        .filter(client_id=OuterRef("pk"))
        .values("client_id")
        .annotate(amount=Sum("total"))
        .values("amount")[:1]
    )
    received = (
        Payment.objects.for_owner(owner)
        .filter(invoice__client_id=OuterRef("pk"))
        .values("invoice__client_id")
        .annotate(amount=Sum("amount"))
        .values("amount")[:1]
    )
    clients = (
        Client.objects.for_owner(owner)
        .filter(archived=False)
        .annotate(
            total_billed=Coalesce(Subquery(billed, output_field=BigIntegerField()), Value(0)),
            total_received=Coalesce(Subquery(received, output_field=BigIntegerField()), Value(0)),
        )
    )
    return clients.annotate(balance_due=F("total_billed") - F("total_received"))


def invoice_status_counts(owner, today):
    invoices = Invoice.objects.for_owner(owner)
    return {
        "all": invoices.count(),
        "draft": invoices.filter(status=Invoice.Status.DRAFT).count(),
        "sent": invoices.filter(status=Invoice.Status.SENT).count(),
        "paid": invoices.filter(status=Invoice.Status.PAID).count(),
        "overdue": invoices.filter(status=Invoice.Status.SENT, due_date__lt=today).count(),
    }


def dashboard_data(owner, today: date):
    payment_totals = (
        Payment.objects.for_owner(owner)
        .filter(invoice_id=OuterRef("pk"))
        .values("invoice_id")
        .annotate(amount=Sum("amount"))
        .values("amount")[:1]
    )
    sent = (
        Invoice.objects.for_owner(owner)
        .filter(status=Invoice.Status.SENT)
        .annotate(
            paid_amount=Coalesce(Subquery(payment_totals, output_field=BigIntegerField()), Value(0))
        )
        .annotate(balance=Greatest(F("total") - F("paid_amount"), Value(0)))
    )
    billed = (
        Invoice.objects.for_owner(owner)
        .filter(
            issue_date__year=today.year,
            issue_date__month=today.month,
            status__in=[Invoice.Status.SENT, Invoice.Status.PAID],
        )
        .aggregate(total=Sum("total"))["total"]
        or 0
    )
    collected = (
        Payment.objects.for_owner(owner)
        .filter(paid_on__year=today.year, paid_on__month=today.month)
        .aggregate(total=Sum("amount"))["total"]
        or 0
    )
    pending = sent.aggregate(total=Sum("balance"))["total"] or 0
    overdue = sent.filter(due_date__lt=today).select_related("client")
    overdue_total = overdue.aggregate(total=Sum("balance"))["total"] or 0

    month_keys = []
    year, month = today.year, today.month
    for _ in range(6):
        month_keys.append((year, month))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    month_keys.reverse()
    chart_start = date(month_keys[0][0], month_keys[0][1], 1)
    by_month = {
        (item["paid_on__year"], item["paid_on__month"]): item["total"]
        for item in Payment.objects.for_owner(owner)
        .filter(paid_on__gte=chart_start)
        .values("paid_on__year", "paid_on__month")
        .annotate(total=Sum("amount"))
    }
    labels = [
        "janv.",
        "fevr.",
        "mars",
        "avr.",
        "mai",
        "juin",
        "juil.",
        "aout",
        "sept.",
        "oct.",
        "nov.",
        "dec.",
    ]
    maximum = max((by_month.get(key, 0) for key in month_keys), default=0)
    chart = [
        {
            "label": labels[month - 1],
            "amount": by_month.get((year, month), 0),
            "height": round(by_month.get((year, month), 0) / maximum * 88) if maximum else 0,
        }
        for year, month in month_keys
    ]
    return {
        "today": today,
        "monthly_billed": billed,
        "monthly_collected": collected,
        "pending_total": pending,
        "overdue_total": overdue_total,
        "overdue_count": overdue.count(),
        "overdue_invoices": overdue.order_by("due_date", "pk")[:5],
        "recent_invoices": Invoice.objects.for_owner(owner).select_related("client")[:5],
        "collections_chart": chart,
    }
