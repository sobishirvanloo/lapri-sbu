from django.urls import path

from accounts import views

app_name = "professor"

service_page = views.ProfessorPageView.as_view(template_name="professor/service.html")

urlpatterns = [
    path("", views.ProfessorDashboardView.as_view(), name="dashboard"),
    path("login/", views.ProfessorLoginView.as_view(), name="login"),
    path("logout/", views.ProfessorLogoutView.as_view(), name="logout"),
    path("lunch/", views.ProfessorPageView.as_view(template_name="professor/meal.html"), name="lunch"),
    path("dorm/", service_page, {"service_name": "اسکان"}, name="dorm"),
    path(
        "password/change/",
        views.ProfessorPasswordChangeView.as_view(),
        name="password_change",
    ),
    path(
        "password/change/done/",
        views.ProfessorPageView.as_view(template_name="auth/password_change_done.html"),
        name="password_change_done",
    ),
    path("password/reset/", views.ProfessorPasswordResetView.as_view(), name="password_reset"),
    path(
        "password/reset/done/",
        views.PasswordResetEmailSentView.as_view(),
        name="password_reset_done",
    ),
    path(
        "password/reset/<uidb64>/<token>/",
        views.ProfessorPasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "password/reset/complete/",
        views.PasswordResetFinishedView.as_view(),
        name="password_reset_complete",
    ),
]
