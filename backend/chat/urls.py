"""Page URL routes for chat workspace."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.chat_page, name="chat"),
]
