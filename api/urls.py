from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

urlpatterns = [
    path('auth/inscription/', view=views.inscription, name='inscription'),
    path('auth/connexion/', view=views.connexion, name='connexion'),
    path('auth/refresh/', views.RafraichirTokenView.as_view(), name='rafraichir'),
    path('joueurs', views.joueurs, name='joueurs'),
    path('evenements', views.evenements, name='evenements'),
    path('matchs', views.matchs, name='matchs'),
    path('utilisateurs', views.utilisateurs, name='utilisateurs'),
    path('utilisateurs/<int:id_utilisateur>/pronos', views.pronos_joueur, name='pronos_joueur'),
    path('utilisateur', views.utilisateur_connecte, name='utilisateur_connecte'),
    path('utilisateur/mot-de-passe', views.changer_mot_de_passe, name='changer_mot_de_passe'),
    path('ligues', views.ligues, name='ligues'),
    path('ligues/toutes', views.toutes_ligues, name='toutes_ligues'),
    path('ligues/<int:id_ligue>/rejoindre', views.rejoindre_ligue, name='rejoindre_ligue'),
    path('ligues/<int:id_ligue>/quitter', views.quitter_ligue, name='quitter_ligue'),
    path('pronos', views.pronos, name='pronos'),
]
