from django.urls import path
from .views import EvidenceListView, EvidenceUploadView, EvidenceDetailView

app_name = "evidence"

urlpatterns = [
    path("evidence/",            EvidenceListView.as_view(),  name="list"),
    path("evidence/upload/",     EvidenceUploadView.as_view(), name="upload"),
    path("evidence/<uuid:pk>/",  EvidenceDetailView.as_view(), name="detail"),
]
