from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Evenement, Ligue, Match, Prono, Utilisateur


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
            date_debut="2026-04-01", date_fin="2026-04-05",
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
        self.assertEqual(reponse.data, [
            {"id_ligue": ligue.pk, "nom": "Bureau", "utilisateurs": [utilisateur.id]},
        ])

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
