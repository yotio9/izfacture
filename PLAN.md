# Plan d'implémentation : SaaS de facturation pour entrepreneurs africains

Nom de travail : **FacturePro** (à remplacer).

## 0. Décisions d'architecture

| Sujet | Choix | Pourquoi |
|---|---|---|
| Framework | Django 5.x, templates serveur | Un seul déploiement, admin intégré, sécurité par défaut |
| Interactivité | HTMX + Alpine.js | Lignes de facture dynamiques sans SPA ni build JS lourd |
| CSS | Tailwind via CLI standalone (`pytailwindcss` ou `django-tailwind`) | Pas de Node requis en prod, build simple sur Render |
| Base de données | Postgres Supabase, connexion via le **pooler** (port 6543, mode transaction) | Django se connecte en Postgres classique |
| Authentification | Supabase Auth (email/mot de passe, Google en option) | Demandé. Django vérifie le JWT Supabase |
| Stockage logo | Supabase Storage (bucket `logos`) | Évite le disque éphémère de Render |
| PDF | WeasyPrint, avec repli sur impression navigateur (CSS `@media print`) | PDF fidèle sans service externe |
| Emails | Resend ou Brevo (API) | Envoi des factures par email |
| Fichiers statiques | WhiteNoise | Pas de CDN nécessaire au départ |
| Serveur | Gunicorn | Standard Render |

**Point clé sur la sécurité des données.** Django se connecte directement à Postgres, donc les politiques RLS de Supabase ne protègent pas les requêtes Django. L'isolation entre utilisateurs doit être garantie **côté Django** :

- chaque modèle métier a un champ `owner`
- un manager `OwnedQuerySet` filtre systématiquement par utilisateur
- des tests automatisés prouvent qu'un utilisateur A ne voit jamais les données de B
- les RLS sont activées en plus, en défense en profondeur (accès refusé par défaut pour les rôles `anon` et `authenticated` de l'API publique)

**Argent.** Le FCFA (XOF) n'a pas de décimales. Tous les montants sont des **entiers** (`BigIntegerField`), jamais de float. Les arrondis TVA sont faits une seule fois, à la ligne, avec une règle documentée.

## 1. Modèle de données

**Profile** (1-1 avec l'utilisateur Supabase)
- `id` (UUID = `sub` du JWT Supabase), `email`
- `company_name`, `address`, `phone`, `logo_url`
- `nif` (identifiant fiscal), `rccm`, `iban_or_mobile_money` (texte libre pour les instructions de paiement)
- `default_vat_rate` (défaut 18), `invoice_prefix` (défaut `FAC`), `default_payment_terms_days` (défaut 30)
- `currency` (défaut `XOF`), `created_at`

**Client**
- `owner`, `name`, `email`, `phone`, `address`, `notes`
- `created_at`, `archived` (suppression logique)
- Contrainte : unicité `(owner, email)` si l'email est rempli

**Invoice**
- `owner`, `client` (PROTECT), `number` (ex. `FAC-2026-0001`)
- `issue_date`, `due_date`
- `status` : `draft`, `sent`, `paid`, `cancelled`
- `subtotal`, `vat_amount`, `total` (entiers, stockés après calcul serveur)
- `notes`, `payment_terms`
- `sent_at`, `paid_at`, `created_at`
- Unicité `(owner, number)`

**InvoiceLine**
- `invoice`, `position`, `description`, `quantity` (décimal, 2 chiffres), `unit_price` (entier), `vat_rate`, `line_total`

**Payment** (prévu dès le départ)
- `invoice`, `amount`, `method` (`cash`, `mobile_money`, `bank`, `other`), `reference`, `paid_on`
- Permet les paiements partiels

**InvoiceCounter**
- `(owner, year)` → `last_number`
- Incrémenté avec `select_for_update()` dans une transaction, pour des numéros sans trou ni doublon

**Règles métier**
- **« En retard »** n'est pas stocké : c'est un statut calculé (`status == sent and due_date < today`). Évite les tâches planifiées et les incohérences.
- Une facture envoyée devient non modifiable, sauf annulation ou avoir (v2).
- Le total est **toujours recalculé côté serveur**. Les montants envoyés par le navigateur ne sont jamais crus.

## 2. Structure du projet

```
facturepro/
├── manage.py
├── config/
│   ├── settings/{base,dev,prod}.py
│   ├── urls.py
│   └── wsgi.py
├── apps/
│   ├── accounts/      # profil, middleware JWT Supabase, login/logout
│   ├── clients/
│   ├── invoices/      # models, forms, views, services/, pdf
│   ├── dashboard/
│   ├── settings_app/  # paramètres entreprise
│   └── marketing/     # landing page
├── templates/
│   ├── base_app.html  # layout connecté (sidebar + topbar)
│   ├── base_public.html
│   └── components/    # boutons, badges de statut, cartes, tables
├── static/ (src/input.css → dist/output.css)
├── tests/
├── requirements.txt
├── render.yaml
└── .env.example
```

La logique métier (calculs, numérotation, transitions de statut) vit dans `invoices/services/`, pas dans les vues, pour être testable seule.

## 3. Routes

| Route | Rôle |
|---|---|
| `/` | Landing page (publique) |
| `/connexion`, `/inscription`, `/deconnexion`, `/mot-de-passe-oublie` | Auth |
| `/app/` | Dashboard |
| `/app/factures/` | Liste (filtres statut, client, période, recherche) |
| `/app/factures/nouvelle/` | Création |
| `/app/factures/<id>/` | Détail |
| `/app/factures/<id>/modifier/` | Édition (brouillon uniquement) |
| `/app/factures/<id>/pdf/` | Téléchargement PDF |
| `/app/factures/<id>/envoyer/` | Envoi par email → statut `sent` |
| `/app/factures/<id>/marquer-payee/` | Enregistre un paiement |
| `/app/factures/<id>/dupliquer/` | Duplication |
| `/app/clients/`, `/nouveau/`, `/<id>/`, `/<id>/modifier/` | CRUD clients |
| `/app/parametres/` | Entreprise, logo, TVA, préfixe |
| `/app/htmx/ligne-facture/` | Fragment pour ajouter une ligne |

## 4. Phases d'implémentation

Elles suivent le flux de travail prévu. Chaque phase a un **critère de fin vérifiable**.

### Phase 1 : Pages principales avec le design (voir DESIGN.md)
- Initialiser Django, Tailwind, `base_app.html` (sidebar, topbar, zone de contenu).
- Définir les design tokens (couleurs, polices, rayons, ombres) dans `tailwind.config.js`.
- Construire les composants réutilisables : badges de statut, cartes de stats, tableaux, formulaires, modales, états vides.
- Pages : dashboard, liste des factures, création/détail de facture, liste et formulaire clients, paramètres.
- Données **en dur** (fixtures statiques), sans BDD ni auth.
- **Fin** : toutes les pages se rendent, responsive mobile/tablette/desktop, fidèles au guide de design.

### Phase 2 : Interactivité et routes avec données locales
- Base SQLite locale et fixtures de démonstration (20 factures, 8 clients).
- Formulaire de facture avec lignes dynamiques (HTMX/Alpine) :
  - ajout et suppression de lignes
  - calcul en direct du sous-total, de la TVA 18 % et du total
  - formatage FCFA avec séparateur d'espaces (ex. `1 250 000 FCFA`)
- CRUD complet clients et factures, filtres, recherche, pagination.
- Transitions de statut et génération PDF.
- Service `compute_totals()` avec tests unitaires (cas limites : quantité décimale, ligne à 0, TVA mixte).
- **Fin** : toutes les routes fonctionnent, les tests de calcul passent, la numérotation est atomique.

### Phase 3 : Supabase (base et tests)
- Créer le projet Supabase, récupérer la chaîne de connexion du pooler.
- `dj-database-url`, `CONN_MAX_AGE=0` (obligatoire avec le pooler en mode transaction), `DISABLE_SERVER_SIDE_CURSORS=True`.
- Migrations Django vers Supabase. Un environnement de test séparé : second projet Supabase ou schéma dédié, **jamais la production**.
- Activer les RLS (refus par défaut) sur toutes les tables.
- Bucket Storage `logos` avec validation du type (png/jpg/webp) et de la taille (≤ 1 Mo).
- Tests d'intégration avec `pytest-django` : CRUD, contraintes d'unicité, concurrence sur la numérotation.
- **Fin** : l'app tourne sur Supabase, la suite de tests passe, les RLS sont vérifiées.

### Phase 4 : Authentification
- Inscription/connexion via l'API Supabase Auth (appel serveur), stockage du token en cookie `HttpOnly`, `Secure`, `SameSite=Lax`.
- Middleware : vérifie la signature du JWT (JWKS Supabase), expiration, `aud`. Il crée ou charge le `Profile`, et refuse l'accès à `/app/*` sans session valide.
- Rafraîchissement du token, déconnexion qui invalide le cookie.
- Vérification de l'email obligatoire avant d'accéder à l'app.
- Mot de passe oublié, limitation de débit sur la connexion.
- Tous les querysets passent par `OwnedQuerySet`.
- **Fin** : test prouvant qu'un utilisateur A reçoit 404 sur toute ressource de B (factures, clients, PDF, logo), et redirection vers la connexion sans session.

### Phase 5 : Landing page
- Sections : héros, problème, fonctionnalités, FCFA/TVA/Mobile Money, tarification, FAQ, appel à l'action.
- SEO de base : balises meta, Open Graph, `sitemap.xml`, `robots.txt`.
- Pages légales : CGU, confidentialité.
- Optimisée pour connexions lentes : images WebP, pas de dépendance JS lourde.
- **Fin** : Lighthouse ≥ 90 en performance sur mobile.

### Phase 6 : Passage de bout en bout, sécurité, déploiement
- Parcours complet : inscription → paramètres → client → facture → PDF → envoi → paiement → dashboard.
- Revue de sécurité :
  - `DEBUG=False`, `SECRET_KEY` en variable d'environnement
  - `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
  - HSTS, cookies sécurisés, `SECURE_SSL_REDIRECT`
  - CSP (Content-Security-Policy)
  - validation des uploads
  - `python manage.py check --deploy`
  - audit des dépendances (`pip-audit`)
- Journalisation d'erreurs (Sentry), pages 404/500 personnalisées.
- Déploiement Render : `render.yaml` (service web Python, build `pip install -r requirements.txt && tailwind build && collectstatic && migrate`, start `gunicorn config.wsgi`), variables d'environnement, health check.
- Retest complet sur l'URL de production.
- **Fin** : checklist de recette signée, sauvegardes Supabase vérifiées.

## 5. Spécificités marché africain (à intégrer dès la phase 1)

- **Mobile Money** : champ « instructions de paiement » affiché sur la facture (numéro Wave, Orange Money, MTN, Moov). Intégration de paiement en ligne (CinetPay, PayDunya, etc.) en v2.
- **WhatsApp** : bouton « Envoyer par WhatsApp » (lien `wa.me` avec message prérempli et lien de la facture). Souvent plus utile que l'email.
- **Mentions légales** : NIF, RCCM, régime fiscal sur la facture. En Côte d'Ivoire, vérifier les exigences de la DGI sur la facture normalisée électronique (FNE) avant de promettre la conformité fiscale.
- **Connexions lentes** : pages légères, PDF généré côté serveur, formulaires qui tolèrent la perte de connexion.
- **Multi-pays (v2)** : taux de TVA et devise configurables (XOF, XAF, GHS, NGN...). Le modèle ci-dessus le permet déjà (`currency`, `vat_rate`).

## 6. Stratégie de tests

- **Unitaires** : calculs, arrondis, numérotation, transitions de statut.
- **Intégration** : vues, formulaires, PDF, emails (backend console).
- **Sécurité** : isolation entre utilisateurs, accès sans auth, injection dans les champs texte (échappement des gabarits), upload malveillant.
- **E2E** (Playwright) : le parcours complet, sur mobile et desktop.
- **CI** : GitHub Actions lance lint (`ruff`), tests et `check --deploy` à chaque push.

## 7. Risques et points ouverts

| Risque | Mitigation |
|---|---|
| Le pooler Supabase en mode transaction casse certaines fonctions Django | `CONN_MAX_AGE=0`, curseurs côté client, tests dès la phase 3 |
| Render gratuit : mise en veille, disque éphémère | Logos sur Supabase Storage ; passer au plan payant avant le lancement |
| WeasyPrint demande des dépendances système | Prévoir un build Docker, ou se rabattre sur l'impression navigateur |
| Conformité fiscale locale | Valider avec un comptable avant de la revendiquer |
| Perte de données | Sauvegardes Supabase, export CSV/PDF par l'utilisateur |

## 8. Hors périmètre de la v1

Avoirs, devis, factures récurrentes, multi-utilisateurs par entreprise, rapports comptables, intégration de paiement en ligne, application mobile. Le modèle de données est prévu pour les accueillir sans refonte.
