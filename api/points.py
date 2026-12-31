"""Notation des pronos une fois les matchs terminés, et attribution des points."""

from django.db import transaction
from django.db.models import F

from api.fermeture import PARIS, fermeture_pronos
from api.models import Prono, Utilisateur

POINTS_VAINQUEUR = 1     # bon vainqueur
POINTS_SCORE_EXACT = 3   # en plus, si le score est exact
POINTS_SCORE_PROCHE = 1  # en plus, si bon vainqueur et un seul set d'écart avec le score réel
SETS_GAGNANTS = 4        # tous les matchs se jouent en 4 sets gagnants


def match_termine(match) -> bool:
    resultat = match.resultat or {}
    score_1, score_2 = resultat.get("joueur_1") or 0, resultat.get("joueur_2") or 0
    return score_1 != score_2 and max(score_1, score_2) >= SETS_GAGNANTS


def points_du_score(prono) -> int:
    """Points de score d'un prono déjà noté : exact, à un set près, ou rien."""
    if prono.reussi_score:
        return POINTS_SCORE_EXACT
    if not prono.reussi_victoire:
        return 0
    resultat = prono.id_match.resultat
    ecart = (abs(prono.score_joueur_1 - resultat["joueur_1"])
             + abs(prono.score_joueur_2 - resultat["joueur_2"]))
    return POINTS_SCORE_PROCHE if ecart == 1 else 0


def points_du_prono(prono) -> int:
    return POINTS_VAINQUEUR * bool(prono.reussi_victoire) + points_du_score(prono)


def joue_depuis(match, date) -> bool:
    """Match commencé à partir de `date`.

    Heure inconnue : l'échéance des pronos du tour en tient lieu, sinon la fin de l'évènement.
    """
    debut = fermeture_pronos(match)
    if debut is None:
        return match.id_evenement.date_fin >= date.astimezone(PARIS).date()
    return debut >= date


def points_ligue(ligue) -> list:
    """Points des membres sur les matchs commencés depuis la création de la ligue.

    Retour: [{id_utilisateur, points_victoire, points_score}], un élément par membre.
    """
    totaux = {
        id_membre: {"id_utilisateur": id_membre, "points_victoire": 0, "points_score": 0}
        for id_membre in ligue.utilisateurs.values_list("id", flat=True)
    }
    pronos = Prono.objects.filter(
        id_utilisateur__in=totaux, reussi_victoire__isnull=False
    ).select_related("id_match")
    if ligue.date_creation:
        pronos = pronos.select_related("id_match__id_evenement")
    for prono in pronos:
        if ligue.date_creation and not joue_depuis(prono.id_match, ligue.date_creation):
            continue
        total = totaux[prono.id_utilisateur_id]
        total["points_victoire"] += POINTS_VAINQUEUR * prono.reussi_victoire
        total["points_score"] += points_du_score(prono)
    return list(totaux.values())


@transaction.atomic
def calculer_points() -> int:
    """Note les pronos pas encore notés des matchs terminés. Relançable sans double comptage.

    Retour: nombre de pronos notés.
    """
    notes = 0
    a_noter = (
        Prono.objects.select_for_update()
        .filter(reussi_victoire__isnull=True)
        .select_related("id_match")
    )
    for prono in a_noter:
        match = prono.id_match
        if not match_termine(match):
            continue
        score_1, score_2 = match.resultat["joueur_1"], match.resultat["joueur_2"]
        prono.reussi_victoire = (prono.score_joueur_1 > prono.score_joueur_2) == (score_1 > score_2)
        prono.reussi_score = (prono.score_joueur_1, prono.score_joueur_2) == (score_1, score_2)
        prono.save(update_fields=["reussi_victoire", "reussi_score"])
        Utilisateur.objects.filter(pk=prono.id_utilisateur_id).update(
            points_victoire=F("points_victoire") + POINTS_VAINQUEUR * prono.reussi_victoire,
            points_score=F("points_score") + points_du_score(prono),
        )
        notes += 1
    return notes
