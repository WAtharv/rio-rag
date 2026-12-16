"""Authentication views: login, registration, and logout."""
from django.conf import settings
from django.contrib.auth import login, logout
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST

from rag.pipeline import check_rag_configuration

from .forms import DocuMindAuthenticationForm, DocuMindRegisterForm


def _safe_next_url(request: HttpRequest) -> str:
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return settings.LOGIN_REDIRECT_URL


@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def login_view(request: HttpRequest) -> HttpResponse:
    """Authenticate an existing user and redirect to their private workspace."""
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)

    form = DocuMindAuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect(_safe_next_url(request))

    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "next": request.GET.get("next", ""),
            "rag_config": check_rag_configuration(),
            "active_page": "login",
        },
    )


@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def register_view(request: HttpRequest) -> HttpResponse:
    """Register a new user account and sign them in immediately."""
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)

    form = DocuMindRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect(_safe_next_url(request))

    return render(
        request,
        "accounts/register.html",
        {
            "form": form,
            "next": request.GET.get("next", ""),
            "rag_config": check_rag_configuration(),
            "active_page": "register",
        },
    )


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    """Log out the current user and return to the login page."""
    logout(request)
    return redirect(settings.LOGOUT_REDIRECT_URL)
