import json
from datetime import datetime, timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from quotations.models import (
    Category,
    Product,
    Quote,
    QuoteItem,
    SiteSetting,
    generate_quote_number,
    get_settings_map,
)
from quotations.pdf_gen import generate_quote_pdf


def api_login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)
        if not request.user.is_active:
            auth_logout(request)
            return JsonResponse({"error": "Account disabled."}, status=403)
        return view(request, *args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            if request.path.startswith("/api/"):
                return JsonResponse({"error": "Authentication required."}, status=401)
            return redirect("login")
        if not request.user.is_superuser:
            if request.path.startswith("/api/"):
                return JsonResponse({"error": "Administrator privileges required."}, status=403)
            messages.error(request, "Only an administrator can access that section.")
            return redirect("dashboard")
        return view(request, *args, **kwargs)

    return wrapped


# ── Auth ─────────────────────────────────────────────────────────────


def index(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return redirect("dashboard")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""

        if not username or not password:
            messages.error(request, "Username and password are required.")
            return render(request, "login.html", status=400)

        user = User.objects.filter(username__iexact=username).first()
        if user is None or not user.check_password(password):
            messages.error(request, "Invalid username or password.")
            return render(request, "login.html", status=401)

        if not user.is_active:
            messages.error(request, "This account is disabled. Please contact your administrator.")
            return render(request, "login.html", status=403)

        auth_login(request, user)
        display_name = user.first_name or user.username
        messages.success(request, f"Welcome back, {display_name}!")

        next_url = request.GET.get("next") or request.POST.get("next")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect("dashboard")

    return render(request, "login.html")


@require_POST
def logout_view(request):
    auth_logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("login")


# ── Dashboard ────────────────────────────────────────────────────────


@login_required
def dashboard(request):
    is_admin = request.user.is_superuser
    qs = Quote.objects.select_related("staff")
    if not is_admin:
        qs = qs.filter(staff=request.user)

    agg = qs.aggregate(
        total_quotes=Count("id"),
        total_value=Sum("total_amount"),
    )
    stats = {
        "total_quotes": agg["total_quotes"] or 0,
        "total_value": agg["total_value"] or 0.0,
        "approved_count": qs.filter(status="approved").count(),
        "open_count": qs.filter(status__in=["draft", "sent"]).count(),
    }
    recent_quotes = qs[:8]

    active_products = Product.objects.filter(is_active=True).count()
    staff_count = User.objects.filter(is_superuser=False, is_active=True).count()

    settings_map = get_settings_map()
    try:
        default_cat_id = int(settings_map.get("default_category_id") or 0)
    except ValueError:
        default_cat_id = 0

    default_category = Category.objects.filter(id=default_cat_id, is_active=True).first()
    if not default_category:
        default_category = Category.objects.filter(is_active=True).order_by("sort_order", "id").first()

    return render(
        request,
        "dashboard.html",
        {
            "stats": stats,
            "recent_quotes": recent_quotes,
            "active_products": active_products,
            "staff_count": staff_count,
            "default_category": default_category,
        },
    )


# ── Quote Builder & Quotes ───────────────────────────────────────────


def _build_catalog_payload():
    categories = list(
        Category.objects.filter(is_active=True)
        .order_by("sort_order", "id")
        .values("id", "name", "description", "sort_order")
    )
    products = []
    for p in (
        Product.objects.filter(is_active=True, category__is_active=True)
        .select_related("category")
        .order_by("category__sort_order", "id")
    ):
        products.append(
            {
                "id": p.id,
                "category_id": p.category_id,
                "category_name": p.category.name,
                "name": p.name,
                "material": p.material,
                "unit": p.unit,
                "price": p.price,
                "discount_percent": p.discount_percent,
            }
        )

    settings_map = get_settings_map()
    try:
        default_cat_id = int(settings_map.get("default_category_id") or 0)
    except ValueError:
        default_cat_id = 0
    active_cat_ids = {c["id"] for c in categories}
    if default_cat_id not in active_cat_ids:
        default_cat_id = categories[0]["id"] if categories else 0

    return {
        "categories": categories,
        "products": products,
        "defaultCategoryId": default_cat_id,
        "currencySymbol": "₹",
    }


def _quote_to_dict(q: Quote) -> dict:
    return {
        "id": q.id,
        "quote_number": q.quote_number,
        "staff_id": q.staff_id,
        "customer_name": q.customer_name,
        "customer_company": q.customer_company,
        "customer_phone": q.customer_phone,
        "customer_email": q.customer_email,
        "customer_address": q.customer_address,
        "status": q.status,
        "subtotal": q.subtotal,
        "discount_percent": q.discount_percent,
        "discount_amount": q.discount_amount,
        "total_amount": q.total_amount,
        "notes": q.notes,
        "valid_until": q.valid_until,
        "created_at": q.created_at.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _quote_item_to_dict(it: QuoteItem) -> dict:
    return {
        "id": it.id,
        "category_id": it.category_id,
        "category_name": it.category_name,
        "product_id": it.product_id,
        "product_name": it.product_name,
        "material": it.material,
        "unit": it.unit,
        "unit_price": it.unit_price,
        "discount_percent": it.discount_percent,
        "discount_amount": it.discount_amount,
        "quantity": it.quantity,
        "line_total": it.line_total,
    }


@login_required
def quote_new(request):
    catalog = _build_catalog_payload()
    default_valid = (datetime.now() + timedelta(days=15)).strftime("%Y-%m-%d")
    return render(
        request,
        "quote_builder.html",
        {
            "catalog_json": json.dumps(catalog),
            "is_admin_json": json.dumps(request.user.is_superuser),
            "existing_quote_id_json": json.dumps(None),
            "existing_items_json": json.dumps([]),
            "existing_quote": None,
            "default_valid": default_valid,
            "cur_status": "draft",
        },
    )


@login_required
def quote_edit(request, quote_id: int):
    quote = get_object_or_404(Quote, id=quote_id)
    if not request.user.is_superuser and quote.staff_id != request.user.id:
        messages.error(request, "You can only edit your own quotes.")
        return redirect("quotes_list")

    items = [_quote_item_to_dict(it) for it in quote.items.all()]
    catalog = _build_catalog_payload()
    return render(
        request,
        "quote_builder.html",
        {
            "catalog_json": json.dumps(catalog),
            "is_admin_json": json.dumps(request.user.is_superuser),
            "existing_quote_id_json": json.dumps(quote.id),
            "existing_items_json": json.dumps(items),
            "existing_quote": quote,
            "default_valid": quote.valid_until,
            "cur_status": quote.status,
        },
    )


@api_login_required
@require_POST
def api_save_quote(request, quote_id: int | None = None):
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        payload = {}

    customer_name = (payload.get("customer_name") or "").strip()
    if not customer_name:
        return JsonResponse({"error": "Customer name is required."}, status=400)

    raw_items = payload.get("items") or []
    if not isinstance(raw_items, list) or len(raw_items) == 0:
        return JsonResponse({"error": "Add at least one item to the quote."}, status=400)

    is_admin = request.user.is_superuser
    existing_quote = None
    if quote_id is not None:
        existing_quote = Quote.objects.filter(id=quote_id).first()
        if not existing_quote:
            return JsonResponse({"error": "Quote not found."}, status=404)
        if not is_admin and existing_quote.staff_id != request.user.id:
            return JsonResponse({"error": "Permission denied."}, status=403)

    prepared_items = []
    subtotal = 0.0

    for item in raw_items:
        try:
            qty = int(item.get("quantity", 1))
        except (TypeError, ValueError):
            return JsonResponse({"error": "Quantity must be a whole number."}, status=400)
        if qty <= 0:
            return JsonResponse({"error": "Quantity must be at least 1."}, status=400)

        product_id = item.get("product_id")
        if not product_id:
            return JsonResponse({"error": "Each line item must select a catalog product."}, status=400)

        prod = Product.objects.select_related("category").filter(id=int(product_id)).first()
        if not prod:
            return JsonResponse({"error": f"Selected product #{product_id} not found."}, status=400)

        unit_price = float(prod.price)
        if is_admin and item.get("unit_price") is not None:
            try:
                submitted_price = float(item["unit_price"])
                if submitted_price >= 0:
                    unit_price = submitted_price
            except (TypeError, ValueError):
                return JsonResponse({"error": "Invalid unit price."}, status=400)

        max_prod_disc = max(0.0, min(100.0, float(prod.discount_percent or 0)))
        if item.get("discount_percent") is not None:
            try:
                submitted_disc = float(item["discount_percent"])
            except (TypeError, ValueError):
                return JsonResponse({"error": "Invalid product discount percentage."}, status=400)
            if is_admin:
                item_disc_pct = max(0.0, min(100.0, submitted_disc))
            else:
                item_disc_pct = max(0.0, min(max_prod_disc, submitted_disc))
        else:
            item_disc_pct = max_prod_disc

        material = (item.get("material") or prod.material).strip() if is_admin else prod.material
        gross_line = unit_price * qty
        item_disc_amt = round(gross_line * (item_disc_pct / 100.0), 2)
        line_total = round(max(0.0, gross_line - item_disc_amt), 2)
        subtotal += line_total

        prepared_items.append(
            QuoteItem(
                category=prod.category,
                category_name=prod.category.name,
                product=prod,
                product_name=prod.name,
                material=material,
                unit=prod.unit,
                unit_price=round(unit_price, 2),
                discount_percent=round(item_disc_pct, 2),
                discount_amount=item_disc_amt,
                quantity=qty,
                line_total=line_total,
            )
        )

    subtotal = round(subtotal, 2)
    try:
        discount_percent = max(0.0, min(100.0, float(payload.get("discount_percent") or 0)))
    except (TypeError, ValueError):
        return JsonResponse({"error": "Discount must be a valid number."}, status=400)

    discount_amount = round(subtotal * (discount_percent / 100.0), 2)
    total_amount = round(max(0.0, subtotal - discount_amount), 2)

    status = (payload.get("status") or "draft").strip().lower()
    if status not in ("draft", "sent", "approved", "rejected"):
        status = "draft"

    with transaction.atomic():
        if existing_quote is None:
            saved_quote = Quote.objects.create(
                quote_number=generate_quote_number(),
                staff=request.user,
                customer_name=customer_name,
                customer_company=(payload.get("customer_company") or "").strip(),
                customer_phone=(payload.get("customer_phone") or "").strip(),
                customer_email=(payload.get("customer_email") or "").strip(),
                customer_address=(payload.get("customer_address") or "").strip(),
                status=status,
                subtotal=subtotal,
                discount_percent=discount_percent,
                discount_amount=discount_amount,
                total_amount=total_amount,
                notes=(payload.get("notes") or "").strip(),
                valid_until=(payload.get("valid_until") or "").strip(),
            )
        else:
            saved_quote = existing_quote
            saved_quote.customer_name = customer_name
            saved_quote.customer_company = (payload.get("customer_company") or "").strip()
            saved_quote.customer_phone = (payload.get("customer_phone") or "").strip()
            saved_quote.customer_email = (payload.get("customer_email") or "").strip()
            saved_quote.customer_address = (payload.get("customer_address") or "").strip()
            saved_quote.status = status
            saved_quote.subtotal = subtotal
            saved_quote.discount_percent = discount_percent
            saved_quote.discount_amount = discount_amount
            saved_quote.total_amount = total_amount
            saved_quote.notes = (payload.get("notes") or "").strip()
            saved_quote.valid_until = (payload.get("valid_until") or "").strip()
            saved_quote.save()
            saved_quote.items.all().delete()

        for obj in prepared_items:
            obj.quote = saved_quote
        QuoteItem.objects.bulk_create(prepared_items)

    return JsonResponse(
        {
            "id": saved_quote.id,
            "redirectUrl": reverse("quote_print", args=[saved_quote.id]),
        }
    )


@login_required
def quotes_list(request):
    q = (request.GET.get("q") or "").strip()
    status_filter = (request.GET.get("status") or "").strip()
    staff_filter = (request.GET.get("staff_id") or "").strip()

    qs = Quote.objects.select_related("staff").annotate(item_count=Count("items"))
    if not request.user.is_superuser:
        qs = qs.filter(staff=request.user)
    elif staff_filter.isdigit():
        qs = qs.filter(staff_id=int(staff_filter))

    if status_filter in ("draft", "sent", "approved", "rejected"):
        qs = qs.filter(status=status_filter)

    if q:
        qs = qs.filter(
            Q(quote_number__icontains=q)
            | Q(customer_name__icontains=q)
            | Q(customer_company__icontains=q)
            | Q(customer_phone__icontains=q)
        )

    staff_users = []
    if request.user.is_superuser:
        staff_users = User.objects.order_by("first_name", "username")

    return render(
        request,
        "quotes_list.html",
        {
            "quotes": qs,
            "q": q,
            "status_filter": status_filter,
            "staff_filter": staff_filter,
            "staff_users": staff_users,
        },
    )


@login_required
def quote_detail(request, quote_id: int):
    return redirect("quote_print", quote_id=quote_id)


@login_required
def quote_print(request, quote_id: int):
    quote = get_object_or_404(Quote, id=quote_id)
    if not request.user.is_superuser and quote.staff_id != request.user.id:
        messages.error(request, "You can only view your own quotes.")
        return redirect("quotes_list")

    items = list(quote.items.all())
    return render(
        request,
        "quote_print.html",
        {
            "quote": quote,
            "items": items,
        },
    )


@login_required
def quote_pdf(request, quote_id: int):
    quote = get_object_or_404(Quote, id=quote_id)
    if not request.user.is_superuser and quote.staff_id != request.user.id:
        return HttpResponse("Forbidden", status=403)

    items = [_quote_item_to_dict(it) for it in quote.items.all()]
    settings_map = get_settings_map()
    pdf_bytes = generate_quote_pdf(_quote_to_dict(quote), items, settings_map)
    disposition = "inline" if request.GET.get("inline") == "1" else "attachment"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'{disposition}; filename="{quote.quote_number}.pdf"'
    return response


@login_required
@require_POST
def quote_update_status(request, quote_id: int):
    new_status = (request.POST.get("status") or "").strip().lower()
    if new_status not in ("draft", "sent", "approved", "rejected"):
        messages.error(request, "Invalid quote status.")
        return redirect("quote_print", quote_id=quote_id)

    quote = get_object_or_404(Quote, id=quote_id)
    if not request.user.is_superuser and quote.staff_id != request.user.id:
        messages.error(request, "Permission denied.")
        return redirect("quotes_list")

    quote.status = new_status
    quote.save(update_fields=["status", "updated_at"])
    messages.success(request, f"Quote status updated to {new_status.title()}.")
    return redirect(request.META.get("HTTP_REFERER") or reverse("quote_print", args=[quote_id]))


@login_required
@require_POST
def quote_delete(request, quote_id: int):
    quote = get_object_or_404(Quote, id=quote_id)
    if not request.user.is_superuser and (quote.staff_id != request.user.id or quote.status != "draft"):
        messages.error(request, "Only admins or owners of draft quotes can delete a quote.")
        return redirect("quotes_list")

    qnum = quote.quote_number
    quote.delete()
    messages.info(request, f"Quote {qnum} deleted.")
    return redirect("quotes_list")


# ── Admin: Catalog, Default Category & Prices ────────────────────────


@admin_required
def admin_catalog(request):
    categories = Category.objects.annotate(product_count=Count("products")).order_by("sort_order", "id")
    products = Product.objects.select_related("category").order_by("category__sort_order", "id")
    settings_map = get_settings_map()
    try:
        default_category_id = int(settings_map.get("default_category_id") or 0)
    except ValueError:
        default_category_id = 0

    return render(
        request,
        "admin_catalog.html",
        {
            "categories": categories,
            "products": products,
            "default_category_id": default_category_id,
            "settings": settings_map,
        },
    )


@admin_required
@require_POST
def admin_category_add(request):
    name = (request.POST.get("name") or "").strip()
    description = (request.POST.get("description") or "").strip()
    try:
        sort_order = int(request.POST.get("sort_order") or 10)
    except ValueError:
        sort_order = 10
    make_default = request.POST.get("make_default") == "1"

    if not name:
        messages.error(request, "Category name is required.")
        return redirect("admin_catalog")

    if Category.objects.filter(name__iexact=name).exists():
        messages.error(request, f"Category '{name}' already exists.")
        return redirect("admin_catalog")

    cat = Category.objects.create(name=name, description=description, sort_order=sort_order, is_active=True)
    if make_default:
        SiteSetting.objects.update_or_create(key="default_category_id", defaults={"value": str(cat.id)})

    messages.success(request, f"Category '{name}' added.")
    return redirect("admin_catalog")


@admin_required
@require_POST
def admin_category_set_default(request, cat_id: int):
    cat = get_object_or_404(Category, id=cat_id)
    if not cat.is_active:
        cat.is_active = True
        cat.save(update_fields=["is_active"])
    SiteSetting.objects.update_or_create(key="default_category_id", defaults={"value": str(cat.id)})
    messages.success(request, f"Default selected category updated to '{cat.name}'.")
    return redirect("admin_catalog")


@admin_required
@require_POST
def admin_category_toggle(request, cat_id: int):
    cat = get_object_or_404(Category, id=cat_id)
    cat.is_active = not cat.is_active
    cat.save(update_fields=["is_active"])
    messages.info(request, f"Category '{cat.name}' {'enabled' if cat.is_active else 'disabled'}.")
    return redirect("admin_catalog")


@admin_required
@require_POST
def admin_product_add(request):
    try:
        category_id = int(request.POST.get("category_id") or 0)
        price = float(request.POST.get("price") or 0)
        discount_percent = float(request.POST.get("discount_percent") or 0)
    except ValueError:
        messages.error(request, "Invalid category, price, or discount.")
        return redirect("admin_catalog")

    name = (request.POST.get("name") or "").strip()
    material = (request.POST.get("material") or "").strip()
    unit = (request.POST.get("unit") or "pcs").strip() or "pcs"
    discount_percent = max(0.0, min(100.0, discount_percent))

    if not name or not material or category_id <= 0 or price < 0:
        messages.error(request, "Category, item name, material specification, and valid price are required.")
        return redirect("admin_catalog")

    category = get_object_or_404(Category, id=category_id)
    Product.objects.create(
        category=category,
        name=name,
        material=material,
        unit=unit,
        price=round(price, 2),
        discount_percent=round(discount_percent, 2),
        is_active=True,
    )
    messages.success(request, f"Added item '{name}' to catalog.")
    return redirect("admin_catalog")


@admin_required
@require_POST
def admin_product_update(request, prod_id: int):
    try:
        category_id = int(request.POST.get("category_id") or 0)
        price = float(request.POST.get("price") or 0)
        discount_percent = float(request.POST.get("discount_percent") or 0)
    except ValueError:
        messages.error(request, "Invalid category, price, or discount.")
        return redirect("admin_catalog")

    name = (request.POST.get("name") or "").strip()
    material = (request.POST.get("material") or "").strip()
    unit = (request.POST.get("unit") or "pcs").strip() or "pcs"
    is_active = request.POST.get("is_active") == "1"
    discount_percent = max(0.0, min(100.0, discount_percent))

    if not name or not material or category_id <= 0 or price < 0:
        messages.error(request, "Item name, material, category, and non-negative price are required.")
        return redirect("admin_catalog")

    prod = get_object_or_404(Product, id=prod_id)
    prod.category_id = category_id
    prod.name = name
    prod.material = material
    prod.unit = unit
    prod.price = round(price, 2)
    prod.discount_percent = round(discount_percent, 2)
    prod.is_active = is_active
    prod.save()

    messages.success(request, f"Updated '{name}' (Price, Material & Discount saved).")
    return redirect("admin_catalog")


@admin_required
@require_POST
def admin_product_delete(request, prod_id: int):
    prod = get_object_or_404(Product, id=prod_id)
    pname = prod.name
    prod.delete()
    messages.info(request, f"Removed '{pname}' from catalog.")
    return redirect("admin_catalog")


# ── Admin: Staff Management ──────────────────────────────────────────


@admin_required
def admin_staff(request):
    raw_users = User.objects.annotate(quote_count=Count("quotes")).order_by("-is_superuser", "-date_joined")
    users = [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.first_name or u.username,
            "role": "admin" if u.is_superuser else "staff",
            "is_active": u.is_active,
            "quote_count": u.quote_count,
        }
        for u in raw_users
    ]
    return render(request, "admin_staff.html", {"users": users})


@admin_required
@require_POST
def admin_staff_create(request):
    username = (request.POST.get("username") or "").strip()
    full_name = (request.POST.get("full_name") or "").strip()
    password = request.POST.get("password") or ""
    role = (request.POST.get("role") or "staff").strip().lower()
    is_admin_role = role == "admin"

    if not username or not full_name:
        messages.error(request, "Username and full name are required.")
        return redirect("admin_staff")
    if " " in username:
        messages.error(request, "Username cannot contain spaces.")
        return redirect("admin_staff")
    if len(password) < 4:
        messages.error(request, "Password must be at least 4 characters.")
        return redirect("admin_staff")

    if User.objects.filter(username__iexact=username).exists():
        messages.error(request, f"Username '{username}' is already taken.")
        return redirect("admin_staff")

    User.objects.create_user(
        username=username,
        password=password,
        first_name=full_name,
        is_staff=is_admin_role,
        is_superuser=is_admin_role,
        is_active=True,
    )
    messages.success(request, f"Created {'admin' if is_admin_role else 'staff'} account '{username}' for {full_name}.")
    return redirect("admin_staff")


@admin_required
@require_POST
def admin_staff_toggle(request, user_id: int):
    if user_id == request.user.id:
        messages.error(request, "You cannot disable your own active admin account.")
        return redirect("admin_staff")

    user = get_object_or_404(User, id=user_id)
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    messages.info(request, f"Account '{user.username}' {'activated' if user.is_active else 'disabled'}.")
    return redirect("admin_staff")


@admin_required
@require_POST
def admin_staff_delete(request, user_id: int):
    if user_id == request.user.id:
        messages.error(request, "You cannot delete your own account.")
        return redirect("admin_staff")

    user = get_object_or_404(User, id=user_id)
    quote_count = user.quotes.count()
    if quote_count > 0:
        user.is_active = False
        user.save(update_fields=["is_active"])
        messages.warning(
            request,
            f"'{user.username}' has {quote_count} saved quotes, so the account was disabled instead of deleted.",
        )
        return redirect("admin_staff")

    uname = user.username
    user.delete()
    messages.info(request, f"Deleted user '{uname}'.")
    return redirect("admin_staff")
