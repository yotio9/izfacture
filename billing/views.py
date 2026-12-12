from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ClientForm
from .models import Client, Invoice
from .selectors import clients_with_balances


def _page(request, active, view, **context):
    clients = clients_with_balances(request.user)
    query = request.GET.get("q", "").strip()
    if query:
        clients = clients.filter(
            Q(name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query)
        )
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


def new_invoice(request, client_id=None):
    initial_client = None
    if client_id is not None:
        initial_client = get_object_or_404(
            Client.objects.for_owner(request.user).filter(archived=False), pk=client_id
        )
    return _page(request, "new", "new", initial_client=initial_client)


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


def client_detail(request, client_id):
    client = get_object_or_404(clients_with_balances(request.user), pk=client_id)
    invoices = Invoice.objects.for_owner(request.user).filter(client=client).order_by("-issue_date")
    return _page(request, "clients", "client_detail", client=client, invoices=invoices)


def client_create(request):
    form = ClientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        client = form.save(commit=False)
        client.owner = request.user
        client.save()
        messages.success(request, "Client ajouté au répertoire.")
        return redirect("client_detail", client_id=client.pk)
    return _page(request, "clients", "client_form", form=form)


def client_edit(request, client_id):
    client = get_object_or_404(
        Client.objects.for_owner(request.user).filter(archived=False), pk=client_id
    )
    form = ClientForm(request.POST or None, instance=client)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Coordonnées du client mises à jour.")
        return redirect("client_detail", client_id=client.pk)
    return _page(request, "clients", "client_form", client=client, form=form)


@require_POST
def client_archive(request, client_id):
    client = get_object_or_404(
        Client.objects.for_owner(request.user).filter(archived=False), pk=client_id
    )
    client.archived = True
    client.save(update_fields=["archived"])
    messages.success(request, "Client archivé.")
    return redirect("clients")


def settings(request):
    return _page(request, "settings", "settings")
