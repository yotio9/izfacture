
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from accounts import supabase_auth
from accounts.forms import (
    AccountPasswordForm,
    ChangeEmailForm,
    DeleteAccountForm,
    EmailForm,
    LoginForm,
    NewPasswordForm,
    SignupForm,
)
from accounts.jwt import InvalidSupabaseToken, verify_access_token
from accounts.middleware import ACCESS_COOKIE, clear_auth_cookies, set_auth_cookies
from accounts.rate_limit import is_rate_limited, log_login_failure
from billing.models import Client, Invoice, InvoiceCounter, InvoiceLine, Payment, Profile

GENERIC_SIGNUP = (
    "Si cette adresse peut être utilisée, un message de confirmation vient d’être envoyé."
)
GENERIC_RECOVERY = (
    "Si un compte correspond à cette adresse, un lien de réinitialisation vient d’être envoyé."
)
RATE_LIMIT_MESSAGE = "Trop de tentatives. Attendez quelques minutes avant de réessayer."


def _auth(request, view, **context):
    return render(request, "accounts/auth.html", {"view": view, **context})


def _limited_response(request, view, form, **context):
    response = _auth(request, view, form=form, error=RATE_LIMIT_MESSAGE, **context)
    response.status_code = 429
    return response


def _safe_next(request):
    candidate = request.POST.get("next", request.GET.get("next", ""))
    if url_has_allowed_host_and_scheme(candidate, {request.get_host()}):
        return candidate
    return reverse("dashboard")


@require_GET
def signup(request):
    return _auth(request, "signup", form=SignupForm())


@require_POST
def signup_submit(request):
    email = request.POST.get("email", "")
    if is_rate_limited(request, scope="signup", email=email):
        return _limited_response(request, "signup", SignupForm(request.POST))
    form = SignupForm(request.POST)
    if not form.is_valid():
        return _auth(request, "signup", form=form)
    try:
        supabase_auth.sign_up(form.cleaned_data["email"], form.cleaned_data["password"])
    except supabase_auth.SupabaseAuthError:
        # Do not reveal whether an email is already registered.
        pass
    messages.success(request, GENERIC_SIGNUP)
    return redirect("signup")


@require_GET
def login(request):
    return _auth(request, "login", form=LoginForm(), next=_safe_next(request))


@require_POST
def login_submit(request):
    next_url = _safe_next(request)
    email = request.POST.get("email", "")
    if is_rate_limited(request, scope="login", email=email):
        return _limited_response(request, "login", LoginForm(request.POST), next=next_url)
    form = LoginForm(request.POST)
    if not form.is_valid():
        return _auth(request, "login", form=form, next=next_url)
    try:
        auth = supabase_auth.sign_in(form.cleaned_data["email"], form.cleaned_data["password"])
        claims = verify_access_token(auth["access_token"])
        if claims.email.casefold() != form.cleaned_data["email"].casefold():
            raise InvalidSupabaseToken("Email mismatch")
    except supabase_auth.SupabaseAuthError as error:
        log_login_failure(request, form.cleaned_data["email"])
        context = {"form": form, "next": next_url, "error": str(error)}
        if error.code == "email_not_confirmed":
            context["resend_email"] = form.cleaned_data["email"]
        return _auth(request, "login", **context)
    except (InvalidSupabaseToken, KeyError):
        log_login_failure(request, form.cleaned_data["email"])
        return _auth(
            request,
            "login",
            form=form,
            next=next_url,
            error="Connexion impossible. Réessayez.",
        )
    response = HttpResponseRedirect(next_url)
    return set_auth_cookies(response, auth)


@require_POST
def resend_confirmation(request):
    email = request.POST.get("email", "")
    if is_rate_limited(request, scope="resend", email=email):
        return _limited_response(request, "login", LoginForm(), resend_email=email)
    form = EmailForm(request.POST)
    if form.is_valid():
        try:
            supabase_auth.resend_confirmation(form.cleaned_data["email"])
        except supabase_auth.SupabaseAuthError:
            pass
    messages.success(request, GENERIC_SIGNUP)
    return redirect("login")


@require_GET
def confirm_email(request):
    token_hash = request.GET.get("token_hash", "")
    token_type = request.GET.get("type", "")
    if not token_hash or token_type not in {"signup", "recovery", "email_change"}:
        return _auth(request, "confirm_error")
    try:
        auth = supabase_auth.verify_otp(token_hash, token_type)
    except supabase_auth.SupabaseAuthError:
        return _auth(request, "confirm_error")
    destination = "new_password" if token_type == "recovery" else "dashboard"
    response = HttpResponseRedirect(reverse(destination))
    set_auth_cookies(response, auth)
    if token_type == "recovery":
        response.set_cookie(
            "sb_recovery",
            "1",
            max_age=600,
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
            path="/",
        )
    return response


@require_GET
def recover(request):
    return _auth(request, "recover", form=EmailForm())


@require_POST
def recover_submit(request):
    email = request.POST.get("email", "")
    if is_rate_limited(request, scope="recovery", email=email):
        return _limited_response(request, "recover", EmailForm(request.POST))
    form = EmailForm(request.POST)
    if form.is_valid():
        try:
            supabase_auth.recover(form.cleaned_data["email"])
        except supabase_auth.SupabaseAuthError:
            pass
        messages.success(request, GENERIC_RECOVERY)
        return redirect("recover")
    return _auth(request, "recover", form=form)


@require_GET
def new_password(request):
    if not request.COOKIES.get("sb_recovery"):
        return _auth(request, "confirm_error")
    return _auth(request, "new_password", form=NewPasswordForm())


@require_POST
def new_password_submit(request):
    if not request.COOKIES.get("sb_recovery") or not request.COOKIES.get(ACCESS_COOKIE):
        return _auth(request, "confirm_error")
    form = NewPasswordForm(request.POST)
    if not form.is_valid():
        return _auth(request, "new_password", form=form)
    try:
        supabase_auth.update_user(
            request.COOKIES[ACCESS_COOKIE], password=form.cleaned_data["password"]
        )
    except supabase_auth.SupabaseAuthError as error:
        return _auth(request, "new_password", form=form, error=str(error))
    messages.success(request, "Votre mot de passe a été mis à jour. Vous pouvez vous connecter.")
    response = redirect("login")
    clear_auth_cookies(response)
    response.delete_cookie("sb_recovery", path="/", samesite="Lax")
    return response


@require_POST
def logout(request):
    access = request.COOKIES.get(ACCESS_COOKIE)
    if access:
        try:
            supabase_auth.sign_out(access)
        except supabase_auth.SupabaseAuthError:
            pass
    response = redirect("login")
    return clear_auth_cookies(response)


@require_POST
def change_password(request):
    form = AccountPasswordForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Vérifiez les champs du nouveau mot de passe.")
        return redirect("settings")
    try:
        auth = supabase_auth.sign_in(request.user.email, form.cleaned_data["current_password"])
        supabase_auth.update_user(auth["access_token"], password=form.cleaned_data["password"])
    except supabase_auth.SupabaseAuthError as error:
        messages.error(request, str(error))
        return redirect("settings")
    messages.success(request, "Votre mot de passe a été modifié.")
    response = redirect("settings")
    return set_auth_cookies(response, auth)


@require_POST
def change_email(request):
    form = ChangeEmailForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Saisissez une adresse email valide.")
        return redirect("settings")
    try:
        supabase_auth.update_user(
            request.COOKIES.get(ACCESS_COOKIE, ""), email=form.cleaned_data["email"]
        )
    except supabase_auth.SupabaseAuthError as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request, "Confirmez la nouvelle adresse depuis le mail qui vient d’être envoyé."
        )
    return redirect("settings")


@require_POST
def delete_account(request):
    form = DeleteAccountForm(request.POST)
    email = request.user.email
    if not form.is_valid() or form.cleaned_data["email"].casefold() != email.casefold():
        messages.error(request, "L’adresse email ne correspond pas au compte.")
        return redirect("settings")
    try:
        auth = supabase_auth.sign_in(email, form.cleaned_data["password"])
        user_info = supabase_auth.get_user(auth["access_token"])
        profile = request.user.profile
        if str(user_info.get("id", "")).casefold() != str(profile.supabase_user_id).casefold():
            raise supabase_auth.SupabaseAuthError("La vérification du compte a échoué.")
        with transaction.atomic():
            Payment.objects.for_owner(request.user).delete()
            owned_invoices = Invoice.objects.for_owner(request.user)
            InvoiceLine.objects.filter(invoice__in=owned_invoices).delete()
            owned_invoices.delete()
            Client.objects.for_owner(request.user).delete()
            InvoiceCounter.objects.for_owner(request.user).delete()
            Profile.objects.filter(user=request.user).delete()
            user_model = get_user_model()
            user_model.objects.filter(pk=request.user.pk).delete()
            supabase_auth.admin_delete_user(str(profile.supabase_user_id))
    except supabase_auth.SupabaseAuthError as error:
        messages.error(request, str(error))
        return redirect("settings")
    response = redirect("signup")
    clear_auth_cookies(response)
    response.delete_cookie("sb_recovery", path="/", samesite="Lax")
    return response
