from datetime import datetime
from django.conf import settings
from django.db import models


class SiteSetting(models.Model):
    key = models.CharField(max_length=100, primary_key=True)
    value = models.TextField(default="")

    class Meta:
        db_table = "site_settings"

    def __str__(self):
        return f"{self.key}={self.value}"


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, default="")
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "categories"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="products")
    name = models.CharField(max_length=200)
    material = models.TextField()
    unit = models.CharField(max_length=40, default="pcs")
    price = models.FloatField(default=0.0)
    discount_percent = models.FloatField(default=0.0)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products"
        ordering = ["category__sort_order", "id"]

    def __str__(self):
        return f"{self.name} ({self.category.name})"


class Quote(models.Model):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("sent", "Sent"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    quote_number = models.CharField(max_length=40, unique=True)
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="quotes")
    customer_name = models.CharField(max_length=200)
    customer_company = models.CharField(max_length=200, blank=True, default="")
    customer_phone = models.CharField(max_length=60, blank=True, default="")
    customer_email = models.CharField(max_length=200, blank=True, default="")
    customer_address = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    subtotal = models.FloatField(default=0.0)
    discount_percent = models.FloatField(default=0.0)
    discount_amount = models.FloatField(default=0.0)
    total_amount = models.FloatField(default=0.0)
    notes = models.TextField(blank=True, default="")
    valid_until = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "quotes"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.quote_number


class QuoteItem(models.Model):
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name="items")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL)
    category_name = models.CharField(max_length=100)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL)
    product_name = models.CharField(max_length=200)
    material = models.TextField()
    unit = models.CharField(max_length=40, default="pcs")
    unit_price = models.FloatField()
    discount_percent = models.FloatField(default=0.0)
    discount_amount = models.FloatField(default=0.0)
    quantity = models.IntegerField(default=1)
    line_total = models.FloatField()

    class Meta:
        db_table = "quote_items"
        ordering = ["id"]

    def __str__(self):
        return f"{self.product_name} x {self.quantity}"


def get_settings_map() -> dict[str, str]:
    return {s.key: s.value for s in SiteSetting.objects.all()}


def generate_quote_number() -> str:
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"QT-{today}-"
    last = (
        Quote.objects.filter(quote_number__startswith=prefix)
        .order_by("-id")
        .values_list("quote_number", flat=True)
        .first()
    )
    if not last:
        seq = 1
    else:
        try:
            seq = int(last.split("-")[-1]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}{seq:04d}"
