"""Heures fictives pour les données de test."""

import datetime

from api.fermeture import ALIAS_TOURS, PARIS, dimanche_de
from api.models import Match
from api.points import match_termine

# tour -> (jours avant le dimanche, heure de début)
HORAIRES = {"quarter_final": (1, 14), "semi_final": (0, 10), "final": (0, 15)}


def renseigner(matchs, maintenant) -> int:
    """Quarts le samedi après-midi, demies le dimanche matin, finales le dimanche après-midi.

    Matchs terminés : week-end passé ; matchs à venir : prochain week-end complet.
    """
    aujourd_hui = maintenant.astimezone(PARIS).date()
    dimanche = dimanche_de(aujourd_hui)
    # prochain dimanche dont le samedi n'est pas encore arrivé
    a_venir = aujourd_hui + datetime.timedelta(days=(6 - aujourd_hui.weekday()) % 7)
    if a_venir - datetime.timedelta(days=1) <= aujourd_hui:
        a_venir += datetime.timedelta(days=7)
    passe = dimanche if dimanche < aujourd_hui else dimanche - datetime.timedelta(days=7)

    modifies, evenements = [], {}
    for match in matchs:
        horaire = HORAIRES.get(ALIAS_TOURS.get(match.tour, match.tour))
        if horaire is None:
            continue
        jours_avant, heure = horaire
        fini = match_termine(match) or (match.resultat or {}).get("etat") == "fini"
        jour = (passe if fini else a_venir) - datetime.timedelta(days=jours_avant)
        match.date_heure_debut = datetime.datetime.combine(jour, datetime.time(heure), tzinfo=PARIS)
        modifies.append(match)
        evenements.setdefault(match.id_evenement, []).append(jour)
    Match.objects.bulk_update(modifies, ("date_heure_debut",))

    for evenement, jours in evenements.items():  # les dates de l'évènement suivent ses matchs
        if evenement.pk.startswith("test-"):
            evenement.date_debut, evenement.date_fin = min(jours), dimanche_de(max(jours))
            evenement.save(update_fields=["date_debut", "date_fin"])
    return len(modifies)
