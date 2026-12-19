from django.urls import include, path

from accounts.registration import register
from content import views

app_name = "content"

urlpatterns = [
    path("", views.home, name="home"),
    path('committee/', views.committee, name='committee'),
    path('reviewers-bank/', views.reviewer_bank, name='reviewer_bank'),
    path('quantum-yalda/', include('content.yalda_urls')),
    path('p/<str:slug>/file/', views.page_file, name='page_file'),
    path('p/<str:slug>/download/', views.page_download, name='page_download'),
    path("register/", register, name="register"),
    # <str:...> instead of <slug:...>: the built-in slug converter is ASCII-only
    # and would reject Persian page slugs.
    path("p/<str:slug>/", views.page_detail, name="page"),
]
