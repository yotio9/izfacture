# KoraFacture — Phase 3

Application Django de facturation pour entrepreneurs, interface mobile-first et données persistées localement ou sur PostgreSQL Supabase. L'utilisateur de démonstration reste actif ; l'authentification Supabase est prévue en Phase 4.

## Démarrer en local avec SQLite

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Laisser `DATABASE_URL` vide pour SQLite. Ouvrir http://127.0.0.1:8000/ (l'application est disponible sur `/app/`). Le fichier `.env` contient uniquement les paramètres locaux et ne doit jamais être committé.

## Base de données Supabase

Renseigner les variables de `.env` avec les URL de **développement** et de la base de **test séparée**. `DATABASE_URL` utilise le pooler Supabase en mode transaction (port 6543) ; les connexions PostgreSQL exigent SSL, avec connexions persistantes désactivées et curseurs côté serveur désactivés. `DIRECT_DATABASE_URL` utilise une connexion directe ou le pooler en mode session (port 5432) pour les migrations :

```powershell
$env:DJANGO_SETTINGS_MODULE = "korafacture.settings.dev"
$env:DJANGO_MIGRATE = "1"
python manage.py migrate
Remove-Item Env:DJANGO_MIGRATE
```

Ne lancez les tests d'intégration que sur `TEST_DATABASE_URL`, jamais sur la base de développement ou de production. Les vérifications doivent refuser toute URL de test qui correspond à une URL de développement.

## Fonctionnalités

- Tableau de bord, clients, factures, paiements partiels, filtres et recherche.
- Génération PDF et envoi via le backend email console Django.
- Données de démonstration idempotentes avec `python manage.py seed_demo`.

## Vérifications

```powershell
python -m pytest
python -m ruff check .
python manage.py makemigrations --check
python manage.py check
```
