# KoraFacture - Phase 4

Application Django de facturation pour entrepreneurs, interface mobile-first et donnees persistees localement ou sur PostgreSQL Supabase. Supabase Auth gere les comptes ; les sessions web utilisent des cookies HttpOnly verifies par Django.

## Démarrer en local avec SQLite

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate

python manage.py runserver
```

Laisser `DATABASE_URL` vide pour SQLite. Configurer `SUPABASE_URL`, `SUPABASE_ANON_KEY` et `SUPABASE_SERVICE_ROLE_KEY` dans `.env`, puis ouvrir http://127.0.0.1:8000/inscription. Confirmer l'adresse email avant de se connecter. Pour charger les donnees d'exemple apres creation du compte : `python manage.py seed_demo --email votre@email`. Le fichier `.env` ne doit jamais etre commite.

## Base de données Supabase

Renseigner les variables de `.env` avec les URL de **développement** et de la base de **test séparée**. `DATABASE_URL` utilise le pooler Supabase en mode transaction (port 6543) ; les connexions PostgreSQL exigent SSL, avec connexions persistantes désactivées et curseurs côté serveur désactivés. `DIRECT_DATABASE_URL` utilise une connexion directe ou le pooler en mode session (port 5432) pour les migrations :

```powershell
$env:DJANGO_SETTINGS_MODULE = "korafacture.settings.dev"
$env:DJANGO_MIGRATE = "1"
python manage.py migrate
Remove-Item Env:DJANGO_MIGRATE
```

Les tests locaux utilisent SQLite en mémoire et ignorent les URL Supabase du fichier `.env`. La suite d'intégration PostgreSQL sur `TEST_DATABASE_URL` est reportée ; ne lancez pas de tests sur les URL Supabase de développement ou de production.

## Row Level Security

Les migrations activent la RLS sur les tables Django du schéma `public` et retirent les privilèges des rôles Supabase `anon` et `authenticated` lorsqu'ils existent. Aucune politique n'est créée : l'application n'utilise pas l'API REST Supabase et son rôle PostgreSQL privilégié contourne la RLS. L'isolation des utilisateurs reste appliquée par Django avec `OwnedQuerySet.for_owner(user)`.

Après chaque migration, vérifier qu'aucune table publique n'est oubliée :

```powershell
$env:DJANGO_MIGRATE = "1"
python manage.py migrate
Remove-Item Env:DJANGO_MIGRATE
python manage.py check_rls
```

## Stockage des logos

Le stockage local est utilisé avec SQLite. Sur Supabase, renseigner `SUPABASE_URL` et `SUPABASE_SERVICE_ROLE_KEY`, définir `LOGO_STORAGE_BACKEND=supabase`, puis exécuter `python manage.py setup_storage`. Le bucket `logos` est public uniquement en lecture ; les écritures et suppressions passent par le serveur.

## Fonctionnalités

- Tableau de bord, clients, factures, paiements partiels, filtres et recherche.
- Génération PDF et envoi via le backend email console Django.
- Donnees de demonstration idempotentes pour un compte existant avec `python manage.py seed_demo --email adresse` (desactive quand `DEBUG=False`).

## Vérifications

```powershell
python -m pytest
python -m ruff check .
python manage.py makemigrations --check
python manage.py check
```
- Inscription, confirmation email, connexion, r?cup?ration de mot de passe et d?connexion via Supabase Auth.
# izfacture
