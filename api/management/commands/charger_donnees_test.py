"""Importe les fixtures de pronos_ping/donnee_test dans la base de l'API."""

import hashlib
import json
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from api.heures_test import renseigner
from api.models import Evenement, Ligue, Match, Prono, Utilisateur


CHAMPS_FICHIERS = ("utilisateurs", "ligues", "joueurs", "matchs", "pari")


class Command(BaseCommand):
    help = "Charge les données de test depuis le dossier donnee_test."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dossier",
            type=Path,
            default=settings.BASE_DIR.parent / "pronos_ping" / "donnee_test",
            help="Dossier contenant les fichiers JSON (par défaut : ../pronos_ping/donnee_test).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Valide l'import sans conserver les changements en base.",
        )

    def handle(self, *args, dossier: Path, dry_run: bool, **options):
        fixtures = self._charger_fichiers(dossier)
        self._valider_fixtures(fixtures)
        resume = {
            "utilisateurs": len(fixtures["utilisateurs"]),
            "ligues": len(fixtures["ligues"]),
            "evenements": len({match["championnat"] for match in fixtures["matchs"]}),
            "matchs": len(fixtures["matchs"]),
            "pronos": len(fixtures["pari"]),
        }

        with transaction.atomic():
            self._importer(fixtures)
            if dry_run:
                transaction.set_rollback(True)

        action = "Simulation terminée (aucune donnée conservée)" if dry_run else "Import terminé"
        detail = ", ".join(f"{nombre} {nom}" for nom, nombre in resume.items())
        self.stdout.write(self.style.SUCCESS(f"{action} : {detail}."))

    def _charger_fichiers(self, dossier: Path) -> dict[str, list[dict]]:
        if not dossier.is_dir():
            raise CommandError(f"Dossier de données introuvable : {dossier}")

        fixtures = {}
        for nom in CHAMPS_FICHIERS:
            chemin = dossier / f"{nom}.json"
            try:
                with chemin.open(encoding="utf-8") as fichier:
                    donnees = json.load(fichier)
            except FileNotFoundError as erreur:
                raise CommandError(f"Fichier manquant : {chemin}") from erreur
            except json.JSONDecodeError as erreur:
                raise CommandError(f"JSON invalide dans {chemin} : {erreur}") from erreur
            if not isinstance(donnees, list) or not all(isinstance(item, dict) for item in donnees):
                raise CommandError(f"{chemin} doit contenir une liste d'objets JSON.")
            fixtures[nom] = donnees
        return fixtures

    def _valider_fixtures(self, fixtures: dict[str, list[dict]]) -> None:
        utilisateurs = {item["id_utilisateur"] for item in fixtures["utilisateurs"]}
        ligues = {item["id_ligue"] for item in fixtures["ligues"]}
        joueurs = {item["id_joueur"] for item in fixtures["joueurs"]}
        matchs = {item["id"] for item in fixtures["matchs"]}
        pronos = {item["id"] for item in fixtures["pari"]}

        if len(utilisateurs) != len(fixtures["utilisateurs"]):
            raise CommandError("Les identifiants des utilisateurs ne sont pas uniques.")
        if len(ligues) != len(fixtures["ligues"]):
            raise CommandError("Les identifiants des ligues ne sont pas uniques.")
        if len(joueurs) != len(fixtures["joueurs"]):
            raise CommandError("Les identifiants des joueurs ne sont pas uniques.")
        if len(matchs) != len(fixtures["matchs"]):
            raise CommandError("Les identifiants des matchs ne sont pas uniques.")
        if len(pronos) != len(fixtures["pari"]):
            raise CommandError("Les identifiants des pronostics ne sont pas uniques.")

        for match in fixtures["matchs"]:
            for cle in ("joueur_1", "joueur_2"):
                if match[cle] not in joueurs:
                    raise CommandError(f"Joueur inconnu ({match[cle]}) dans le match {match['id']}.")
        for prono in fixtures["pari"]:
            if prono["id_utilisateur"] not in utilisateurs:
                raise CommandError(f"Utilisateur inconnu dans le pronostic {prono['id']}.")
            if prono["id_match"] not in matchs:
                raise CommandError(f"Match inconnu dans le pronostic {prono['id']}.")
        for ligue in fixtures["ligues"]:
            for id_utilisateur in ligue["utilisateurs"]:
                if id_utilisateur not in utilisateurs:
                    raise CommandError(
                        f"Utilisateur inconnu ({id_utilisateur}) dans la ligue {ligue['id_ligue']}."
                    )
        ligues_par_utilisateur = {id_utilisateur: set() for id_utilisateur in utilisateurs}
        for ligue in fixtures["ligues"]:
            for id_utilisateur in ligue["utilisateurs"]:
                ligues_par_utilisateur[id_utilisateur].add(ligue["id_ligue"])
        for utilisateur in fixtures["utilisateurs"]:
            ligues_utilisateur = set(utilisateur.get("ligue_rejointes", []))
            ligues_declarees = ligues_par_utilisateur[utilisateur["id_utilisateur"]]
            if ligues_utilisateur != ligues_declarees:
                raise CommandError(
                    f"Les ligues du compte {utilisateur['pseudo']} ne correspondent pas aux membres des ligues."
                )

    def _importer(self, fixtures: dict[str, list[dict]]) -> None:
        pseudos = [donnees["pseudo"] for donnees in fixtures["utilisateurs"]]
        mails = [donnees["email"] for donnees in fixtures["utilisateurs"]]
        utilisateurs_existants = Utilisateur.objects.filter(
            Q(pseudo__in=pseudos) | Q(mail__in=mails)
        )
        par_pseudo = {utilisateur.pseudo: utilisateur for utilisateur in utilisateurs_existants}
        par_mail = {utilisateur.mail.lower(): utilisateur for utilisateur in utilisateurs_existants}
        utilisateurs = {}
        nouveaux_utilisateurs = []
        utilisateurs_a_maj = []

        for donnees in fixtures["utilisateurs"]:
            pseudo = donnees["pseudo"]
            mail = donnees["email"]
            utilisateur_pseudo = par_pseudo.get(pseudo)
            utilisateur_mail = par_mail.get(mail.lower())
            if (
                utilisateur_pseudo
                and utilisateur_mail
                and utilisateur_pseudo.pk != utilisateur_mail.pk
            ):
                raise CommandError(f"Conflit de pseudo et d'adresse mail pour {pseudo}.")

            utilisateur = utilisateur_pseudo or utilisateur_mail
            if utilisateur and (
                utilisateur.pseudo != pseudo or utilisateur.mail.lower() != mail.lower()
            ):
                raise CommandError(
                    f"Le compte {pseudo} ou l'adresse {mail} existe déjà avec d'autres données."
                )
            if utilisateur is None:
                utilisateur = Utilisateur(pseudo=pseudo, mail=mail)
                nouveaux_utilisateurs.append(utilisateur)
            else:
                utilisateurs_a_maj.append(utilisateur)

            utilisateur.pays = donnees["pays"]
            utilisateur.points_victoire = donnees["points_victoire"]
            utilisateur.points_score = donnees["points_score"]
            utilisateur.set_password(donnees["mdp"])
            utilisateurs[donnees["id_utilisateur"]] = utilisateur

        Utilisateur.objects.bulk_create(nouveaux_utilisateurs)
        if utilisateurs_a_maj:
            Utilisateur.objects.bulk_update(
                utilisateurs_a_maj,
                ("pays", "points_victoire", "points_score", "password"),
            )

        noms_ligues = [f"[TEST] {donnees['nom']}" for donnees in fixtures["ligues"]]
        ligues_existantes = list(Ligue.objects.filter(nom__in=noms_ligues))
        par_nom = {}
        for ligue in ligues_existantes:
            if ligue.nom in par_nom:
                raise CommandError(f"Plusieurs ligues de test portent déjà le nom {ligue.nom}.")
            par_nom[ligue.nom] = ligue

        ligues = {}
        nouvelles_ligues = []
        for donnees in fixtures["ligues"]:
            nom = f"[TEST] {donnees['nom']}"
            ligue = par_nom.get(nom)
            if ligue is None:
                ligue = Ligue(nom=nom)
                nouvelles_ligues.append(ligue)
            membres = [utilisateurs[id_utilisateur] for id_utilisateur in donnees["utilisateurs"]]
            ligues[donnees["id_ligue"]] = ligue

        Ligue.objects.bulk_create(nouvelles_ligues)
        for donnees in fixtures["ligues"]:
            membres = [utilisateurs[id_utilisateur] for id_utilisateur in donnees["utilisateurs"]]
            ligues[donnees["id_ligue"]].utilisateurs.set(membres)

        for donnees in fixtures["utilisateurs"]:
            membres = [
                ligues[id_ligue]
                for id_ligue in donnees.get("ligue_rejointes", [])
                if id_ligue in ligues
            ]
            utilisateurs[donnees["id_utilisateur"]].membre_ligue.set(membres)

        joueurs = {joueur["id_joueur"]: joueur for joueur in fixtures["joueurs"]}
        evenements = {}
        aujourd_hui = date.today()
        for nom in sorted({match["championnat"] for match in fixtures["matchs"]}):
            identifiant = f"test-{hashlib.sha256(nom.encode('utf-8')).hexdigest()[:10]}"
            nom_test = f"[TEST] {nom}"
            evenement, _ = Evenement.objects.get_or_create(
                id=identifiant,
                defaults={
                    "nom": nom_test,
                    "date_debut": aujourd_hui,
                    "date_fin": aujourd_hui,
                },
            )
            if evenement.nom != nom_test:
                raise CommandError(f"L'identifiant d'événement {identifiant} est déjà utilisé.")
            evenement.date_debut = aujourd_hui
            evenement.date_fin = aujourd_hui
            evenement.save()
            evenements[nom] = evenement

        matchs_db = {}
        index_matchs = {}
        for match_db in Match.objects.filter(id_evenement__in=evenements.values()):
            cle = self._cle_match(
                match_db.id_evenement_id,
                match_db.tour,
                match_db.discipline,
                match_db.joueur_1,
                match_db.joueur_2,
            )
            if cle in index_matchs:
                raise CommandError("Des matchs de test en double existent déjà dans la base.")
            index_matchs[cle] = match_db

        nouveaux_matchs = []
        matchs_a_maj = []
        for donnees in fixtures["matchs"]:
            evenement = evenements[donnees["championnat"]]
            joueur_1 = joueurs[donnees["joueur_1"]]
            joueur_2 = joueurs[donnees["joueur_2"]]
            discipline = "MS" if donnees["sexe"] == "h" else "WS"
            cle = self._cle_match(
                evenement.pk,
                donnees["tour"],
                discipline,
                joueur_1,
                joueur_2,
            )
            resultat_fixture = donnees["resultat"]
            resultat = {
                "joueur_1": resultat_fixture["1"],
                "joueur_2": resultat_fixture["2"],
                "etat": resultat_fixture["etat"],
            }
            match_db = index_matchs.get(cle)
            if match_db is None:
                match_db = Match(
                    id_evenement=evenement,
                    tour=donnees["tour"],
                    discipline=discipline,
                    joueur_1=joueur_1,
                    joueur_2=joueur_2,
                    resultat=resultat,
                )
                nouveaux_matchs.append(match_db)
                index_matchs[cle] = match_db
            else:
                match_db.resultat = resultat
                matchs_a_maj.append(match_db)
            matchs_db[donnees["id"]] = match_db

        Match.objects.bulk_create(nouveaux_matchs)
        if matchs_a_maj:
            Match.objects.bulk_update(matchs_a_maj, ("resultat",))
        # à chaque import : heures recalées sur la date du jour
        renseigner(list(matchs_db.values()), timezone.now())

        pronos_existants = Prono.objects.filter(
            id_match__in=matchs_db.values(),
            id_utilisateur__in=utilisateurs.values(),
        )
        index_pronos = {}
        for prono in pronos_existants:
            cle = (prono.id_match_id, prono.id_utilisateur_id)
            if cle in index_pronos:
                raise CommandError("Des pronostics de test en double existent déjà dans la base.")
            index_pronos[cle] = prono

        pronos_utilisateur = {id_utilisateur: [] for id_utilisateur in utilisateurs}
        nouveaux_pronos = []
        pronos_a_maj = []
        for donnees in fixtures["pari"]:
            utilisateur = utilisateurs[donnees["id_utilisateur"]]
            match_db = matchs_db[donnees["id_match"]]
            cle = (match_db.pk, utilisateur.pk)
            prono = index_pronos.get(cle)
            champs = {
                "score_joueur_1": donnees["score_joueur_1"],
                "score_joueur_2": donnees["score_joueur_2"],
                "reussi_victoire": donnees["reussi_victoire"],
                "reussi_score": donnees["reussi_score"],
            }
            if prono is None:
                prono = Prono(
                    id_match=match_db,
                    id_utilisateur=utilisateur,
                    **champs,
                )
                nouveaux_pronos.append(prono)
            else:
                for nom, valeur in champs.items():
                    setattr(prono, nom, valeur)
                pronos_a_maj.append(prono)
            pronos_utilisateur[donnees["id_utilisateur"]].append(prono)

        Prono.objects.bulk_create(nouveaux_pronos)
        if pronos_a_maj:
            Prono.objects.bulk_update(
                pronos_a_maj,
                ("score_joueur_1", "score_joueur_2", "reussi_victoire", "reussi_score"),
            )
        for id_utilisateur, pronos in pronos_utilisateur.items():
            utilisateurs[id_utilisateur].pronos.add(*pronos)

    @staticmethod
    def _cle_match(evenement_id, tour, discipline, joueur_1, joueur_2):
        return (
            evenement_id,
            tour,
            discipline,
            json.dumps(joueur_1, sort_keys=True, ensure_ascii=False),
            json.dumps(joueur_2, sort_keys=True, ensure_ascii=False),
        )
