# Guide de design : FacturePro

## 1. Direction artistique

**Concept : « Le carnet de commerce moderne ».** Un outil sérieux et chaleureux, pas une copie de dashboard SaaS américain. Il doit inspirer confiance (on y gère de l'argent) et rester lisible en plein soleil sur un téléphone d'entrée de gamme.

- **Ambiance** : papier crème chaud, encre sombre, un accent vert profond (argent, croissance) et une touche de terre cuite/ocre, sans clichés folkloriques.
- **Principes** : un seul geste principal par écran, chiffres très lisibles, beaucoup d'air, contraste fort, aucune décoration qui ralentit le chargement.
- **Mobile d'abord** : la majorité des utilisateurs créeront leurs factures depuis un téléphone.

## 2. Design tokens (Tailwind)

```js
// tailwind.config.js
theme: {
  extend: {
    colors: {
      paper:  { DEFAULT: '#FAF7F2', 50: '#FFFDF9', 100: '#F3EEE5', 200: '#E8E0D2' }, // fonds
      ink:    { DEFAULT: '#1B2420', 700: '#34413B', 500: '#5C6A63', 300: '#9AA6A0' }, // textes
      brand:  { DEFAULT: '#0F6B4F', 50: '#E7F4EE', 100: '#C8E6D8', 600: '#0C5841', 700: '#094632' }, // vert profond
      clay:   { DEFAULT: '#C2652A', 50: '#FBEFE6', 600: '#A4521F' }, // accent terre cuite
      ok:     '#1E8E5A',   // payée
      warn:   '#B7791F',   // en attente / envoyée
      danger: '#C0392B',   // en retard
      draft:  '#6B7A74',   // brouillon
    },
    fontFamily: {
      display: ['"Fraunces"', 'Georgia', 'serif'],        // titres, gros montants
      sans:    ['"Inter"', 'system-ui', 'sans-serif'],     // interface
      mono:    ['"JetBrains Mono"', 'ui-monospace', 'monospace'], // numéros de facture
    },
    borderRadius: { card: '14px', ctl: '10px' },
    boxShadow: {
      card: '0 1px 2px rgba(27,36,32,.06), 0 4px 16px rgba(27,36,32,.04)',
      pop:  '0 8px 32px rgba(27,36,32,.14)',
    },
  }
}
```

Règles :
- Fond de l'app `paper`, cartes en blanc `#FFFFFF` avec bordure `paper-200`.
- Contraste texte/fond ≥ 4,5:1 partout (vérifier le gris `ink-500` sur `paper`).
- Polices auto-hébergées, `font-display: swap`, uniquement les graisses utilisées (Inter 400/500/600, Fraunces 600).
- Chiffres tabulaires (`font-variant-numeric: tabular-nums`) pour tous les montants.
- Mode sombre : hors v1, mais utiliser les tokens pour l'ajouter plus tard.

## 3. Composants à construire d'abord

1. **Bouton** : primaire (vert plein), secondaire (contour), fantôme, danger. Hauteur 44 px minimum au toucher. État chargement avec spinner.
2. **Badge de statut** (pastille + texte, jamais la couleur seule) :
   - Brouillon : gris, icône crayon
   - Envoyée : ocre, icône avion en papier
   - Payée : vert, icône coche
   - En retard : rouge, icône horloge
3. **Carte de statistique** : libellé en petit, montant en `display` 28–32 px, variation ou sous-texte, mini-barre colorée à gauche.
4. **Champ de formulaire** : label au-dessus, aide dessous, erreur en rouge avec icône, focus en anneau vert 2 px.
5. **Champ montant** : suffixe « FCFA » fixe, séparateur d'espaces à la saisie, clavier numérique sur mobile (`inputmode="numeric"`).
6. **Tableau** : en-tête discret, lignes aérées, survol léger. **Sur mobile il devient une liste de cartes** (pas de défilement horizontal).
7. **État vide** : illustration SVG simple, phrase d'encouragement, un bouton d'action (« Créer votre première facture »).
8. **Toast** et **modale de confirmation** (suppression, marquer payée).
9. **Barre de recherche + filtres** sous forme de puces (Toutes, Brouillons, Envoyées, Payées, En retard).

## 4. Mise en page globale

- **Desktop (≥ 1024 px)** : sidebar fixe de 240 px à gauche (logo, Tableau de bord, Factures, Clients, Paramètres, profil en bas), contenu centré max 1200 px.
- **Mobile** : **barre de navigation basse** à 4 onglets (Accueil, Factures, Clients, Réglages) et un **bouton flottant « + Facture »** au centre, visible partout. Pas de menu hamburger.
- **Topbar** : titre de la page, recherche (desktop), bouton principal.

## 5. Page par page

### Tableau de bord
- Salutation en `display`, date du jour en dessous.
- **4 cartes** : Total facturé (ce mois), Encaissé, En attente, En retard (en rouge si > 0).
- **Graphique** : barres des encaissements sur 6 mois, léger (SVG inline ou Chart.js chargé seulement ici).
- **« À relancer »** : liste des 5 factures en retard les plus anciennes, avec un bouton **« Relancer sur WhatsApp »** en un tap. C'est le point fort du produit : transformer la facturation en encaissement.
- **Dernières factures** : 5 lignes avec badge de statut.
- Raccourci primaire « Nouvelle facture » bien visible.

### Liste des factures
- Titre, compteur, bouton « Nouvelle facture ».
- Puces de filtre par statut avec compteurs, recherche (numéro ou client), filtre de période.
- Colonnes : numéro (mono), client, date d'émission, échéance, montant, statut, menu d'actions (⋯).
- Échéance en rouge avec « en retard de 6 jours » si applicable.
- Pagination simple ou « Charger plus ».

### Créer / modifier une facture
Mise en page en **deux colonnes sur desktop** (formulaire à gauche, **aperçu en direct** à droite), en **pile sur mobile** avec un bouton « Aperçu ».
- Bloc 1 : client (liste avec recherche + « Ajouter un client » en modale), dates (émission par défaut aujourd'hui, échéance = +30 jours).
- Bloc 2 : lignes (description, quantité, prix unitaire, total de ligne calculé). Bouton « + Ajouter une ligne », suppression par ligne.
- Bloc 3 : récapitulatif sticky : Sous-total, TVA 18 % (interrupteur pour désactiver), **Total en grand**.
- Bloc 4 : notes et conditions de paiement (préremplies depuis les paramètres).
- Actions en bas fixe : « Enregistrer en brouillon » (secondaire) et « Enregistrer et envoyer » (primaire).

### Détail d'une facture
- En-tête : numéro, badge de statut, boutons : Télécharger PDF, Envoyer par email, **Envoyer par WhatsApp**, Marquer comme payée, menu (dupliquer, annuler).
- Corps : rendu fidèle du document final (logo, coordonnées émetteur et client, tableau, totaux, instructions Mobile Money).
- **Chronologie** à droite : créée, envoyée, payée (avec dates).

### Clients
- Liste en cartes : initiales dans un cercle coloré, nom, téléphone, total facturé, solde dû.
- Fiche client : coordonnées modifiables, historique de ses factures, bouton « Nouvelle facture pour ce client ».
- Appel et WhatsApp en un tap depuis le numéro.

### Paramètres
Onglets : **Entreprise** (nom, adresse, NIF, RCCM, logo avec aperçu et recadrage), **Facturation** (préfixe, TVA par défaut, délai de paiement, instructions de paiement Mobile Money/banque), **Compte** (email, mot de passe, suppression du compte).

### Document PDF
Une page A4 sobre : logo en haut à gauche, « FACTURE » en `display`, numéro en mono, bloc émetteur/client, tableau à lignes fines, totaux alignés à droite, bandeau vert fin en pied avec les instructions de paiement. Un seul accent de couleur, imprimable en noir et blanc sans perte de lisibilité.

## 6. Micro-interactions

- Total qui s'anime brièvement quand il change, sans retard perceptible.
- Confirmation visuelle (coche animée) quand une facture est marquée payée.
- Squelettes de chargement plutôt que des spinners plein écran.
- Retour tactile : état « pressé » visible sur chaque bouton.
- `prefers-reduced-motion` respecté.

## 7. Landing page (Phase 5)

- **Héros** : « Faites vos factures. Soyez payé plus vite. » avec une capture du dashboard en cadre de téléphone, bouton « Commencer gratuitement ».
- Bandeau de confiance : FCFA, TVA 18 %, Mobile Money, WhatsApp.
- 3 blocs de bénéfices avec illustrations simples, section « Comment ça marche » en 3 étapes, tarification (gratuit jusqu'à N factures/mois, puis payant), FAQ, appel à l'action final.
- Même palette et mêmes polices que l'app pour une identité cohérente.

## 8. Accessibilité et performance

- Navigation clavier complète, `aria-label` sur les icônes, focus visible.
- Badges avec texte et icône, pas seulement la couleur.
- Poids de page cible < 150 Ko hors images, icônes en SVG (Lucide ou Heroicons), images en WebP.
- Textes en français simple, ton direct (« Vous avez 3 factures en retard »), sans jargon comptable.
