from django.urls import path

from billing import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("factures/", views.invoices, name="invoices"),
    path("factures/nouvelle/", views.new_invoice, name="new_invoice"),
    path("factures/<str:invoice_id>/", views.invoice_detail, name="invoice_detail"),
    path("clients/", views.clients, name="clients"),
    path("parametres/", views.settings, name="settings"),
]
