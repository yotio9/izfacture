from django.conf import settings
from django.db import models


class OwnedQuerySet(models.QuerySet):
    def for_owner(self, user):
        return self.filter(owner=user)


class OwnedManager(models.Manager.from_queryset(OwnedQuerySet)):
    pass


class Profile(models.Model):
    supabase_user_id = models.UUIDField(unique=True, null=True, blank=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    email = models.EmailField(blank=True)
    company_name = models.CharField(max_length=160, blank=True, default="")
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    logo_url = models.URLField(blank=True)
    nif = models.CharField(max_length=80, blank=True)
    rccm = models.CharField(max_length=80, blank=True)
    iban_or_mobile_money = models.TextField(blank=True)
    default_vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    invoice_prefix = models.CharField(max_length=12, default="FAC")
    default_payment_terms_days = models.PositiveSmallIntegerField(default=30)
    currency = models.CharField(max_length=3, default="XOF")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.company_name


class Client(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="clients"
    )
    name = models.CharField(max_length=160)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    archived = models.BooleanField(default=False)
    objects = OwnedManager()

    class Meta:
        ordering = ["name", "pk"]
        indexes = [models.Index(fields=["owner", "name"], name="client_owner_name_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "email"],
                condition=~models.Q(email=""),
                name="unique_client_email_per_owner",
            )
        ]

    def __str__(self):
        return self.name

    @property
    def initials(self):
        parts = self.name.split()
        return "".join(part[0] for part in parts[:2]).upper()

    @property
    def color(self):
        return ("clay", "blue", "green", "gold")[self.pk % 4]


class Invoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Brouillon"
        SENT = "sent", "Envoyée"
        PAID = "paid", "Payée"
        CANCELLED = "cancelled", "Annulée"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="invoices"
    )
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="invoices")
    number = models.CharField(max_length=40)
    issue_date = models.DateField()
    due_date = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    subtotal = models.BigIntegerField(default=0)
    vat_amount = models.BigIntegerField(default=0)
    total = models.BigIntegerField(default=0)
    vat_enabled = models.BooleanField(default=True)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    notes = models.TextField(blank=True)
    payment_terms = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = OwnedManager()

    class Meta:
        ordering = ["-issue_date", "-pk"]
        indexes = [
            models.Index(fields=["owner", "status"], name="inv_owner_status_idx"),
            models.Index(fields=["owner", "due_date"], name="inv_owner_due_idx"),
            models.Index(fields=["owner", "issue_date"], name="inv_owner_issue_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "number"], name="unique_invoice_number_per_owner"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["draft", "sent", "paid", "cancelled"]),
                name="invoice_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(total__gte=0), name="invoice_total_nonnegative"
            ),
            models.CheckConstraint(
                condition=models.Q(subtotal__gte=0), name="invoice_subtotal_nonnegative"
            ),
            models.CheckConstraint(
                condition=models.Q(vat_amount__gte=0), name="invoice_vat_nonnegative"
            ),
        ]

    @property
    def is_overdue(self):
        from django.utils import timezone

        return self.status == self.Status.SENT and self.due_date < timezone.localdate()

    @property
    def status_class(self):
        if self.is_overdue:
            return "late"
        return {
            self.Status.DRAFT: "draft",
            self.Status.SENT: "pending",
            self.Status.PAID: "paid",
            self.Status.CANCELLED: "draft",
        }[self.status]

    @property
    def status_label(self):
        return "En retard" if self.is_overdue else self.get_status_display()

    @property
    def days_overdue(self):
        from django.utils import timezone

        return max((timezone.localdate() - self.due_date).days, 0) if self.is_overdue else 0

    @property
    def initials(self):
        return self.client.initials

    @property
    def balance_due(self):
        return max(0, self.total - sum(self.payments.values_list("amount", flat=True)))

    @property
    def paid_total(self):
        return min(self.total, sum(self.payments.values_list("amount", flat=True)))

    def __str__(self):
        return self.number


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    position = models.PositiveSmallIntegerField(default=0)
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit_price = models.BigIntegerField()
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    line_total = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        indexes = [
            models.Index(fields=["invoice", "position"], name="line_invoice_position_idx")
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="line_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0), name="line_unit_price_nonnegative"
            ),
        ]


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash", "Espèces"
        MOBILE_MONEY = "mobile_money", "Mobile Money"
        BANK = "bank", "Banque"
        OTHER = "other", "Autre"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments"
    )
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    amount = models.BigIntegerField()
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.CASH)
    reference = models.CharField(max_length=120, blank=True)
    paid_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    objects = OwnedManager()

    class Meta:
        ordering = ["paid_on", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_amount_positive"
            )
        ]


class InvoiceCounter(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="invoice_counters"
    )
    year = models.PositiveSmallIntegerField()
    prefix = models.CharField(max_length=12, default="FAC")
    last_number = models.PositiveIntegerField(default=0)
    objects = OwnedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "year"], name="unique_invoice_counter_per_owner_year"
            ),
        ]
