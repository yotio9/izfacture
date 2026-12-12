import json

from django.contrib import messages
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ClientForm, InvoiceForm, InvoiceLineForm, InvoiceLineFormSet
from .models import Client, Invoice
from .selectors import clients_with_balances
from .services.invoices import save_draft
from .services.numbering import next_invoice_number
from .services.status import InvoiceNotEditable, ensure_editable, transition_invoice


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


def _invoice_form_page(request, invoice=None, client_id=None):
    initial_client = None
    if client_id is not None:
        initial_client = get_object_or_404(
            Client.objects.for_owner(request.user).filter(archived=False), pk=client_id
        )
    form = InvoiceForm(
        request.POST or None,
        user=request.user,
        initial_client=initial_client,
        instance=invoice,
    )
    line_formset = InvoiceLineFormSet(request.POST or None, instance=invoice, prefix="lines")
    if request.method == "POST" and form.is_valid() and line_formset.is_valid():
        line_values = [
            {
                "description": line_form.cleaned_data["description"],
                "quantity": line_form.cleaned_data["quantity"],
                "unit_price": line_form.cleaned_data["unit_price"],
            }
            for line_form in line_formset.forms
            if line_form.cleaned_data and not line_form.cleaned_data.get("DELETE")
        ]
        with transaction.atomic():
            saved_invoice = form.save(commit=False)
            saved_invoice.owner = request.user
            if not saved_invoice.pk:
                saved_invoice.number = next_invoice_number(
                    request.user,
                    saved_invoice.issue_date.year,
                    request.user.profile.invoice_prefix,
                )
            save_draft(
                saved_invoice,
                line_values,
                vat_rate=form.cleaned_data["vat_rate"],
                vat_enabled=form.cleaned_data["vat_enabled"],
            )
            should_send = request.POST.get("action") == "send"
            if should_send:
                transition_invoice(saved_invoice, Invoice.Status.SENT)
        if should_send and saved_invoice.client.email:
            send_mail(
                f"Votre facture {saved_invoice.number}",
                f"Veuillez trouver votre facture {saved_invoice.number} en pièce jointe.",
                None,
                [saved_invoice.client.email],
                fail_silently=False,
            )
        messages.success(request, "Facture envoyée." if should_send else "Brouillon enregistré.")
        return redirect("invoice_detail", invoice_id=saved_invoice.pk)
    profile = request.user.profile
    return _page(
        request,
        "new",
        "new",
        invoice=invoice,
        form=form,
        line_formset=line_formset,
        profile=profile,
        quick_client_form=ClientForm(),
        draft_number=f"{profile.invoice_prefix}-{timezone.localdate().year}-NOUVEAU",
    )


def new_invoice(request, client_id=None):
    return _invoice_form_page(request, client_id=client_id)


def edit_invoice(request, invoice_id):
    invoice = get_object_or_404(Invoice.objects.for_owner(request.user), pk=invoice_id)
    try:
        ensure_editable(invoice)
    except InvoiceNotEditable as error:
        raise Http404 from error
    return _invoice_form_page(request, invoice=invoice)


def htmx_invoice_line(request):
    index = request.GET.get("lines-TOTAL_FORMS", "")
    if not index.isdigit() or int(index) > 100:
        return HttpResponseBadRequest("Invalid formset index")
    form = InvoiceLineForm(prefix=f"lines-{index}")
    return render(request, "billing/htmx_invoice_line.html", {"form": form})


def htmx_quick_client(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST required")
    form = ClientForm(request.POST)
    if not form.is_valid():
        return render(request, "billing/htmx_quick_client_result.html", {"form": form})
    client = form.save(commit=False)
    client.owner = request.user
    client.save()
    response = render(request, "billing/htmx_quick_client_result.html", {"client": client})
    response["HX-Trigger"] = json.dumps({"client-added": {"id": client.pk, "name": client.name}})
    return response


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
