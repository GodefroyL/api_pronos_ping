"""Gestion chargement des données de l'API Table Tennis API dans la base de données"""

import datetime
import os
import sys
from pathlib import Path

import django

# Ajout de la racine du projet au chemin d'import pour permettre l'exécution directe du script
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from api.sources.appels_api import liste_evenements, rencontre


def main() -> None:
    """
    Fonction principale pour charger les données
    Mise à jour des matches des évenements en cours (vendredi, samedi, dimanche) et mise à jour des évenements le premier jour du mois.
    Fonction à exécuter toutes les demi-heures (cron job) pour mettre à jour les données de la base de données.
    """
    date_jour = recuperer_date()
    if date_jour.get('jour') in [4, 5, 6]:  # Vendredi, samedi, dimanche
        # recuperation de la liste des evenements depuis la base de données
        from api.models import Evenement
        evenements = Evenement.objects.all()

        for evenement in evenements:
            if evenement.date_debut <= datetime.date.fromisoformat(date_jour.get('date','')) <= evenement.date_fin: maj_match(evenement)

    elif date_jour.get('date','')[-2:] == "01":  # Premier jour du mois
        maj_evenement()
    
    elif date_jour.get('date','')[-5:] == "12-20":
        nouvelle_saison()

    # À chaque passage : un évènement peut se terminer en dehors des jours de mise à jour
    from api.points import calculer_points
    calculer_points()


# Fonction pour récupérer la date
def recuperer_date():
    """Récupération de la date du jour et du numéro du jour"""
    from datetime import datetime
    date_complete =  datetime.now().strftime("%Y-%m-%d")
    jour = datetime.today().weekday() # renvoie le numéro du jour. Vendredi, samedi, dimanche = 4,5,6
    return {"date": date_complete, "jour": jour}


def maj_match(evenement) -> None:
    """
    Mise à jour dans la base de données des matchs d'un évenement passé en paramètre.
    """
    liste_rencontres = rencontre(evenement.id)

    if "error" in liste_rencontres: return
    else: matchs = liste_rencontres.get('rencontres', [])

    for match in matchs:
        # Vérification si le match existe déjà dans la base de données
        from api.models import Match
        try:
            match_db = Match.objects.get(id_evenement=evenement, tour=match.get('tour'), discipline=match.get('discipline'), joueur_1=match.get('joueur_1'), joueur_2=match.get('joueur_2'))

            # Mise à jour du match dans la base de données
            match_db.resultat = match.get('resultat')
            if match.get('date_heure_debut'):  # ne pas effacer une heure déjà connue
                match_db.date_heure_debut = match.get('date_heure_debut')
            match_db.save()

        except Match.DoesNotExist:
            # Création du match dans la base de données
            Match.objects.create(
                id_evenement=evenement,
                tour=match.get('tour'),
                discipline=match.get('discipline'),
                joueur_1=match.get('joueur_1'),
                joueur_2=match.get('joueur_2'),
                resultat=match.get('resultat'),
                date_heure_debut=match.get('date_heure_debut')
            )


def maj_evenement() -> None:
    """
    Mise à jour dans la base de données des évenements (à faire régulièrement car les lieux donc les noms des évènements peuvent êtres mis à jour).
    """
    annee = recuperer_date().get('date','')[:4]
    liste_evenements_formalisee = liste_evenements(annee=annee).get('evenements', [])

    from api.models import Evenement
    for evenement in liste_evenements_formalisee:
        # Vérification si l'évenement existe déjà dans la base de données
        try:
            evenement_db = Evenement.objects.get(id=evenement.get('id'))
        # Mise à jour de l'évenement dans la base de données
            evenement_db.nom = evenement.get('nom')
            evenement_db.date_debut = datetime.date.fromisoformat(evenement.get('date_debut'))
            evenement_db.date_fin = datetime.date.fromisoformat(evenement.get('date_fin'))
            evenement_db.save()
        except Evenement.DoesNotExist:
            # Création de l'évenement dans la base de données
            Evenement.objects.create(
                id=evenement.get('id'),
                nom=evenement.get('nom'),
                date_debut=datetime.date.fromisoformat(evenement.get('date_debut')),
                date_fin=datetime.date.fromisoformat(evenement.get('date_fin'))
            )


def nouvelle_saison() -> None:
    """
    Fonction à exécuter le premier jour de la nouvelle saison pour créer les évenements dans la base de données.
    """
    from api.models import Evenement

# Année de la nouvelle saison = année en cours + 1
    annee = int(recuperer_date().get('date','')[:4]) + 1

    if Evenement.objects.exists() and Evenement.objects.all()[0].date_debut.year == annee: return  # Si les évenements de la nouvelle saison existent déjà dans la base de données, on ne fait rien
# Suppression des évenements de l'année précédente pour ne garder que les évenements de la nouvelle saison
    suppression_donnees_anterieures()

    liste_evenements_formalisee = liste_evenements(annee=annee).get('evenements', [])

    for evenement in liste_evenements_formalisee:
        # Création de l'évenement dans la base de données
        Evenement.objects.create(
            id=evenement.get('id'),
            nom=evenement.get('nom'),
            date_debut=evenement.get('date_debut'),
            date_fin=evenement.get('date_fin')
        )


def suppression_donnees_anterieures() -> None:
    """
    Suppression des données de l'année précédente pour ne garder que les données de la nouvelle saison.
    """
    from api.models import Evenement, Match, Prono, Utilisateur

# Suppression des évènements de l'année précédente
    Evenement.objects.all().delete()
# Suppression des pronos
    Prono.objects.all().delete()
# Suppression des matchs
    Match.objects.all().delete()
# Suppression des points des utilisateurs
    for utilisateur in Utilisateur.objects.all():
        utilisateur.points_victoire = 0
        utilisateur.points_score = 0
        utilisateur.save()


if __name__ == "__main__":
    main()