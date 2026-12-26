"""Donne une heure de début aux matchs de test qui n'en ont pas."""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from api.heures_test import renseigner
from api.models import Match


class Command(BaseCommand):
    help = "Renseigne l'heure de début des matchs de test (évènements « test-... »)."

    def add_arguments(self, parser):
        parser.add_argument("--tous", action="store_true",
                            help="Tous les matchs, pas seulement les évènements « test-... » "
                                 "(à n'utiliser que si toute la base est fictive).")

    @transaction.atomic
    def handle(self, *args, tous: bool, **options):
        matchs = Match.objects.filter(date_heure_debut__isnull=True).select_related("id_evenement")
        if not tous:
            matchs = matchs.filter(id_evenement__id__startswith="test-")
        nombre = renseigner(list(matchs), timezone.now())
        self.stdout.write(self.style.SUCCESS(f"{nombre} match(s) mis à jour."))
