import os

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView

from billing import views

urlpatterns = [
    path(os.environ.get("DJANGO_ADMIN_PATH", "gestion-admin/").strip("/") + "/", admin.site.urls),
    path("", RedirectView.as_view(pattern_name="dashboard", permanent=False)),
    path("app/", views.dashboard, name="dashboard"),
    path("app/factures/", views.invoices, name="invoices"),
    path("app/factures/nouvelle/", views.new_invoice, name="new_invoice"),
    path("app/factures/<int:invoice_id>/", views.invoice_detail, name="invoice_detail"),
    path("app/factures/<int:invoice_id>/modifier/", views.edit_invoice, name="invoice_edit"),
    path("app/factures/<int:invoice_id>/envoyer/", views.send_invoice, name="invoice_send"),
    path("app/factures/<int:invoice_id>/marquer-payee/", views.pay_invoice, name="invoice_pay"),
    path(
        "app/factures/<int:invoice_id>/dupliquer/",
        views.duplicate_invoice,
        name="invoice_duplicate",
    ),
    path("app/factures/<int:invoice_id>/annuler/", views.cancel_invoice, name="invoice_cancel"),
    path("app/factures/<int:invoice_id>/pdf/", views.invoice_pdf, name="invoice_pdf"),
    path("app/clients/", views.clients, name="clients"),
    path("app/clients/nouveau/", views.client_create, name="client_create"),
    path("app/clients/<int:client_id>/", views.client_detail, name="client_detail"),
    path("app/clients/<int:client_id>/modifier/", views.client_edit, name="client_edit"),
    path("app/clients/<int:client_id>/archiver/", views.client_archive, name="client_archive"),
    path("app/clients/<int:client_id>/facture/", views.new_invoice, name="new_invoice_for_client"),
    path("app/htmx/ligne-facture/", views.htmx_invoice_line, name="htmx_invoice_line"),
    path("app/htmx/client-rapide/", views.htmx_quick_client, name="htmx_quick_client"),
    path("app/parametres/", views.settings, name="settings"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
