from django.urls import path

from content import views

app_name = "content"

urlpatterns = [
    path("", views.home, name="home"),
    # <str:...> instead of <slug:...>: the built-in slug converter is ASCII-only
    # and would reject Persian page slugs.
    path("p/<str:slug>/", views.page_detail, name="page"),
]
