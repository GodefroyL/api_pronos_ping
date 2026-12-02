"""
Fichier pour gérer les appels à l'api externe
"""

import requests
import environ

# Récupération fichier secret
env = environ.Env()
environ.Env.read_env(".env")
CLEF_API_EXTERNE = env("CLEF_API_EXTERNE")


def liste_evt(annee: int) -> dict:
    """
    Récupération des évenements d'une année passée en paramètre
    Voir https://api.tabletennisapi.com/endpoints/events
    """
    url = f"https://api.tabletennisapi.com/v1/events?from={annee}-01-01&to={annee}-12-31&tier=1"
    headers = {"Authorization": f"Bearer {CLEF_API_EXTERNE}"}

    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        liste_evt = response.json()
    else: 
        return {"error": f"Erreur lors de la récupération des événements : {response.status_code}"}

# Récupération de la liste des évenements avec les champs id, nom et date
    liste_evt = [{"id": evt.get('id'), "nom": evt.get('name'), "date": evt.get('start_date')} for evt in liste_evt.get('data', [])]
    return {"evenements": liste_evt}


def matches(id_evt: int) -> dict:
    """
    Récupération des matchs d'un évenement passé en paramètre
    Voir https://api.tabletennisapi.com/endpoints/event-matches
    """
    url = f"https://api.tabletennisapi.com/v1/matches?event_id={id_evt}"
    headers = {"Authorization": f"Bearer {CLEF_API_EXTERNE}"}

    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        liste_matches = response.json().get('data', [])
    else: 
        return {"error": f"Erreur lors de la récupération des matchs : {response.status_code}"}

    for match in liste_matches:
        pass

    return {}


if __name__ == "__main__":
    annee = 2027
    result = liste_evt(annee)
    print('nombre d\'événements récupérés :', len(result.get('evenements', [])))
    print(result)
