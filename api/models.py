from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models


class UtilisateurManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, pseudo, mail, password=None, **champs_supplementaires):
        if not pseudo:
            raise ValueError("Le pseudo est obligatoire")
        utilisateur = self.model(
            pseudo=pseudo, mail=self.normalize_email(mail), **champs_supplementaires
        )
        utilisateur.set_password(password)
        utilisateur.save(using=self._db)
        return utilisateur

    def create_superuser(self, pseudo, mail, password=None, **champs_supplementaires):
        champs_supplementaires.setdefault("is_staff", True)
        champs_supplementaires.setdefault("is_superuser", True)
        return self.create_user(pseudo, mail, password, **champs_supplementaires)


class Utilisateur(AbstractBaseUser, PermissionsMixin):
    # password et last_login sont fournis par AbstractBaseUser
    pseudo = models.CharField(max_length=50, unique=True)
    mail = models.EmailField(unique=True)
    pays = models.CharField(max_length=20)
    points_victoire = models.IntegerField(default=0)
    points_score = models.IntegerField(default=0)
    pronos = models.ManyToManyField('Prono')
    membre_ligue = models.ManyToManyField('Ligue')
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    USERNAME_FIELD = "pseudo"
    REQUIRED_FIELDS = ["mail", "pays"]

    objects = UtilisateurManager()

    def __str__(self):
        return self.pseudo


class Match(models.Model):
    id_evenement = models.ForeignKey('Evenement', on_delete=models.CASCADE)
    tour = models.CharField(max_length=15)
    date_heure_debut = models.DateTimeField(null=True, blank=True)
    discipline = models.CharField(max_length=2)
    joueur_1 = models.JSONField()
    joueur_2 = models.JSONField()
    resultat = models.JSONField()

class Prono(models.Model):
    id_match = models.ForeignKey('Match', on_delete=models.CASCADE)
    id_utilisateur = models.ForeignKey('Utilisateur', on_delete=models.CASCADE)
    score_joueur_1 = models.IntegerField()
    score_joueur_2 = models.IntegerField()
    reussi_victoire = models.BooleanField(null=True)
    reussi_score = models.BooleanField(null=True)

class Ligue(models.Model):
    nom = models.CharField(max_length=100)
    utilisateurs = models.ManyToManyField('Utilisateur')
    # Vide (ligue générale, ligues déjà existantes) : toute la saison compte
    date_creation = models.DateTimeField(null=True, blank=True)

class Evenement(models.Model):
    id = models.CharField(max_length=20, primary_key=True)
    nom = models.CharField(max_length=100)
    date_debut = models.DateField()
    date_fin = models.DateField()
