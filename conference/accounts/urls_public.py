"""Public authenticated account routes (profile, avatar, unified logout)."""
from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("profile/avatar/", views.profile_avatar_view, name="avatar"),
    path("profile/avatar/pending/", views.pending_avatar_view, name="pending_avatar"),
    path("logout/", views.PublicLogoutView.as_view(), name="logout"),
]
