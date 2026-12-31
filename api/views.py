from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone
from django.contrib.auth.password_validation import validate_password
from rest_framework.response import Response
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from api.fermeture import fermeture_pronos
from api.models import Evenement, Ligue, Match, Prono, Utilisateur
from api.points import SETS_GAGNANTS, points_du_prono, points_ligue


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


def modifier_utilisateur(utilisateur, donnees):
    """Corps: {pseudo, mail, pays} (les champs absents ne changent pas). Retour: l'utilisateur."""
    if not isinstance(donnees, dict):
        return Response({"detail": "Corps attendu : {pseudo, mail, pays}"}, status=400)

    for champ, libelle in (("pseudo", "Pseudo"), ("mail", "Mail"), ("pays", "Pays")):
        if champ not in donnees:
            continue
        valeur = donnees[champ].strip() if isinstance(donnees[champ], str) else ""
        longueur_max = Utilisateur._meta.get_field(champ).max_length
        if not 0 < len(valeur) <= longueur_max:
            return Response({"detail": f"{libelle} : entre 1 et {longueur_max} caractères"}, status=400)
        setattr(utilisateur, champ, valeur)

    autres = Utilisateur.objects.exclude(pk=utilisateur.pk)
    if autres.filter(pseudo=utilisateur.pseudo).exists():
        return Response({"detail": "Pseudo déjà utilisé"}, status=400)
    if "mail" in donnees:
        try:
            validate_email(utilisateur.mail)
        except ValidationError:
            return Response({"detail": "Adresse mail non valide"}, status=400)
        if autres.filter(mail__iexact=utilisateur.mail).exists():
            return Response({"detail": "Mail déjà utilisé"}, status=400)

    utilisateur.save(update_fields=["pseudo", "mail", "pays"])
    return Response(serializer_utilisateur(utilisateur))


@api_view(['GET', 'POST'])
def utilisateur_connecte(requete):
    """Token requis. GET: le compte connecté. POST: le modifie (voir modifier_utilisateur)."""
    if requete.method == 'POST':
        return modifier_utilisateur(requete.user, requete.data)
    return Response(serializer_utilisateur(requete.user))


@api_view(['POST'])
def changer_mot_de_passe(requete):
    """Token requis. Corps: {ancien_mdp, nouveau_mdp}. Retour: {token, refresh, utilisateur}.

    Les tokens émis avant le changement ne sont plus valables (CHECK_REVOKE_TOKEN).
    """
    ancien = requete.data.get("ancien_mdp")
    nouveau = requete.data.get("nouveau_mdp")
    if not isinstance(ancien, str) or not isinstance(nouveau, str) or not ancien or not nouveau:
        return Response({"detail": "Champs requis : ancien_mdp, nouveau_mdp"}, status=400)
    # 400 et non 401 : l'application ne doit pas croire la session expirée
    if not requete.user.check_password(ancien):
        return Response({"detail": "Mot de passe actuel incorrect"}, status=400)
    try:
        validate_password(nouveau, user=requete.user)
    except ValidationError as erreur:
        return Response({"detail": "; ".join(erreur.messages)}, status=400)
    requete.user.set_password(nouveau)
    requete.user.save(update_fields=["password"])
    return reponse_auth(requete.user)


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
    score = max(resultat.get("joueur_1") or 0, resultat.get("joueur_2") or 0)
    return "fini" if score >= SETS_GAGNANTS else "en cours"


def etat_actuel(match):
    """Comme etat_match, mais un match dont l'heure de début est passée n'est plus « prevu »."""
    etat = etat_match(match.resultat or {})
    if etat == "prevu" and match.date_heure_debut and match.date_heure_debut <= timezone.now():
        return "en cours"
    return etat


def pronos_ouverts(match) -> bool:
    fermeture = fermeture_pronos(match)
    return etat_actuel(match) == "prevu" and (fermeture is None or timezone.now() < fermeture)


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
    fermeture = fermeture_pronos(match)
    return {
        "id_match": match.pk,
        "championnat": match.id_evenement.nom,
        "tour": match.tour,
        "sexe": "h" if match.discipline == "MS" else "f",
        "joueur_1": match.joueur_1,
        "joueur_2": match.joueur_2,
        "id_joueur_1": index_joueurs.get((match.joueur_1.get("nom"), match.joueur_1.get("pays"))),
        "id_joueur_2": index_joueurs.get((match.joueur_2.get("nom"), match.joueur_2.get("pays"))),
        "date_heure_debut": match.date_heure_debut.isoformat() if match.date_heure_debut else None,
        "fermeture_pronos": fermeture.isoformat() if fermeture else None,
        "pronos_ouverts": pronos_ouverts(match),
        "resultat": {
            "1": resultat.get("joueur_1"),
            "2": resultat.get("joueur_2"),
            "etat": etat_actuel(match),
        },
    }


@api_view(['GET'])
@permission_classes([AllowAny])
def matchs(requete):
    """Retour: [{id_match, championnat, tour, sexe, id_joueur_1, id_joueur_2, resultat}]

    Filtre optionnel : ?id_evenement=<id> pour les matchs d'un seul évènement.
    """
    _, index = index_joueurs()
    # Les 1/8 de finale ne sont pas proposés
    liste_matchs = Match.objects.select_related('id_evenement').exclude(tour='round_of_16')
    id_evenement = requete.GET.get('id_evenement', None)
    if id_evenement is not None:
        liste_matchs = liste_matchs.filter(id_evenement=id_evenement)
    return Response([serializer_match(match, index) for match in liste_matchs])


@api_view(['GET'])
@permission_classes([AllowAny])
def evenements(requete):
    """Retour: [{id_evenement, nom, date_debut, date_fin}], du plus ancien au plus récent."""
    return Response([
        {
            "id_evenement": e.pk,
            "nom": e.nom,
            "date_debut": e.date_debut.isoformat(),
            "date_fin": e.date_fin.isoformat(),
        }
        for e in Evenement.objects.order_by("date_debut", "nom")
    ])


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


def serializer_ligue(ligue):
    return {
        "id_ligue": ligue.pk,
        "nom": ligue.nom,
        "utilisateurs": list(ligue.utilisateurs.values_list("id", flat=True)),
        # La ligue générale garde les totaux de la saison (GET /utilisateurs)
        "points": None if ligue.nom == LIGUE_GENERALE else points_ligue(ligue),
    }


def creer_ligue(utilisateur, donnees):
    """Corps: {nom}. Crée la ligue et y ajoute son créateur."""
    nom = donnees.get("nom") if isinstance(donnees, dict) else None
    nom = nom.strip() if isinstance(nom, str) else ""
    longueur_max = Ligue._meta.get_field("nom").max_length
    if not 3 <= len(nom) <= longueur_max:
        return Response({"detail": f"Le nom doit faire entre 3 et {longueur_max} caractères"}, status=400)
    # Un doublon de « Générale » ferait planter get_or_create à l'inscription
    if nom.lower() == LIGUE_GENERALE.lower() or Ligue.objects.filter(nom__iexact=nom).exists():
        return Response({"detail": "Ce nom de ligue est déjà pris"}, status=400)
    ligue = Ligue.objects.create(nom=nom, date_creation=timezone.now())
    ajouter_a_ligue(utilisateur, ligue)
    return Response(serializer_ligue(ligue), status=201)


@api_view(['GET', 'POST'])
def ligues(requete):
    """Token requis.

    - GET: ligues dont l'utilisateur connecté est membre
    - POST: crée une ligue (voir creer_ligue)
    """
    if requete.method == 'POST':
        return creer_ligue(requete.user, requete.data)
    return Response([serializer_ligue(l) for l in Ligue.objects.filter(utilisateurs=requete.user)])


@api_view(['GET'])
def toutes_ligues(requete):
    """Token requis. Retour: [{id_ligue, nom, nb_membres, membre}]"""
    return Response([
        {
            "id_ligue": ligue.pk,
            "nom": ligue.nom,
            "nb_membres": len(ligue.utilisateurs.all()),
            "membre": requete.user in ligue.utilisateurs.all(),
        }
        for ligue in Ligue.objects.prefetch_related("utilisateurs").order_by("nom")
    ])


@api_view(['POST'])
def rejoindre_ligue(requete, id_ligue):
    ligue = Ligue.objects.filter(pk=id_ligue).first()
    if ligue is None:
        return Response({"detail": "Ligue inconnue"}, status=404)
    ajouter_a_ligue(requete.user, ligue)  # sans effet si déjà membre
    return Response(serializer_ligue(ligue))


@api_view(['POST'])
def quitter_ligue(requete, id_ligue):
    ligue = Ligue.objects.filter(pk=id_ligue, utilisateurs=requete.user).first()
    if ligue is None:
        return Response({"detail": "Tu ne fais pas partie de cette ligue"}, status=404)
    if ligue.nom == LIGUE_GENERALE:
        return Response({"detail": "Impossible de quitter la ligue générale"}, status=400)
    ligue.utilisateurs.remove(requete.user)
    requete.user.membre_ligue.remove(ligue)
    if not ligue.utilisateurs.exists():
        ligue.delete()  # plus aucun membre
    return Response({"id_ligue": id_ligue})


def serializer_prono(prono):
    """Format prono attendu par l'application mobile.
    reussi_victoire et reussi_score sont null tant que le match n'est pas fini.
    """
    fini = etat_match(prono.id_match.resultat or {}) == "fini"
    note = fini and prono.reussi_victoire is not None
    return {
        "id_prono": prono.pk,
        "id_match": prono.id_match_id,
        "id_utilisateur": prono.id_utilisateur_id,
        "score_joueur_1": prono.score_joueur_1,
        "score_joueur_2": prono.score_joueur_2,
        "reussi_victoire": prono.reussi_victoire if fini else None,
        "reussi_score": prono.reussi_score if fini else None,
        "points": points_du_prono(prono) if note else None,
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
        if not pronos_ouverts(match):
            return Response({"detail": f"Match {match.pk} : les pronos sont fermés"}, status=400)
        try:
            score_1 = int(prono["score_joueur_1"])
            score_2 = int(prono["score_joueur_2"])
        except (KeyError, TypeError, ValueError):
            return Response(
                {"detail": "score_joueur_1 et score_joueur_2 (entiers) requis"}, status=400
            )
        # Un vainqueur à 4 sets, et pas d'égalité
        if min(score_1, score_2) < 0 or score_1 == score_2 or max(score_1, score_2) != SETS_GAGNANTS:
            return Response({"detail": f"Score impossible : {score_1}-{score_2}"}, status=400)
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


@api_view(['GET'])
def pronos_joueur(requete, id_utilisateur):
    """Token requis. Retour: [{match, prono}] d'un joueur, du match le plus récent au plus ancien.

    Seuls les matchs dont les pronos sont fermés sont renvoyés.
    """
    if not Utilisateur.objects.filter(pk=id_utilisateur).exists():
        return Response({"detail": "Joueur inconnu"}, status=404)
    _, index = index_joueurs()
    liste = (
        Prono.objects.filter(id_utilisateur=id_utilisateur)
        .exclude(id_match__tour='round_of_16')
        .select_related('id_match__id_evenement')
        .order_by('-id_match__id_evenement__date_debut',
                  '-id_match__date_heure_debut', '-id_match_id')
    )
    return Response([
        {
            "match": serializer_match(p.id_match, index),
            "prono": serializer_prono(p),
            "evenement": {
                "id_evenement": p.id_match.id_evenement.pk,
                "nom": p.id_match.id_evenement.nom,
                "date_debut": p.id_match.id_evenement.date_debut.isoformat(),
            },
        }
        for p in liste if not pronos_ouverts(p.id_match)
    ])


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
