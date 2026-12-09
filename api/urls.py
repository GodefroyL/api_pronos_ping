from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

urlpatterns = [
    path('auth/inscription/', view=views.inscription, name='inscription'),
    path('auth/connexion/', view=views.connexion, name='connexion'),
    path('auth/refresh/', views.RafraichirTokenView.as_view(), name='rafraichir'),
    path('joueurs', views.joueurs, name='joueurs'),
    path('matchs', views.matchs, name='matchs'),
    path('utilisateurs', views.utilisateurs, name='utilisateurs'),
    path('ligues', views.ligues, name='ligues'),
    path('pronos', views.pronos, name='pronos'),
]
