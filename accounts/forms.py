from django import forms


class EmailForm(forms.Form):
    email = forms.EmailField(label="Adresse email", max_length=254)


class SignupForm(EmailForm):
    password = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        min_length=10,
    )
    password_confirm = forms.CharField(
        label="Confirmer le mot de passe",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    terms = forms.BooleanField(label="J’accepte les conditions d’utilisation")

    def clean_password(self):
        password = self.cleaned_data["password"]
        if password.isdigit():
            raise forms.ValidationError(
                "Le mot de passe ne peut pas être uniquement composé de chiffres."
            )
        return password

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirmation = cleaned.get("password_confirm")
        if password and confirmation and password != confirmation:
            self.add_error("password_confirm", "Les deux mots de passe ne correspondent pas.")
        return cleaned


class LoginForm(forms.Form):
    email = forms.EmailField(label="Adresse email", max_length=254)
    password = forms.CharField(
        label="Mot de passe", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )


class NewPasswordForm(forms.Form):
    password = forms.CharField(
        label="Nouveau mot de passe",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        min_length=10,
    )
    password_confirm = forms.CharField(
        label="Confirmer le mot de passe",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean_password(self):
        password = self.cleaned_data["password"]
        if password.isdigit():
            raise forms.ValidationError(
                "Le mot de passe ne peut pas être uniquement composé de chiffres."
            )
        return password

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") and cleaned.get("password_confirm"):
            if cleaned["password"] != cleaned["password_confirm"]:
                self.add_error("password_confirm", "Les deux mots de passe ne correspondent pas.")
        return cleaned


class AccountPasswordForm(forms.Form):
    current_password = forms.CharField(
        label="Mot de passe actuel",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    password = NewPasswordForm.base_fields["password"]
    password_confirm = NewPasswordForm.base_fields["password_confirm"]

    def clean_password(self):
        password = self.cleaned_data["password"]
        if password.isdigit():
            raise forms.ValidationError(
                "Le mot de passe ne peut pas être uniquement composé de chiffres."
            )
        return password

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") and cleaned.get("password_confirm"):
            if cleaned["password"] != cleaned["password_confirm"]:
                self.add_error("password_confirm", "Les deux mots de passe ne correspondent pas.")
        return cleaned


class ChangeEmailForm(forms.Form):
    email = forms.EmailField(label="Nouvelle adresse email", max_length=254)


class DeleteAccountForm(forms.Form):
    email = forms.EmailField(label="Confirmez votre adresse email")
    password = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
