# KoraFacture — Phase 2

Application Django de facturation pour entrepreneurs, avec une interface mobile-first et des données persistées en SQLite. Cette phase utilise un utilisateur de démonstration unique, sans authentification ni Supabase.

## Démarrer en local

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Ouvrir http://127.0.0.1:8000/ (l'application est disponible sur `/app/`). `seed_demo` peut être relancée sans créer de doublons.

## Fonctionnalités

- Tableau de bord alimenté par les données réelles, statistiques et relances.
- Création et suivi des factures, lignes dynamiques, calcul serveur des totaux et TVA, filtres, recherche et pagination.
- Clients : recherche, fiche, historique, création, modification et archivage.
- Détail de facture, transitions de statut, paiements partiels, duplication et PDF.
- Envoi de facture par le backend email console Django.

## Vérifications

```powershell
python -m pytest
python -m ruff check .
python manage.py check
```
