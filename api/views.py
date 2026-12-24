from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from rest_framework.response import Response
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from api.models import Ligue, Match, Prono, Utilisateur


def serializer_utilisateur(utilisateur):
    """Format utilisateur attendu par l'application mobile."""
    return {
        "id_utilisateur": utilisateur.id,
        "pseudo": utilisateur.pseudo,
        "pays": utilisateur.pays,
        "mail": utilisateur.mail,
        "points_victoire": utilisateur.points_victoire,
        "points_score": utilisateur.points_score,
    }


def reponse_auth(utilisateur, statut=200):
    """Réponse commune à l'inscription et à la connexion : token JWT + utilisateur.

    Le client envoie `token` dans l'en-tête `Authorization: Bearer <token>` ;
    `refresh` permet d'obtenir un nouveau token via POST auth/refresh/.
    """
    refresh = RefreshToken.for_user(utilisateur)
    return Response({
        "token": str(refresh.access_token),
        "refresh": str(refresh),
        "utilisateur": serializer_utilisateur(utilisateur),
    }, status=statut)


LIGUE_GENERALE = "Générale"  # ligue dans laquelle tout nouvel inscrit est ajouté


def ajouter_a_ligue(utilisateur, ligue) -> None:
    """Ajoute l'utilisateur à la ligue des deux côtés de la relation ManyToMany.

    Le modèle déclare deux relations distinctes (Ligue.utilisateurs et
    Utilisateur.membre_ligue, deux tables jointes) ; les données existantes
    les remplissent des deux côtés, on les garde donc synchronisées.
    """
    ligue.utilisateurs.add(utilisateur)
    utilisateur.membre_ligue.add(ligue)


def ajouter_a_ligue_generale(utilisateur) -> None:
    """Ajoute l'utilisateur à la ligue générale (créée si elle n'existe pas)."""
    ligue, _ = Ligue.objects.get_or_create(nom=LIGUE_GENERALE)
    ajouter_a_ligue(utilisateur, ligue)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def inscription(requete):
    """Corps: {pseudo, mail, mdp, pays}. Retour: {token, refresh, utilisateur}.

    Tout nouvel inscrit est ajouté automatiquement à la ligue générale.
    """
    donnees = requete.data
    pseudo = donnees.get('pseudo')
    mail = donnees.get('mail')
    mdp = donnees.get('mdp')
    pays = donnees.get('pays')

    for champ, valeur in (('pseudo', pseudo), ('mail', mail), ('mdp', mdp), ('pays', pays)):
        if not valeur:
            return Response({"detail": f"Champ manquant : {champ}"}, status=400)

    if Utilisateur.objects.filter(pseudo=pseudo).exists():
        return Response({"detail": "Pseudo déjà utilisé"}, status=400)
    if Utilisateur.objects.filter(mail=mail).exists():
        return Response({"detail": "Mail déjà utilisé"}, status=400)
    try:
        validate_password(mdp)
    except ValidationError as erreur:
        return Response({"detail": "; ".join(erreur.messages)}, status=400)

    utilisateur = Utilisateur(
        pseudo=pseudo,
        mail=mail,
        pays=pays,
        points_victoire=0,
        points_score=0,
    )
    utilisateur.set_password(mdp)
    utilisateur.save()
    ajouter_a_ligue_generale(utilisateur)
    return reponse_auth(utilisateur, statut=201)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def connexion(requete):
    """Corps: {identifiant, mdp} (identifiant = pseudo ou mail). Retour: {token, refresh, utilisateur}."""
    identifiant = requete.data.get('identifiant')
    mdp = requete.data.get('mdp')
    if not identifiant or not mdp:
        return Response({"detail": "Champs requis : identifiant, mdp"}, status=400)

    utilisateur = (
        Utilisateur.objects.filter(pseudo=identifiant).first()
        or Utilisateur.objects.filter(mail__iexact=identifiant).first()
    )
    if utilisateur is None or not utilisateur.check_password(mdp):
        return Response({"detail": "Identifiant ou mot de passe incorrect"}, status=401)

    return reponse_auth(utilisateur)


class RafraichirTokenView(TokenRefreshView):
    """TokenRefreshView de simplejwt, avec la clé "token" attendue par le client
    (simplejwt renvoie "access")."""

    def post(self, requete, *args, **kwargs):
        reponse = super().post(requete, *args, **kwargs)
        if reponse is not None and "access" in reponse.data: reponse.data["token"] = reponse.data.pop("access") # type: ignore
        return reponse


def etat_match(resultat):
    """État du match pour l'application : prevu, en cours ou fini.

    Le JSON stocké ne contient pas d'état : un match sans score est considéré
    comme prévu, un match avec un score comme fini. Si le champ "etat" est un
    jour ajouté au JSON par la récupération des données, il fait foi.
    """
    if "etat" in resultat:
        return resultat["etat"]
    if not resultat.get("joueur_1") and not resultat.get("joueur_2"):
        return "prevu"
    return "fini"


def index_joueurs():
    """Joueurs distincts présents dans les matchs, avec un identifiant stable
    (numéro d'ordre après tri par nom puis pays).

    Retour: (liste [{id_joueur, nom, pays}], dictionnaire (nom, pays) -> id_joueur).
    """
    cles = set()
    for joueur_1, joueur_2 in Match.objects.values_list("joueur_1", "joueur_2"):
        for joueur in (joueur_1, joueur_2):
            if joueur and joueur.get("nom") is not None:
                cles.add((joueur.get("nom"), joueur.get("pays")))
    joueurs = [
        {"id_joueur": numero, "nom": nom, "pays": pays}
        for numero, (nom, pays) in enumerate(sorted(cles), start=1)
    ]
    index = {(joueur["nom"], joueur["pays"]): joueur["id_joueur"] for joueur in joueurs}
    return joueurs, index


@api_view(['GET'])
@permission_classes([AllowAny])
def joueurs(requete):
    """Retour: [{id_joueur, nom, pays}]"""
    joueurs, _ = index_joueurs()
    return Response(joueurs)


def serializer_match(match, index_joueurs):
    """Format match attendu par l'application mobile."""
    resultat = match.resultat or {}
    return {
        "id_match": match.pk,
        "championnat": match.id_evenement.nom,
        "tour": match.tour,
        "sexe": "h" if match.discipline == "MS" else "f",
        "id_joueur_1": index_joueurs.get((match.joueur_1.get("nom"), match.joueur_1.get("pays"))),
        "id_joueur_2": index_joueurs.get((match.joueur_2.get("nom"), match.joueur_2.get("pays"))),
        "resultat": {
            "1": resultat.get("joueur_1"),
            "2": resultat.get("joueur_2"),
            "etat": etat_match(resultat),
        },
    }


@api_view(['GET'])
@permission_classes([AllowAny])
def matchs(requete):
    """Retour: [{id_match, championnat, tour, sexe, id_joueur_1, id_joueur_2, resultat}]

    Filtre optionnel : ?id_evenement=<id> pour les matchs d'un seul évènement.
    """
    _, index = index_joueurs()
    liste_matchs = Match.objects.select_related('id_evenement')
    id_evenement = requete.GET.get('id_evenement', None)
    if id_evenement is not None:
        liste_matchs = liste_matchs.filter(id_evenement=id_evenement)
    return Response([serializer_match(match, index) for match in liste_matchs])


@api_view(['GET'])
@permission_classes([AllowAny])
def utilisateurs(requete):
    """Retour: [{id_utilisateur, pseudo, pays, points_victoire, points_score}] (jamais mail ni mdp)."""
    return Response([
        {
            "id_utilisateur": utilisateur.id, # type: ignore
            "pseudo": utilisateur.pseudo,
            "pays": utilisateur.pays,
            "points_victoire": utilisateur.points_victoire,
            "points_score": utilisateur.points_score,
        }
        for utilisateur in Utilisateur.objects.all()
    ])


@api_view(['GET'])
def ligues(requete):
    """Retour: [{id_ligue, nom, utilisateurs: [id_utilisateur, ...]}]
    Ligues dont l'utilisateur connecté est membre (token requis)."""
    return Response([
        {
            "id_ligue": ligue.pk,
            "nom": ligue.nom,
            "utilisateurs": list(ligue.utilisateurs.values_list("id", flat=True)),
        }
        for ligue in Ligue.objects.filter(utilisateurs=requete.user)
    ])


def serializer_prono(prono):
    """Format prono attendu par l'application mobile.
    reussi_victoire et reussi_score sont null tant que le match n'est pas fini.
    """
    fini = etat_match(prono.id_match.resultat or {}) == "fini"
    return {
        "id_prono": prono.pk,
        "id_match": prono.id_match_id,
        "id_utilisateur": prono.id_utilisateur_id,
        "score_joueur_1": prono.score_joueur_1,
        "score_joueur_2": prono.score_joueur_2,
        "reussi_victoire": prono.reussi_victoire if fini else None,
        "reussi_score": prono.reussi_score if fini else None,
    }


def enregistrer_pronos(utilisateur, donnees):
    """Corps: [{id_match, score_joueur_1, score_joueur_2}].

    Crée ou met à jour le prono de l'utilisateur pour chaque match
    (unicité id_match + utilisateur ; refuse si le match n'est plus prévu).
    Retour: la liste des pronos enregistrés.
    """
    if not isinstance(donnees, list) or not donnees:
        return Response(
            {"detail": "Corps attendu : liste de {id_match, score_joueur_1, score_joueur_2}"},
            status=400,
        )

    matches = []
    for prono in donnees:
        match = Match.objects.filter(pk=prono.get("id_match")).first()
        if match is None:
            return Response({"detail": f"Match inconnu : {prono.get('id_match')}"}, status=400)
        if etat_match(match.resultat or {}) != "prevu":
            return Response({"detail": f"Match {match.pk} : les pronos sont fermés"}, status=400)
        try:
            score_1 = int(prono["score_joueur_1"])
            score_2 = int(prono["score_joueur_2"])
        except (KeyError, TypeError, ValueError):
            return Response(
                {"detail": "score_joueur_1 et score_joueur_2 (entiers) requis"}, status=400
            )
        matches.append((match, score_1, score_2))

    for match, score_1, score_2 in matches:
        Prono.objects.update_or_create(
            id_match=match,
            id_utilisateur=utilisateur,
            defaults={
                "score_joueur_1": score_1,
                "score_joueur_2": score_2,
                "reussi_victoire": None,
                "reussi_score": None,
            },
        )

    ids_matches = [match.pk for match, _, _ in matches]
    pronos = (
        Prono.objects.filter(id_utilisateur=utilisateur, id_match__in=ids_matches)
        .select_related('id_match', 'id_utilisateur')
    )
    return Response([serializer_prono(prono) for prono in pronos], status=201)


@api_view(['GET', 'POST'])
def pronos(requete):
    """Token requis.

    - GET: liste des pronos de l'utilisateur connecté
    - POST: crée ou met à jour les pronos de l'utilisateur connecté (voir enregistrer_pronos)
    """
    if requete.method == 'POST':
        return enregistrer_pronos(requete.user, requete.data)
    pronos_utilisateur = (
        Prono.objects.filter(id_utilisateur=requete.user)
        .select_related('id_match', 'id_utilisateur')
    )
    return Response([serializer_prono(prono) for prono in pronos_utilisateur])
