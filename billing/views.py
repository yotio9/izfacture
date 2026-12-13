import json
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    ClientForm,
    CompanySettingsForm,
    InvoiceFilterForm,
    InvoiceForm,
    InvoiceLineForm,
    InvoiceLineFormSet,
    LogoUploadForm,
    PaymentForm,
)
from .models import Client, Invoice
from .selectors import clients_with_balances, dashboard_data, invoice_status_counts
from .services.email import send_invoice_email
from .services.invoices import save_draft
from .services.logo_storage import LogoStorageError, store_profile_logo
from .services.numbering import next_invoice_number
from .services.payments import record_payment
from .services.pdf import build_invoice_pdf
from .services.status import (
    InvalidInvoiceTransition,
    InvoiceNotEditable,
    ensure_editable,
    transition_invoice,
)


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
    data = dashboard_data(request.user, timezone.localdate())
    return _page(request, "home", "dashboard", **data)


def invoices(request):
    today = timezone.localdate()
    filter_form = InvoiceFilterForm(request.GET)
    queryset = Invoice.objects.for_owner(request.user).select_related("client")
    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        query = filters.get("q", "").strip()
        status = filters.get("statut")
        if query:
            queryset = queryset.filter(
                Q(number__icontains=query) | Q(client__name__icontains=query)
            )
        if status == "overdue":
            queryset = queryset.filter(status=Invoice.Status.SENT, due_date__lt=today)
        elif status:
            queryset = queryset.filter(status=status)
        if filters.get("debut"):
            queryset = queryset.filter(issue_date__gte=filters["debut"])
        if filters.get("fin"):
            queryset = queryset.filter(issue_date__lte=filters["fin"])
    page_obj = Paginator(queryset, 20).get_page(request.GET.get("page"))
    links = []
    for number in page_obj.paginator.get_elided_page_range(page_obj.number):
        if isinstance(number, int):
            query_params = request.GET.copy()
            query_params["page"] = str(number)
            links.append(
                {
                    "number": number,
                    "url": f"?{query_params.urlencode()}",
                    "current": number == page_obj.number,
                }
            )
    context = {
        "invoices": page_obj.object_list,
        "pagination": page_obj,
        "pagination_links": links,
        "filter_form": filter_form,
        "active_filter": request.GET.get("statut", ""),
        "status_counts": invoice_status_counts(request.user, today),
    }
    if request.htmx:
        return render(request, "billing/invoice_results.html", context)
    return _page(request, "invoices", "invoices", **context)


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
        if should_send:
            send_invoice_email(saved_invoice, request.user.profile)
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


def invoice_detail(request, invoice_id, payment_form=None):
    invoice = get_object_or_404(
        Invoice.objects.for_owner(request.user)
        .select_related("client")
        .prefetch_related("lines", "payments"),
        pk=invoice_id,
    )
    payment_form = payment_form or PaymentForm(invoice=invoice)
    payments = invoice.payments.all().order_by("-paid_on", "-pk")
    return _page(
        request,
        "invoices",
        "detail",
        invoice=invoice,
        profile=request.user.profile,
        payments=payments,
        balance_due=invoice.balance_due,
        paid_total=invoice.paid_total,
        payment_form=payment_form,
    )


@require_POST
def send_invoice(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.for_owner(request.user).select_related("client"), pk=invoice_id
    )
    try:
        transition_invoice(invoice, Invoice.Status.SENT)
    except InvalidInvoiceTransition as error:
        messages.error(request, str(error))
        return redirect("invoice_detail", invoice_id=invoice.pk)
    sent = send_invoice_email(invoice, request.user.profile)
    messages.success(
        request,
        "Facture envoyée par le backend console."
        if sent
        else "Facture marquée comme envoyée (aucun email client renseigné).",
    )
    return redirect("invoice_detail", invoice_id=invoice.pk)


@require_POST
def pay_invoice(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.for_owner(request.user).select_related("client"), pk=invoice_id
    )
    form = PaymentForm(request.POST, invoice=invoice)
    if form.is_valid():
        try:
            record_payment(
                request.user,
                invoice,
                form.cleaned_data["amount"],
                form.cleaned_data["method"],
                form.cleaned_data["reference"],
                form.cleaned_data["paid_on"],
            )
        except (InvalidInvoiceTransition, ValueError) as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "Paiement enregistré.")
            return redirect("invoice_detail", invoice_id=invoice.pk)
    return invoice_detail(request, invoice.pk, payment_form=form)


@require_POST
def cancel_invoice(request, invoice_id):
    invoice = get_object_or_404(Invoice.objects.for_owner(request.user), pk=invoice_id)
    try:
        transition_invoice(invoice, Invoice.Status.CANCELLED)
    except InvalidInvoiceTransition as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Facture annulée.")
    return redirect("invoice_detail", invoice_id=invoice.pk)


@require_POST
def duplicate_invoice(request, invoice_id):
    source = get_object_or_404(
        Invoice.objects.for_owner(request.user).prefetch_related("lines"), pk=invoice_id
    )
    today = timezone.localdate()
    with transaction.atomic():
        duplicate = Invoice(
            owner=request.user,
            client=source.client,
            number=next_invoice_number(
                request.user, today.year, request.user.profile.invoice_prefix
            ),
            issue_date=today,
            due_date=today + timedelta(days=request.user.profile.default_payment_terms_days),
            vat_enabled=source.vat_enabled,
            vat_rate=source.vat_rate,
            notes=source.notes,
            payment_terms=source.payment_terms,
        )
        copied_lines = [
            {
                "description": line.description,
                "quantity": line.quantity,
                "unit_price": line.unit_price,
                "vat_rate": line.vat_rate,
            }
            for line in source.lines.all()
        ]
        save_draft(duplicate, copied_lines)
    messages.success(request, "Facture dupliquée en brouillon.")
    return redirect("invoice_edit", invoice_id=duplicate.pk)


def invoice_pdf(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.for_owner(request.user).select_related("client").prefetch_related("lines"),
        pk=invoice_id,
    )
    response = HttpResponse(
        build_invoice_pdf(invoice, request.user.profile), content_type="application/pdf"
    )
    response["Content-Disposition"] = f'attachment; filename="{invoice.number}.pdf"'
    return response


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
    profile = request.user.profile
    logo_form = LogoUploadForm(request.POST or None, request.FILES or None)
    company_form = CompanySettingsForm(
        request.POST if "company_save" in request.POST else None, instance=profile
    )
    if request.method == "POST" and "company_save" in request.POST and company_form.is_valid():
        company_form.save()
        messages.success(request, "Les informations de votre entreprise ont été mises à jour.")
        return redirect("settings")
    if request.method == "POST" and "logo" in request.FILES and logo_form.is_valid():
        try:
            store_profile_logo(profile, logo_form.cleaned_data["logo"])
        except LogoStorageError as error:
            logo_form.add_error("logo", str(error))
        else:
            messages.success(request, "Logo de l’entreprise mis à jour.")
            return redirect("settings")
    return _page(
        request,
        "settings",
        "settings",
        profile=profile,
        logo_form=logo_form,
        company_form=company_form,
    )
