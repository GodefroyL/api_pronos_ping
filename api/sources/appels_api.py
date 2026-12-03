"""
Fichier pour gérer les appels à l'api externe
"""

import requests
import environ

# Récupération fichier secret
env = environ.Env()
environ.Env.read_env(".env")
CLEF_API_EXTERNE = env("CLEF_API_EXTERNE")
HEADERS = {"Authorization": f"Bearer {CLEF_API_EXTERNE}"}


def liste_evenements(annee: int) -> dict:
    """
    Récupération des évenements d'une année passée en paramètre.
    Voir https://api.tabletennisapi.com/endpoints/events
    """
    URL = f"https://api.tabletennisapi.com/v1/events?from={annee}-01-01&to={annee}-12-31&tier=1"

    liste_evt = _appel_api(URL)
    if "error" in liste_evt:
        return liste_evt

# Récupération de la liste des évenements avec les champs id, nom et date
    liste_evt_formalisee = [{"id": evt.get('id'), "nom": evt.get('name'), "date": evt.get('start_date')} for evt in liste_evt]
    return {"evenements": liste_evt_formalisee}


def rencontre(id_evt: str) -> dict:
    """
    Récupération des matchs d'un évenement passé en paramètre.
    Voir https://api.tabletennisapi.com/endpoints/event-matches
    """
    URL = f"https://api.tabletennisapi.com/v1/events/{id_evt}/matches"

    liste_rencontres = _appel_api(URL)
    if "error" in liste_rencontres:
        return liste_rencontres

    rencontres = []
    for match in liste_rencontres:
        if _analyse_match(match) != {}:
            rencontres.append(_analyse_match(match))

    return {'matches': rencontres}


def _analyse_match(match: dict) -> dict:
    """
    Analyse d'un match pour récupérer les informations nécessaires s'il est dans les tours de finales, demi-finales, quarts de finale ou huitièmes de finale.
    """
    if match.get('round') in ['final', 'semi_final', 'quarter_final', 'round_of_16']:
        return {
            'id_evenement': match.get('id_evenement'),
            'tour': match.get('tour'),
            'discipline': match.get('discipline'),
            'joueur_1': match.get('joueur_1'),
            'joueur_2': match.get('joueur_2'),
            'resultat': match.get('resultat'),
        }
    return {}


def _appel_api(url: str) -> dict:
    """
    Appel à l'api externe pour récupérer les données
    """
    response = requests.get(url, headers=HEADERS)
    if response.status_code == 200:
        return response.json().get('data', [])
    else: 
        return {"error": f"Erreur lors de l'appel à l'API : {response.status_code}"}

if __name__ == "__main__":
    annee = 2026
    id_coupe_du_monde_mixte = 'ev_fzerq2xp'
    result = rencontre(id_coupe_du_monde_mixte)
    print('nombre d\'événements récupérés :', len(result.get('evenements', [])))
    print(result)
