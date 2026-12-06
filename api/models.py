from django.db import models


class Match(models.Model):
    id_evenement = models.ForeignKey('Evenement', on_delete=models.CASCADE)
    tour = models.CharField(max_length=6)
    discipline = models.CharField(max_length=2)
    joueur_1 = models.JSONField()
    joueur_2 = models.JSONField()
    resultat = models.JSONField()

class Prono(models.Model):
    id_match = models.ForeignKey('Match', on_delete=models.CASCADE)
    id_utilisateur = models.ForeignKey('Utilisateur', on_delete=models.CASCADE)
    score_joueur_1 = models.IntegerField()
    score_joueur_2 = models.IntegerField()
    reussi_victoire = models.BooleanField()
    reussi_score = models.BooleanField()

class Utilisateur(models.Model):
    pronos = models.ManyToManyField('Prono')
    points_victoire = models.IntegerField()
    points_score = models.IntegerField()
    membre_ligue = models.ManyToManyField('Ligue')
    pays = models.CharField(max_length=10)
    pseudo = models.CharField(max_length=50)
    mail = models.EmailField()
    # mdp à voir avec auth managment

class Ligue(models.Model):
    nom = models.CharField(max_length=100)
    utilisateurs = models.ManyToManyField('Utilisateur')
    # à voir pour mdp

class Evenement(models.Model):
    id = models.CharField(max_length=20, primary_key=True)
    nom = models.CharField(max_length=100)
    date_debut = models.DateField()
    date_fin = models.DateField()
