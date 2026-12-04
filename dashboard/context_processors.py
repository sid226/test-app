from django.utils import timezone


def auth_metadata(request):
    user = request.user
    if not user.is_authenticated:
        return {"auth_metadata": None}

    login_at = request.session.get("login_timestamp")
    if not login_at:
        login_at = timezone.now().isoformat()
        request.session["login_timestamp"] = login_at

    return {
        "auth_metadata": {
            "username": user.get_username(),
            "display_name": user.get_full_name() or user.get_username(),
            "role": "admin" if user.is_staff else "user",
            "login_at": login_at,
        }
    }
