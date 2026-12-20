from django.urls import path

from reviews import shared

app_name = "reviews"

urlpatterns = [
    path('shared/<slug:kind>/enter/', shared.login, name='shared_login'),
    path('shared/<slug:kind>/exit/', shared.logout, name='shared_logout'),
    path('shared/<slug:kind>/suggest/', shared.suggest, name='shared_suggest'),
    path('shared/<slug:kind>/', shared.index, name='shared_index'),
    path('shared/<slug:kind>/<int:pk>/', shared.submit, name='shared_form'),
]
