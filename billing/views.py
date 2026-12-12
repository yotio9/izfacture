from django.shortcuts import render
from django.http import Http404

CLIENTS = [
    {"name":"Awa Traoré","company":"Atelier Awa","phone":"+225 07 08 12 34 56","email":"awa@atelier.ci","city":"Abidjan","initials":"AT","color":"clay"},
    {"name":"Moussa Koné","company":"Kone & Fils","phone":"+225 05 44 21 09 88","email":"moussa@kone.ci","city":"Bouaké","initials":"MK","color":"blue"},
    {"name":"Fatou Diallo","company":"Studio F. Diallo","phone":"+221 77 123 45 67","email":"bonjour@fatoud.sn","city":"Dakar","initials":"FD","color":"green"},
    {"name":"Jean-Baptiste N’Guessan","company":"JBN Conseil","phone":"+225 01 02 03 04 05","email":"contact@jbn.ci","city":"Abidjan","initials":"JN","color":"gold"},
]
INVOICES = [
    {"id":"KF-2026-042","client":"Atelier Awa","initials":"AA","date":"12 déc. 2026","due":"19 déc. 2026","amount":485000,"status":"En attente","kind":"pending"},
    {"id":"KF-2026-041","client":"Kone & Fils","initials":"KF","date":"10 déc. 2026","due":"10 janv. 2027","amount":1250000,"status":"Payée","kind":"paid"},
    {"id":"KF-2026-040","client":"Studio F. Diallo","initials":"FD","date":"04 déc. 2026","due":"09 déc. 2026","amount":320000,"status":"En retard","kind":"late"},
    {"id":"KF-2026-039","client":"JBN Conseil","initials":"JB","date":"01 déc. 2026","due":"31 déc. 2026","amount":750000,"status":"Brouillon","kind":"draft"},
    {"id":"KF-2026-038","client":"Atelier Awa","initials":"AA","date":"25 nov. 2026","due":"25 déc. 2026","amount":210000,"status":"Payée","kind":"paid"},
    {"id":"KF-2026-037","client":"Kone & Fils","initials":"KF","date":"21 nov. 2026","due":"01 déc. 2026","amount":890000,"status":"En retard","kind":"late"},
]

def page(request, active, **ctx):
    return render(request, "billing/page.html", {"active":active,"clients":CLIENTS,"invoices":INVOICES,**ctx})
def dashboard(request): return page(request,"home",view="dashboard")
def invoices(request): return page(request,"invoices",view="invoices")
def new_invoice(request): return page(request,"new",view="new")
def invoice_detail(request, invoice_id):
    invoice = next((x for x in INVOICES if x["id"] == invoice_id), None)
    if not invoice: raise Http404
    return page(request,"invoices",view="detail",invoice=invoice)
def clients(request): return page(request,"clients",view="clients")
def settings(request): return page(request,"settings",view="settings")
