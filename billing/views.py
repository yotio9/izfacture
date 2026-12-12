from django.http import Http404
from django.shortcuts import render

from .models import Client, Invoice


def _page(request, active, view, **context):
    clients = Client.objects.for_owner(request.user).filter(archived=False)
    invoices = Invoice.objects.for_owner(request.user).select_related("client")
    return render(
        request,
        "billing/page.html",
        {"active": active, "view": view, "clients": clients, "invoices": invoices, **context},
    )


def dashboard(request):
    return _page(request, "home", "dashboard")


def invoices(request):
    return _page(request, "invoices", "invoices")


def new_invoice(request):
    return _page(request, "new", "new")


def invoice_detail(request, invoice_id):
    invoice = (
        Invoice.objects.for_owner(request.user)
        .select_related("client")
        .filter(pk=invoice_id)
        .first()
    )
    if invoice is None:
        raise Http404
    return _page(request, "invoices", "detail", invoice=invoice)


def clients(request):
    return _page(request, "clients", "clients")


def settings(request):
    return _page(request, "settings", "settings")
