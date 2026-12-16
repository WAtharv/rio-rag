"""Authentication decorators for JSON API endpoints."""
from functools import wraps

from django.http import JsonResponse


def api_login_required(view_func):
    """Return 401 JSON instead of a login redirect for unauthenticated API calls."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse(
                {"error": "Authentication required. Please sign in to continue."},
                status=401,
            )
        return view_func(request, *args, **kwargs)

    return _wrapped
