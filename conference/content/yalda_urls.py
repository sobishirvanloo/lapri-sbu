from django.urls import path
from django.views.generic import RedirectView

from content import yalda

urlpatterns = [
    path('', yalda.landing, name='yalda'),
    path('opto-mouse-maze/', yalda.chess, name='yalda_chess'),
    path('opto-mouse-maze/start/', yalda.chess_start, name='yalda_chess_start'),
    path('opto-mouse-maze/pause/', yalda.chess_pause, name='yalda_chess_pause'),
    path('opto-mouse-maze/score/', yalda.chess_score, name='yalda_chess_score'),
    path('opto-mouse-maze/leaderboard/', yalda.chess_leaderboard, name='yalda_chess_leaderboard'),
    path('opto-mouse-maze/replay/<int:level>/', yalda.chess_replay, name='yalda_chess_replay'),
    path('opto-mouse-maze/standings/', yalda.chess_standings, name='yalda_chess_standings'),
    path('leader-avatar/<str:token>/', yalda.leader_avatar, name='yalda_leader_avatar'),
    path('chess/', RedirectView.as_view(pattern_name='content:yalda_chess', permanent=False)),
    path('image/<uuid:pk>/', yalda.image, name='yalda_image'),
    path('gallery/', yalda.gallery, name='yalda_gallery'),
    path('<slug:key>/gallery/', yalda.gallery, name='yalda_gallery'),
    path('<slug:key>/gallery/<uuid:pk>/', yalda.gallery, name='yalda_work'),
    path('<slug:key>/upload/', yalda.upload, name='yalda_upload'),
    path('<slug:key>/<uuid:pk>/delete/', yalda.delete, name='yalda_delete'),
    path('<slug:key>/<uuid:pk>/vote/', yalda.vote, name='yalda_vote'),
]
