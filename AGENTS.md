# AGENTS.md — FacturePro

## Projet
SaaS de facturation pour entrepreneurs africains. Django 5, HTMX + Alpine.js,
Tailwind CSS, Supabase (Postgres + Auth), déploiement Render. Interface en français.

## Règles non négociables
- Montants en FCFA : entiers (BigIntegerField), jamais de float.
- Aucun calcul métier dans les vues ni les templates : tout passe par apps/invoices/services/.
- Le total d'une facture est toujours recalculé côté serveur.
- Chaque modèle métier a un champ `owner`. Toute requête passe par `.for_owner(user)`.
- Une facture non brouillon n'est pas modifiable.
- « En retard » est calculé (sent + due_date < today), jamais stocké.
- Mobile d'abord. Respecter les design tokens de tailwind.config.js (palette paper/ink/brand/clay).
- Ne jamais committer de secrets. Variables d'environnement via .env (voir .env.example).

## Commandes
- Lancer : `python manage.py runserver`
- Tests : `pytest`
- Lint : `ruff check .`
- Données de démo : `python manage.py seed_demo --email adresse@exemple.ci` (compte existant, environnement local uniquement)
- Build CSS : `tailwindcss -i static/src/input.css -o static/dist/output.css`

## Méthode de travail
- Une phase à la fois (voir PLAN.md). Ne pas anticiper les phases suivantes.
- Écrire les tests avec le code. Lancer `pytest` et `ruff` avant de conclure.
- Terminer chaque tâche par : fichiers modifiés, routes ajoutées, résultat des tests,
  et liste des `# TODO Phase N` laissés.
