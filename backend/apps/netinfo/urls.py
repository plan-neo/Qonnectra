"""URL routes of the network information export (mounted at ``/api/v1/netinfo/``)."""

from django.urls import path

from .views import NetworkExportView

urlpatterns = [
    path("export/", NetworkExportView.as_view(), name="netinfo-export"),
]
