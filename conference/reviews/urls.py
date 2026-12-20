from django.urls import path

from reviews import shared, views

app_name = "reviews"

urlpatterns = [
    path('shared/<slug:kind>/enter/', shared.login, name='shared_login'),
    path('shared/<slug:kind>/exit/', shared.logout, name='shared_logout'),
    path('shared/<slug:kind>/', shared.index, name='shared_index'),
    path('shared/<slug:kind>/<int:pk>/', shared.submit, name='shared_form'),
    path("oral/", views.OralListView.as_view(), name="oral_list"),
    path("oral/<int:pk>/", views.OralDetailView.as_view(), name="oral_detail"),
    path("poster/", views.PosterListView.as_view(), name="poster_list"),
    path("poster/<int:pk>/", views.PosterDetailView.as_view(), name="poster_detail"),
    path("paper/<int:pk>/download/", views.PaperDownloadView.as_view(), name="paper_download"),
    path("print/<int:pk>/", views.ReviewPrintView.as_view(), name="print"),
]
