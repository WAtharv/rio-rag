"""Root URL configuration for DocuMind."""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from documents import views as doc_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", doc_views.dashboard_page, name="dashboard"),
    path("chat/", include("chat.urls")),
    path("documents/", RedirectView.as_view(pattern_name="dashboard", permanent=False)),
    path("api/documents/", include("documents.urls")),
    path("api/chat/", include("chat.api_urls")),
]
