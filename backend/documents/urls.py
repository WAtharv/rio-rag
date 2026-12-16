"""URL routes for document management JSON API."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.list_documents_api, name="api_documents_list"),
    path("upload/", views.upload_documents_api, name="api_documents_upload"),
    path("<uuid:doc_id>/reindex/", views.reindex_document_api, name="api_documents_reindex"),
    path("<uuid:doc_id>/", views.delete_document_api, name="api_documents_delete"),
]
