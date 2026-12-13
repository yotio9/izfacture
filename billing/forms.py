from datetime import timedelta
from decimal import Decimal

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from billing.models import Client, Invoice, InvoiceLine, Payment, Profile


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["name", "email", "phone", "address", "notes"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ex. Awa Traoré"}),
            "email": forms.EmailInput(attrs={"placeholder": "awa@entreprise.ci"}),
            "phone": forms.TextInput(attrs={"placeholder": "+225 07 00 00 00 00"}),
            "address": forms.TextInput(attrs={"placeholder": "Commune, ville, pays"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Notes utiles sur ce client"}),
        }

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = [
            "client",
            "issue_date",
            "due_date",
            "vat_enabled",
            "vat_rate",
            "notes",
            "payment_terms",
        ]
        widgets = {
            "client": forms.Select(attrs={"id": "id_client"}),
            "issue_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "vat_enabled": forms.CheckboxInput(attrs={"form": "invoiceForm"}),
            "vat_rate": forms.NumberInput(
                attrs={
                    "step": "0.01",
                    "min": "0",
                    "form": "invoiceForm",
                    "aria-label": "Taux de TVA",
                }
            ),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "payment_terms": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, user, initial_client=None, **kwargs):
        super().__init__(*args, **kwargs)
        profile = user.profile
        self.fields["client"].queryset = Client.objects.for_owner(user).filter(archived=False)
        today = timezone.localdate()
        self.fields["issue_date"].initial = today
        self.fields["due_date"].initial = today + timedelta(days=profile.default_payment_terms_days)
        self.fields["vat_rate"].initial = profile.default_vat_rate
        self.fields[
            "payment_terms"
        ].initial = f"Paiement sous {profile.default_payment_terms_days} jours."
        if profile.iban_or_mobile_money:
            self.fields["payment_terms"].initial += f" {profile.iban_or_mobile_money}"
        if initial_client:
            self.fields["client"].initial = initial_client.pk


class InvoiceLineForm(forms.ModelForm):
    DELETE = forms.BooleanField(required=False)
    quantity = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        initial=Decimal("1.00"),
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
    )
    unit_price = forms.IntegerField(
        min_value=0,
        widget=forms.NumberInput(attrs={"min": "0", "inputmode": "numeric", "placeholder": "0"}),
    )

    class Meta:
        model = InvoiceLine
        fields = ["description", "quantity", "unit_price"]
        widgets = {
            "description": forms.TextInput(attrs={"placeholder": "Ex. Conseil et accompagnement"})
        }


class BaseInvoiceLineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if not self.is_bound:
            return
        if any(self.errors):
            return
        if not any(
            form.has_changed() and not form.cleaned_data.get("DELETE") for form in self.forms
        ):
            raise forms.ValidationError("Ajoutez au moins une ligne à la facture.")


InvoiceLineFormSet = inlineformset_factory(
    Invoice,
    InvoiceLine,
    form=InvoiceLineForm,
    formset=BaseInvoiceLineFormSet,
    fields=["description", "quantity", "unit_price"],
    extra=1,
    can_delete=True,
    min_num=1,
    validate_min=True,
)


class InvoiceFilterForm(forms.Form):
    STATUS_CHOICES = [
        ("", "Toutes"),
        ("draft", "Brouillons"),
        ("sent", "Envoyées"),
        ("paid", "Payées"),
        ("overdue", "En retard"),
    ]
    q = forms.CharField(required=False)
    statut = forms.ChoiceField(required=False, choices=STATUS_CHOICES)
    debut = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    fin = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("debut"), cleaned.get("fin")
        if start and end and end < start:
            self.add_error("fin", "La date de fin doit suivre la date de début.")
        return cleaned


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["amount", "method", "reference", "paid_on"]
        widgets = {
            "amount": forms.NumberInput(attrs={"min": "1", "inputmode": "numeric"}),
            "paid_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, invoice, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["amount"].initial = invoice.balance_due
        self.fields["paid_on"].initial = timezone.localdate()


class LogoUploadForm(forms.Form):
    logo = forms.FileField(
        label="Logo de l’entreprise",
        widget=forms.FileInput(attrs={"accept": ".png,.jpg,.jpeg,.webp"}),
    )


class CompanySettingsForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["company_name", "address", "phone", "nif", "rccm"]
        labels = {
            "company_name": "Nom de l’entreprise",
            "address": "Adresse professionnelle",
            "phone": "Téléphone",
            "nif": "NIF",
            "rccm": "RCCM",
        }
