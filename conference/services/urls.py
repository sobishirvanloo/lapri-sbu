from django.urls import path

from accounts.views import StudentComingSoonView

app_name = "services"

urlpatterns = [
    path(
        "lunch/",
        StudentComingSoonView.as_view(),
        {"service_name": "رزرو ناهار"},
        name="lunch",
    ),
    path(
        "dorm/",
        StudentComingSoonView.as_view(),
        {"service_name": "رزرو خوابگاه"},
        name="dorm",
    ),
]
