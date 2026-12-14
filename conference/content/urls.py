from django.urls import path

from accounts.registration import register
from content import views

app_name = "content"

urlpatterns = [
    path("", views.home, name="home"),
    path('committee/', views.committee, name='committee'),
    path('quantum-yalda/', views.yalda, name='yalda'),
    path("register/", register, name="register"),
    # <str:...> instead of <slug:...>: the built-in slug converter is ASCII-only
    # and would reject Persian page slugs.
    path("p/<str:slug>/", views.page_detail, name="page"),
]
