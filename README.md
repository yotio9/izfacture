# KoraFacture — Phase 1

Prototype Django mobile-first d'interface de facturation. Les écrans utilisent des données statiques et les actions qui affichent une confirmation sont locales au navigateur.

## Démarrer en local

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py runserver
```

Ouvrir http://127.0.0.1:8000/.

## Écrans

- Tableau de bord : statistiques, graphique d'encaissements, relances WhatsApp et dernières factures.
- Factures : recherche, filtres par statut et affichage tableau/cartes selon la taille d'écran.
- Nouvelle facture : formulaire dynamique, lignes modifiables et calcul indicatif HT/TVA/TTC.
- Détail : aperçu imprimable et chronologie statique.
- Clients : recherche, coordonnées et formulaire modal de démonstration.
- Paramètres : entreprise et options de facturation statiques.

## Composants

Navigation latérale et barre mobile, boutons, badges de statut avec libellé, cartes de statistiques, tableaux/cartes adaptatifs, champs, filtres, recherche, aperçu de facture, toast, modal et états réactifs.

Aucune base de données, authentification, persistance des formulaires, envoi réel, ni génération PDF côté serveur n'est branchée en Phase 1. Les valeurs du formulaire sont une démonstration locale.
