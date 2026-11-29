from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect


def role_required(*roles):
    """Allow the view only for users whose role is in `roles`.

    Use together with @login_required (placed above this decorator).
    """

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if getattr(request.user, "role", None) not in roles:
                messages.error(request, "You do not have permission to access that page.")
                return redirect("dashboard")
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
