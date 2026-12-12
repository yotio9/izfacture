from django.core.mail import EmailMessage

from billing.services.pdf import build_invoice_pdf


def send_invoice_email(invoice, profile):
    if not invoice.client.email:
        return False
    message = EmailMessage(
        subject=f"Votre facture {invoice.number}",
        body=(
            f"Bonjour {invoice.client.name},\n\n"
            f"Veuillez trouver ci-joint votre facture {invoice.number}.\n"
            f"Montant : {invoice.total} FCFA.\n\n"
            f"{profile.company_name}"
        ),
        to=[invoice.client.email],
    )
    message.attach(f"{invoice.number}.pdf", build_invoice_pdf(invoice, profile), "application/pdf")
    return bool(message.send(fail_silently=False))
