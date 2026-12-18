from django.urls import path

from accounts.views import StudentComingSoonView, StudentMealView

app_name = "services"

urlpatterns = [
    path(
        "lunch/",
        StudentMealView.as_view(),
        name="lunch",
    ),
    path(
        "dorm/",
        StudentComingSoonView.as_view(),
        {"service_name": "رزرو خوابگاه"},
        name="dorm",
    ),
]
