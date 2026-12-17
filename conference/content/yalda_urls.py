from django.urls import path

from content import yalda

urlpatterns = [
    path('', yalda.landing, name='yalda'),
    path('chess/', yalda.chess, name='yalda_chess'),
    path('chess/score/', yalda.chess_score, name='yalda_chess_score'),
    path('chess/leaderboard/', yalda.chess_leaderboard, name='yalda_chess_leaderboard'),
    path('image/<uuid:pk>/', yalda.image, name='yalda_image'),
    path('gallery/', yalda.gallery, name='yalda_gallery'),
    path('<slug:key>/gallery/', yalda.gallery, name='yalda_gallery'),
    path('<slug:key>/gallery/<uuid:pk>/', yalda.gallery, name='yalda_work'),
    path('<slug:key>/upload/', yalda.upload, name='yalda_upload'),
    path('<slug:key>/<uuid:pk>/delete/', yalda.delete, name='yalda_delete'),
    path('<slug:key>/<uuid:pk>/vote/', yalda.vote, name='yalda_vote'),
]
