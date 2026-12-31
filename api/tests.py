import datetime

from api.fermeture import PARIS, fermeture_pronos
from api.heures_test import renseigner
import datetime

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import Evenement, Ligue, Match, Prono, Utilisateur
from api.points import calculer_points, points_ligue


class InscriptionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.donnees = {
            "pseudo": "arnaud",
            "mail": "arnaud@example.com",
            "mdp": "motdepasse_solide_123",
            "pays": "france",
        }

    def test_inscription_renvoie_token_et_utilisateur(self):
        reponse = self.client.post('/auth/inscription/', self.donnees, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.assertIn("token", reponse.data)
        self.assertIn("refresh", reponse.data)
        self.assertEqual(reponse.data["utilisateur"]["pseudo"], "arnaud")
        self.assertEqual(reponse.data["utilisateur"]["points_victoire"], 0)
        self.assertNotIn("mdp", reponse.data["utilisateur"])
        utilisateur = Utilisateur.objects.get(pseudo="arnaud")
        self.assertNotEqual(utilisateur.password, "motdepasse_solide_123")
        self.assertTrue(utilisateur.check_password("motdepasse_solide_123"))

    def test_inscription_champ_manquant(self):
        for champ in ("pseudo", "mail", "mdp", "pays"):
            donnees = {c: v for c, v in self.donnees.items() if c != champ}
            reponse = self.client.post('/auth/inscription/', donnees, format='json')
            self.assertEqual(reponse.status_code, 400, champ)
            self.assertIn("detail", reponse.data)

    def test_inscription_pseudo_deja_utilise(self):
        self.client.post('/auth/inscription/', self.donnees, format='json')
        donnees = {**self.donnees, "mail": "autre@example.com"}
        reponse = self.client.post('/auth/inscription/', donnees, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_inscription_mail_deja_utilise(self):
        self.client.post('/auth/inscription/', self.donnees, format='json')
        donnees = {**self.donnees, "pseudo": "autre"}
        reponse = self.client.post('/auth/inscription/', donnees, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_inscription_mdp_faible(self):
        reponse = self.client.post('/auth/inscription/', {**self.donnees, "mdp": "123"}, format='json')
        self.assertEqual(reponse.status_code, 400)


class ConnexionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        reponse = self.client.post('/auth/inscription/', {
            "pseudo": "arnaud",
            "mail": "arnaud@example.com",
            "mdp": "motdepasse_solide_123",
            "pays": "france",
        }, format='json')
        self.token = reponse.data["token"]

    def test_connexion_par_pseudo(self):
        reponse = self.client.post('/auth/connexion/', {
            "identifiant": "arnaud", "mdp": "motdepasse_solide_123",
        }, format='json')
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("token", reponse.data)
        self.assertEqual(reponse.data["utilisateur"]["pseudo"], "arnaud")

    def test_connexion_par_mail(self):
        reponse = self.client.post('/auth/connexion/', {
            "identifiant": "arnaud@example.com", "mdp": "motdepasse_solide_123",
        }, format='json')
        self.assertEqual(reponse.status_code, 200)

    def test_connexion_mdp_incorrect(self):
        reponse = self.client.post('/auth/connexion/', {
            "identifiant": "arnaud", "mdp": "mauvais_mdp",
        }, format='json')
        self.assertEqual(reponse.status_code, 401)
        self.assertIn("detail", reponse.data)

    def test_connexion_identifiant_inconnu(self):
        reponse = self.client.post('/auth/connexion/', {
            "identifiant": "inconnu", "mdp": "motdepasse_solide_123",
        }, format='json')
        self.assertEqual(reponse.status_code, 401)

    def test_connexion_champ_manquant(self):
        reponse = self.client.post('/auth/connexion/', {"identifiant": "arnaud"}, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_token_accede_aux_pronos(self):
        reponse = self.client.get('/pronos', HTTP_AUTHORIZATION=f"Bearer {self.token}")
        self.assertEqual(reponse.status_code, 200)

    def test_sans_token_pronos_refuse(self):
        reponse = self.client.get('/pronos')
        self.assertEqual(reponse.status_code, 401)

    def test_refresh_renvoie_nouveau_token(self):
        refresh = self.client.post('/auth/connexion/', {
            "identifiant": "arnaud", "mdp": "motdepasse_solide_123",
        }, format='json').data["refresh"]
        reponse = self.client.post('/auth/refresh/', {"refresh": refresh}, format='json')
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("token", reponse.data)


class DonneesPubliquesTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.evenement = Evenement.objects.create(
            id="ev_test", nom="Coupe du monde",
            date_debut="2026-04-01", date_fin="2026-04-05",
        )
        self.match_fini = Match.objects.create(
            id_evenement=self.evenement, tour="final", discipline="MS",
            joueur_1={"nom": "Fan Zhendong", "pays": "chn"},
            joueur_2={"nom": "Hugo Calderano", "pays": "bra"},
            resultat={"joueur_1": 4, "joueur_2": 1},
        )
        self.match_prevu = Match.objects.create(
            id_evenement=self.evenement, tour="semi_final", discipline="WS",
            joueur_1={"nom": "Sun Yingsha", "pays": "chn"},
            joueur_2={"nom": "Wang Manyu", "pays": "chn"},
            resultat={"joueur_1": 0, "joueur_2": 0},
        )

    def test_joueurs(self):
        reponse = self.client.get('/joueurs')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(len(reponse.data), 4)
        self.assertEqual(reponse.data[0]["id_joueur"], 1)
        self.assertEqual(reponse.data[0]["nom"], "Fan Zhendong")
        self.assertIn("pays", reponse.data[0])

    def test_matchs(self):
        reponse = self.client.get('/matchs')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(len(reponse.data), 2)
        fini = next(m for m in reponse.data if m["id_match"] == self.match_fini.pk)
        self.assertEqual(fini["championnat"], "Coupe du monde")
        self.assertEqual(fini["sexe"], "h")
        self.assertEqual(fini["resultat"], {"1": 4, "2": 1, "etat": "fini"})
        prevu = next(m for m in reponse.data if m["id_match"] == self.match_prevu.pk)
        self.assertEqual(prevu["sexe"], "f")
        self.assertEqual(prevu["resultat"], {"1": 0, "2": 0, "etat": "prevu"})
        self.assertEqual(fini["id_joueur_1"], 1)
        self.assertEqual(fini["id_joueur_2"], 2)

    def test_matchs_filtre_evenement(self):
        autre = Evenement.objects.create(
            id="ev_autre", nom="Autre tournoi",
            date_debut="2026-05-01", date_fin="2026-05-03",
        )
        reponse = self.client.get('/matchs', {"id_evenement": autre.id})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.data, [])

    def test_utilisateurs(self):
        self.client.post('/auth/inscription/', {
            "pseudo": "arnaud", "mail": "arnaud@example.com",
            "mdp": "motdepasse_solide_123", "pays": "france",
        }, format='json')
        reponse = self.client.get('/utilisateurs')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.data[0]["pseudo"], "arnaud")
        self.assertNotIn("mail", reponse.data[0])


class PronosTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        reponse = self.client.post('/auth/inscription/', {
            "pseudo": "arnaud", "mail": "arnaud@example.com",
            "mdp": "motdepasse_solide_123", "pays": "france",
        }, format='json')
        self.token = reponse.data["token"]
        self.id_utilisateur = reponse.data["utilisateur"]["id_utilisateur"]
        self.evenement = Evenement.objects.create(
            id="ev_test", nom="Coupe du monde",
            date_debut="2099-04-01", date_fin="2099-04-05",
        )
        self.match_prevu = Match.objects.create(
            id_evenement=self.evenement, tour="semi_final", discipline="MS",
            joueur_1={"nom": "Fan Zhendong", "pays": "chn"},
            joueur_2={"nom": "Hugo Calderano", "pays": "bra"},
            resultat={"joueur_1": 0, "joueur_2": 0},
        )
        self.match_fini = Match.objects.create(
            id_evenement=self.evenement, tour="final", discipline="MS",
            joueur_1={"nom": "Lin Shidong", "pays": "chn"},
            joueur_2={"nom": "Tomokazu Harimoto", "pays": "jpn"},
            resultat={"joueur_1": 4, "joueur_2": 2},
        )

    def test_pronos_sans_token_refuse(self):
        self.assertEqual(self.client.get('/pronos').status_code, 401)
        self.assertEqual(self.client.post('/pronos', [], format='json').status_code, 401)

    def test_get_pronos_vide(self):
        reponse = self.client.get('/pronos', HTTP_AUTHORIZATION=f"Bearer {self.token}")
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.data, [])

    def test_post_prono(self):
        reponse = self.client.post('/pronos', [
            {"id_match": self.match_prevu.pk, "score_joueur_1": 4, "score_joueur_2": 2},
        ], format='json', HTTP_AUTHORIZATION=f"Bearer {self.token}")
        self.assertEqual(reponse.status_code, 201)
        prono = reponse.data[0]
        self.assertEqual(prono["id_match"], self.match_prevu.pk)
        self.assertEqual(prono["id_utilisateur"], self.id_utilisateur)
        self.assertEqual(prono["score_joueur_1"], 4)
        self.assertIsNone(prono["reussi_victoire"])
        self.assertIsNone(prono["reussi_score"])

    def test_post_prono_mise_a_jour_sans_doublon(self):
        entetes = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        corps = [{"id_match": self.match_prevu.pk, "score_joueur_1": 3, "score_joueur_2": 4}]
        self.client.post('/pronos', corps, format='json', **entetes)
        reponse = self.client.post('/pronos', [
            {"id_match": self.match_prevu.pk, "score_joueur_1": 4, "score_joueur_2": 1},
        ], format='json', **entetes)
        self.assertEqual(reponse.status_code, 201)
        self.assertEqual(len(reponse.data), 1)
        self.assertEqual(reponse.data[0]["score_joueur_2"], 1)
        self.assertEqual(
            Prono.objects.filter(id_utilisateur=Utilisateur.objects.get(pseudo="arnaud")).count(), 1
        )

    def test_post_prono_match_fini_refuse(self):
        reponse = self.client.post('/pronos', [
            {"id_match": self.match_fini.pk, "score_joueur_1": 4, "score_joueur_2": 2},
        ], format='json', HTTP_AUTHORIZATION=f"Bearer {self.token}")
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("detail", reponse.data)

    def test_post_prono_corps_invalide(self):
        entetes = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        self.assertEqual(self.client.post('/pronos', [], format='json', **entetes).status_code, 400)
        self.assertEqual(self.client.post('/pronos', {}, format='json', **entetes).status_code, 400)
        reponse = self.client.post('/pronos', [
            {"id_match": self.match_prevu.pk},
        ], format='json', **entetes)
        self.assertEqual(reponse.status_code, 400)

    def test_ligues_de_utilisateur(self):
        utilisateur = Utilisateur.objects.get(pseudo="arnaud")
        ligue = Ligue.objects.create(nom="Bureau")
        ligue.utilisateurs.add(utilisateur)
        reponse = self.client.get('/ligues', HTTP_AUTHORIZATION=f"Bearer {self.token}")
        self.assertEqual(reponse.status_code, 200)
        # La ligue Générale, ajoutée à l'inscription, est aussi présente
        self.assertIn(
            {"id_ligue": ligue.pk, "nom": "Bureau", "utilisateurs": [utilisateur.id],
             "points": [{"id_utilisateur": utilisateur.id, "points_victoire": 0, "points_score": 0}]},
            reponse.data
        )

    def test_ligues_sans_token_refuse(self):
        self.assertEqual(self.client.get('/ligues').status_code, 401)


class GestionLiguesTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.a = self._inscrire("alice")
        self.b = self._inscrire("bruno")

    def _inscrire(self, pseudo):
        r = self.client.post('/auth/inscription/', {
            "pseudo": pseudo, "mail": f"{pseudo}@example.com",
            "mdp": "motdepasse_solide_123", "pays": "france",
        }, format='json')
        return {"HTTP_AUTHORIZATION": f"Bearer {r.data['token']}"}

    def _post(self, url, qui, corps=None):
        return self.client.post(url, corps or {}, format='json', **qui)

    def test_creer_rejoindre_quitter(self):
        r = self._post('/ligues', self.a, {"nom": "  Bureau "})
        self.assertEqual((r.status_code, r.data["nom"]), (201, "Bureau"))
        ident = r.data["id_ligue"]
        self.assertEqual(self._post(f'/ligues/{ident}/rejoindre', self.b).status_code, 200)
        liste = self.client.get('/ligues/toutes', **self.b).data
        bureau = next(l for l in liste if l["id_ligue"] == ident)
        self.assertEqual((bureau["nb_membres"], bureau["membre"]), (2, True))
        self.assertEqual(self._post(f'/ligues/{ident}/quitter', self.a).status_code, 200)
        self.assertEqual(self._post(f'/ligues/{ident}/quitter', self.b).status_code, 200)
        self.assertFalse(Ligue.objects.filter(pk=ident).exists())

    def test_refus(self):
        self.assertEqual(self._post('/ligues', self.a, {"nom": "générale"}).status_code, 400)
        self.assertEqual(self._post('/ligues', self.a, {"nom": " "}).status_code, 400)
        self.assertEqual(self._post('/ligues/999/rejoindre', self.a).status_code, 404)
        generale = Ligue.objects.get(nom="Générale")
        self.assertEqual(self._post(f'/ligues/{generale.pk}/quitter', self.a).status_code, 400)
        self.assertEqual(self.client.post('/ligues', {"nom": "Club"}, format='json').status_code, 401)


class EvenementsEtPointsTests(TestCase):
    def setUp(self):
        self.utilisateur = Utilisateur.objects.create_user("alice", "alice@example.com", "x", pays="france")
        self.evenement = Evenement.objects.create(
            id="ev", nom="Smash", date_debut="2026-04-01", date_fin="2026-04-05")

    def _prono(self, resultat, score=(4, 2)):
        match = Match.objects.create(
            id_evenement=self.evenement, tour="final", discipline="MS",
            joueur_1={"nom": "A", "pays": "chn"}, joueur_2={"nom": "B", "pays": "fra"},
            resultat={"joueur_1": resultat[0], "joueur_2": resultat[1]})
        return Prono.objects.create(id_match=match, id_utilisateur=self.utilisateur,
                                    score_joueur_1=score[0], score_joueur_2=score[1])

    def test_liste_evenements(self):
        reponse = APIClient().get('/evenements')
        self.assertEqual(reponse.data, [{"id_evenement": "ev", "nom": "Smash",
                                         "date_debut": "2026-04-01", "date_fin": "2026-04-05"}])

    def test_bareme_applique_une_seule_fois(self):
        self._prono((4, 2))               # exact : 1 + 3
        self._prono((4, 1))               # un set d'écart : 1 + 1
        self._prono((4, 0))               # deux sets d'écart : 1
        self._prono((3, 4), score=(4, 3))  # mauvais vainqueur : 0
        self.assertEqual(calculer_points(), 4)
        self.assertEqual(calculer_points(), 0)
        self.utilisateur.refresh_from_db()
        self.assertEqual((self.utilisateur.points_victoire, self.utilisateur.points_score), (3, 4))

    def test_points_ligue_depuis_sa_creation(self):
        match = self._prono((4, 2)).id_match
        match.date_heure_debut = datetime.datetime(2026, 4, 3, 14, tzinfo=datetime.timezone.utc)
        match.save()
        calculer_points()
        ligue = Ligue.objects.create(nom="Bureau")
        ligue.utilisateurs.add(self.utilisateur)
        # sans date, créée avant le match, puis après son début (évènement encore en cours)
        for heure, attendu in ((None, (1, 3)), (13, (1, 3)), (15, (0, 0))):
            ligue.date_creation = heure and match.date_heure_debut.replace(hour=heure)
            total = points_ligue(ligue)[0]
            self.assertEqual((total["points_victoire"], total["points_score"]), attendu)

    def test_score_partiel_non_note(self):
        self._prono((3, 1))
        self.assertEqual(calculer_points(), 0)

    def test_prono_ferme_apres_le_debut(self):
        client = APIClient()
        client.force_authenticate(self.utilisateur)
        match = self._prono((0, 0)).id_match
        corps = [{"id_match": match.pk, "score_joueur_1": 4, "score_joueur_2": 1}]
        for delai, code in ((1, 201), (-1, 400)):
            match.date_heure_debut = timezone.now() + datetime.timedelta(hours=delai)
            match.save()
            self.assertEqual(client.post('/pronos', corps, format='json').status_code, code)
        recu = client.get('/matchs').data[0]
        self.assertEqual(recu["resultat"]["etat"], "en cours")
        self.assertIsNotNone(recu["date_heure_debut"])


class CompteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        reponse = self.client.post('/auth/inscription/', {
            "pseudo": "arnaud", "mail": "arnaud@example.com",
            "mdp": "motdepasse_solide_123", "pays": "france",
        }, format='json')
        self.tokens = reponse.data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.tokens['token']}")

    def test_modification_du_compte(self):
        reponse = self.client.post('/utilisateur', {"pseudo": "nono", "pays": "japon"}, format='json')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(self.client.get('/utilisateur').data["pseudo"], "nono")
        self.assertEqual(reponse.data["mail"], "arnaud@example.com")

    def test_pseudo_et_mail_pris_ou_invalides(self):
        Utilisateur.objects.create_user("paul", "paul@example.com", "x", pays="france")
        for corps in ({"pseudo": "paul"}, {"mail": "PAUL@example.com"}, {"mail": "abc"}, {"pseudo": " "}):
            self.assertEqual(self.client.post('/utilisateur', corps, format='json').status_code, 400, corps)

    def test_changement_de_mot_de_passe(self):
        url = '/utilisateur/mot-de-passe'
        faux = self.client.post(url, {"ancien_mdp": "faux", "nouveau_mdp": "autre_mdp_solide_456"}, format='json')
        self.assertEqual(faux.status_code, 400)
        reponse = self.client.post(url, {"ancien_mdp": "motdepasse_solide_123",
                                         "nouveau_mdp": "autre_mdp_solide_456"}, format='json')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(self.client.get('/utilisateur').status_code, 401)  # ancien token refusé
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {reponse.data['token']}")
        self.assertEqual(self.client.get('/utilisateur').status_code, 200)


class FermeturePronosTests(TestCase):
    def setUp(self):
        # évènement qui se termine le dimanche 27 décembre 2026
        self.evenement = Evenement.objects.create(
            id="test-fermeture", nom="Test", date_debut=datetime.date(2026, 12, 23), date_fin=datetime.date(2026, 12, 27))

    def match(self, tour, debut=None):
        return Match.objects.create(
            id_evenement=self.evenement, tour=tour, discipline="MS", date_heure_debut=debut,
            joueur_1={"nom": "A"}, joueur_2={"nom": "B"}, resultat={})

    def test_echeances_sans_heure(self):
        attendu = {"quarter_final": "2026-12-26T00:00:00+01:00",
                   "1/2 finale": "2026-12-27T00:00:00+01:00",
                   "final": "2026-12-27T12:00:00+01:00"}
        for tour, date in attendu.items():
            self.assertEqual(fermeture_pronos(self.match(tour)).isoformat(), date, tour)

    def test_heure_connue_prioritaire(self):
        debut = datetime.datetime(2026, 12, 27, 15, tzinfo=datetime.timezone.utc)
        self.assertEqual(fermeture_pronos(self.match("final", debut)), debut)

    def test_heures_de_test(self):
        match = self.match("quarter_final")
        renseigner([match], datetime.datetime(2026, 12, 26, 21, tzinfo=datetime.timezone.utc))
        match.refresh_from_db()
        self.assertEqual(match.date_heure_debut.astimezone(PARIS).isoformat(), "2027-01-02T14:00:00+01:00")


class PronosJoueurTests(TestCase):
    def test_seuls_les_matchs_fermes_sont_visibles(self):
        jour = timezone.now().date()
        ev = Evenement.objects.create(id="t", nom="T", date_debut=jour, date_fin=jour)
        lecteur = Utilisateur.objects.create(pseudo="a", mail="a@x.fr", pays="france")
        joueur = Utilisateur.objects.create(pseudo="b", mail="b@x.fr", pays="france")
        ids = {}
        for nom, delta in (("ouvert", 2), ("ferme", -2)):
            m = Match.objects.create(
                id_evenement=ev, tour="final", discipline="MS", resultat={},
                joueur_1={"nom": "x"}, joueur_2={"nom": "y"},
                date_heure_debut=timezone.now() + datetime.timedelta(hours=delta))
            Prono.objects.create(id_match=m, id_utilisateur=joueur, score_joueur_1=4, score_joueur_2=1)
            ids[nom] = m.pk
        client = APIClient()
        url = f"/utilisateurs/{joueur.pk}/pronos"
        self.assertEqual(client.get(url).status_code, 401)
        client.force_authenticate(lecteur)
        self.assertEqual([l["match"]["id_match"] for l in client.get(url).data], [ids["ferme"]])
        self.assertEqual(client.get(url).data[0]["evenement"]["id_evenement"], "t")
        self.assertEqual(client.get("/utilisateurs/9999/pronos").status_code, 404)
