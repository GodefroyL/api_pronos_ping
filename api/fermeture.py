"""Heure de fermeture des pronos d'un match.

Heure de début connue : les pronos ferment au début du match.
Heure inconnue (joueurs pas encore fixés) : échéance selon le tour, heure de Paris,
sur le week-end de fin de l'évènement.
"""

import datetime
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")

# tour -> (jours avant le dimanche, heure)
ECHEANCES = {
    "quarter_final": (1, 0),   # samedi 0 h
    "semi_final": (0, 0),      # dimanche 0 h
    "final": (0, 12),          # dimanche 12 h
}
# libellés des données de test
ALIAS_TOURS = {"1/4 finale": "quarter_final", "1/2 finale": "semi_final", "finale": "final"}


def dimanche_de(jour: datetime.date) -> datetime.date:
    """Dimanche le plus proche : celui du week-end de fin d'un évènement."""
    ecart = (6 - jour.weekday()) % 7
    return jour + datetime.timedelta(days=ecart if ecart <= 3 else ecart - 7)


def fermeture_pronos(match) -> datetime.datetime | None:
    """Date à partir de laquelle les pronos sont refusés (None : pas d'échéance connue)."""
    if match.date_heure_debut:
        return match.date_heure_debut
    echeance = ECHEANCES.get(ALIAS_TOURS.get(match.tour, match.tour))
    if echeance is None:
        return None
    jours_avant, heure = echeance
    jour = dimanche_de(match.id_evenement.date_fin) - datetime.timedelta(days=jours_avant)
    return datetime.datetime.combine(jour, datetime.time(heure), tzinfo=PARIS)
