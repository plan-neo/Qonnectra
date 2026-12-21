"""URL routes of the network analyses (mounted at ``/api/v1/analysis/``)."""

from django.urls import path

from .views import (
    AnalysisView,
    EpanetExportView,
    InspectionImportView,
    ValveOperatedView,
)

urlpatterns = [
    path(
        "sewer/inspection-import/",
        InspectionImportView.as_view(),
        name="analysis-inspection-import",
    ),
    path("water/epanet/", EpanetExportView.as_view(), name="analysis-epanet"),
    path(
        "water/valves/operated/",
        ValveOperatedView.as_view(),
        name="analysis-valve-operated",
    ),
    path("<str:utility>/<str:name>/", AnalysisView.as_view(), name="analysis-run"),
]
