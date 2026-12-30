"""Role-based access control decorator for views."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render


def role_required(*allowed_roles):
    """Allow only authenticated users whose role is in allowed_roles."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.role not in allowed_roles:
                return render(
                    request,
                    "accounts/403.html",
                    {
                        "required_roles": allowed_roles,
                        "current_role": request.user.get_role_display(),
                    },
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator
