from django.urls import path
from .views import CaseListView, CaseCreateView, CaseDetailView

app_name = "investigations"

urlpatterns = [
    path("cases/",           CaseListView.as_view(),   name="list"),
    path("cases/create/",    CaseCreateView.as_view(), name="create"),
    path("cases/<uuid:pk>/", CaseDetailView.as_view(), name="detail"),
]
