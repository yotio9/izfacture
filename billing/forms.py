from django import forms

from billing.models import Client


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
