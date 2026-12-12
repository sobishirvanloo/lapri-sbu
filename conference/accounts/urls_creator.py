from django.urls import path

from accounts import views

app_name = "creator"

urlpatterns = [
    path("login/", views.CreatorLoginView.as_view(), name="login"),
    path("logout/", views.CreatorLogoutView.as_view(), name="logout"),
    path(
        "password/change/",
        views.CreatorPasswordChangeView.as_view(),
        name="password_change",
    ),
    path(
        "password/change/done/",
        views.PasswordResetFinishedView.as_view(
            template_name="auth/password_change_done.html"
        ),
        name="password_change_done",
    ),
    path(
        "password/reset/",
        views.CreatorPasswordResetView.as_view(),
        name="password_reset",
    ),
    path(
        "password/reset/done/",
        views.PasswordResetEmailSentView.as_view(),
        name="password_reset_done",
    ),
    path(
        "password/reset/<uidb64>/<token>/",
        views.CreatorPasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "password/reset/complete/",
        views.PasswordResetFinishedView.as_view(),
        name="password_reset_complete",
    ),
    path("", views.CreatorDashboardView.as_view(), name="dashboard"),
]
