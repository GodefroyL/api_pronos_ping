"""
Fichier pour gérer les appels à l'api externe
"""

import datetime

import environ
import requests

# Récupération fichier secret
env = environ.Env()
environ.Env.read_env(".env")
CLEF_API_EXTERNE = env("CLEF_API_EXTERNE")
HEADERS = {"Authorization": f"Bearer {CLEF_API_EXTERNE}"}


def liste_evenements(annee: int) -> dict:
    """
    Récupération des évenements d'une année passée en paramètre.
    Voir https://api.tabletennisapi.com/endpoints/events

    Dictionnaire de sortie :
    {evenements: [{
        "id":,
        "nom":,
        "date_debut":,
        "date_fin":
    }...]}
    """
    URL = f"https://api.tabletennisapi.com/v1/events?from={annee}-01-01&to={annee}-12-31&tier=1"

    liste_evt = _appel_api(URL)
    if "error" in liste_evt: return liste_evt

# Récupération de la liste des évenements avec les champs id, nom et date
    liste_evt_formalisee = [{"id": evt.get('id'), "nom": evt.get('name'), "date_debut": evt.get('start_date'), "date_fin": evt.get('end_date')} for evt in liste_evt]

    return {"evenements": liste_evt_formalisee}


def rencontre(id_evt: str) -> dict[str, list[dict]]:
    """
    Récupération des matchs d'un évenement passé en paramètre.
    Voir https://api.tabletennisapi.com/endpoints/event-matches

    Dictionnaire de sortie :
    {rencontres: [{
        'id_evenement': (ex: ev_fzerq2xp),
        'tour': tour joué (final, semi_final, quarter_final),
        'discipline': MS ou WS (simple homme ou simple femme),
        'joueur_1': {"nom", "pays"},
        'joueur_2': {"nom", "pays"},
        'resultat': {"joueur_1": (int), "joueur_2": (int)},
    }...]}

    """
    URL = f"https://api.tabletennisapi.com/v1/events/{id_evt}/matches"

    liste_rencontres = _appel_api(URL)
    if "error" in liste_rencontres: return liste_rencontres

    rencontres = []
    for match in liste_rencontres:
        if _analyse_match(match) != {}: rencontres.append(_analyse_match(match))

    return {'rencontres': rencontres}


def _analyse_match(match: dict) -> dict:
    """
    Analyse d'un match pour récupérer les informations nécessaires s'il est dans les tours de finales, demi-finales ou quarts de finale.

    Dictionnaire de sortie :
    {
        'id_evenement': match.get('id_evenement'),
        'tour': match.get('round'),
        'discipline': match.get('discipline'),
        'joueur_1': joueur_1,
        'joueur_2': joueur_2,
        'resultat': resultat,
    }
    """
    if match.get('round') in ['final', 'semi_final', 'quarter_final'] and match.get('discipline') in ['MS', 'WS']:
        joueur_1, joueur_2 = _recuperer_joueurs(match)
        resultat = _recuperer_resultat(match)

        return {
            'id_evenement': match.get('event',{'id':'inconnue'}).get('id'),
            'tour': match.get('round'),
            'discipline': match.get('discipline'),
            'joueur_1': joueur_1,
            'joueur_2': joueur_2,
            'resultat': resultat,
            'date_heure_debut': _recuperer_debut(match),
        }
    return {}


def _appel_api(url: str) -> dict:
    """
    Appel à l'api externe pour récupérer les données
    """
    response = requests.get(url, headers=HEADERS, timeout=30)
    if response.status_code == 200:
        return response.json().get('data', [])
    else: 
        return {"error": f"Erreur lors de l'appel à l'API : {response.status_code}"}


def _recuperer_joueurs(match: dict) -> list[dict[str,str]]:
    """
    Récupération des joueurs d'un match
    """
    joueurs = match.get('sides', [])
    return [{
        "nom": joueur.get('name'),
        "pays": joueur.get('country')
        } for joueur in joueurs]


def _recuperer_resultat(match: dict) -> dict[str,int]:
    score = match.get('score') or {}  # peut être null pour un match à venir
    return {"joueur_1": score.get('a') or 0, "joueur_2": score.get('b') or 0}


# Noms possibles du champ (documentation non vérifiée) : garder le bon une fois connu
CHAMPS_DEBUT = ('start_time', 'scheduled_at', 'start_at', 'starts_at', 'start_date', 'date')


def _recuperer_debut(match: dict) -> datetime.datetime | None:
    """Date et heure de début du match, ou None si l'API ne les donne pas.

    Une date sans heure est ignorée. Sans fuseau, l'heure est supposée en UTC.
    """
    for champ in CHAMPS_DEBUT:
        valeur = match.get(champ)
        if not isinstance(valeur, str) or len(valeur) <= 10:
            continue
        try:
            debut = datetime.datetime.fromisoformat(valeur)
        except ValueError:
            continue
        return debut if debut.tzinfo else debut.replace(tzinfo=datetime.timezone.utc)
    return None


if __name__ == "__main__":
    annee = 2026
    id_coupe_du_monde_mixte = 'ev_fzerq2xp'
    result = rencontre(id_coupe_du_monde_mixte)
    print('nombre d\'événements récupérés :', len(result.get('evenements', [])))
    print(result)
