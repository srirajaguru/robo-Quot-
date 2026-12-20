from quotations.models import get_settings_map


def app_context(request):
    settings_map = get_settings_map()
    current_user = None
    if getattr(request, "user", None) is not None and request.user.is_authenticated:
        current_user = {
            "id": request.user.id,
            "username": request.user.username,
            "full_name": request.user.first_name or request.user.username,
            "role": "admin" if request.user.is_superuser else "staff",
        }

    return {
        "current_user": current_user,
        "app_settings": settings_map,
        "currency": settings_map.get("currency_symbol", "₹"),
    }
