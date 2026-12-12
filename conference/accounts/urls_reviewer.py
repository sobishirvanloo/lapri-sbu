from django.urls import path

from accounts import views

app_name = "reviewer"

urlpatterns = [
    path("login/", views.ReviewerLoginView.as_view(), name="login"),
    path("logout/", views.ReviewerLogoutView.as_view(), name="logout"),
    path(
        "password/change/",
        views.ReviewerPasswordChangeView.as_view(),
        name="password_change",
    ),
    path(
        "password/change/done/",
        views.PasswordResetFinishedView.as_view(
            template_name="auth/password_change_done.html"
        ),
        name="password_change_done",
    ),
    path("password/reset/", views.ReviewerPasswordResetView.as_view(), name="password_reset"),
    path(
        "password/reset/done/",
        views.PasswordResetEmailSentView.as_view(),
        name="password_reset_done",
    ),
    path(
        "password/reset/<uidb64>/<token>/",
        views.ReviewerPasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "password/reset/complete/",
        views.PasswordResetFinishedView.as_view(),
        name="password_reset_complete",
    ),
    path("", views.ReviewerDashboardView.as_view(), name="dashboard"),
]
