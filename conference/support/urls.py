"""URL routes for ticketing, live chat and the support-agent portal."""
from django.urls import path

from support import views

app_name = "support"

urlpatterns = [
    path("contact/", views.contact, name="contact"),
    path("chat/history/", views.chat_history, name="chat_history"),
    path("chat/send/", views.chat_send, name="chat_send"),
    path("support/agent-avatar/<str:token>/", views.agent_avatar, name="agent_avatar"),
    path("support/login/", views.SupportLoginView.as_view(), name="login"),
    path("support/logout/", views.SupportLogoutView.as_view(), name="logout"),
    path(
        "support/password/change/",
        views.SupportPasswordChangeView.as_view(),
        name="password_change",
    ),
    path("support/", views.panel, name="panel"),
    path("support/api/tickets/", views.api_tickets, name="api_tickets"),
    path("support/api/tickets/<int:pk>/", views.api_ticket_detail, name="api_ticket_detail"),
    path("support/api/rooms/", views.api_rooms, name="api_rooms"),
    path("support/api/rooms/<int:pk>/", views.api_room_detail, name="api_room_detail"),
    path("support/api/rooms/<int:pk>/claim/", views.api_claim, name="api_claim"),
    path("support/api/rooms/<int:pk>/close/", views.api_close, name="api_close"),
    path("support/api/rooms/<int:pk>/ban/", views.api_ban, name="api_ban"),
]
