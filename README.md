# Charger les données de test

Depuis le dossier `api_pronos_ping` :

```powershell
python manage.py charger_donnees_test --dry-run
python manage.py charger_donnees_test
```

Par défaut, le script lit `../pronos_ping/donnee_test`. Pour un autre emplacement,
ajouter `--dossier "C:\chemin\vers\donnee_test"`.

L'import est relançable sans créer de doublons. Les ligues et événements importés
sont préfixés par `[TEST]`. Les comptes de test utilisent les mots de passe fournis
dans les fixtures : exécuter la commande uniquement sur une base de test.
