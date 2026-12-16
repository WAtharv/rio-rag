"""JSON API URL routes for chat workspace."""
from django.urls import path

from . import views

urlpatterns = [
    path("sessions/", views.list_sessions_api, name="api_chat_sessions"),
    path("sessions/<uuid:session_id>/", views.get_session_api, name="api_chat_session_detail"),
    path("sessions/<uuid:session_id>/delete/", views.delete_session_api, name="api_chat_session_delete"),
    path("reset/", views.reset_chat_api, name="api_chat_reset"),
    path("ask/", views.ask_question_api, name="api_chat_ask"),
]
