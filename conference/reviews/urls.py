from django.urls import path

from reviews import views

app_name = "reviews"

urlpatterns = [
    path("oral/", views.OralListView.as_view(), name="oral_list"),
    path("oral/<int:pk>/", views.OralDetailView.as_view(), name="oral_detail"),
    path("poster/", views.PosterListView.as_view(), name="poster_list"),
    path("poster/<int:pk>/", views.PosterDetailView.as_view(), name="poster_detail"),
    path("paper/<int:pk>/download/", views.PaperDownloadView.as_view(), name="paper_download"),
    path("print/<int:pk>/", views.ReviewPrintView.as_view(), name="print"),
]
