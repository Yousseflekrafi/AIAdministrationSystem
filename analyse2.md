# MAFORGEX POS — Visite de l'interface, page par page

Ce document décrit **ce que l'on voit à l'écran** : la disposition, les boutons,
les onglets, les colonnes, les champs et les fenêtres de chaque page. Il ne
détaille pas les règles métier (voir `analyse.md`).

Pour chaque page : l'URL, le fichier qui la dessine, puis sa description de
haut en bas.

> Établi par lecture des vues le 2026-10-27. Les boutons qui dépendent d'un
> droit (permission) n'apparaissent que pour les utilisateurs qui l'ont.

---

## Sommaire

1. [Le gabarit commun à toutes les pages](#1-le-gabarit-commun-à-toutes-les-pages)
2. [Écrans de connexion](#2-écrans-de-connexion)
3. [Caisse](#3-caisse)
4. [Produits (7 onglets)](#4-produits-7-onglets)
5. [Ventes (2 onglets)](#5-ventes-2-onglets)
6. [Documents (4 onglets)](#6-documents-4-onglets)
7. [Achats (2 onglets)](#7-achats-2-onglets)
8. [Charges (5 onglets)](#8-charges-5-onglets)
9. [Rapports (7 onglets)](#9-rapports-7-onglets)
10. [Gestion (menu déroulant)](#10-gestion-menu-déroulant)
11. [Compte, notifications](#11-compte-notifications)
12. [Documents imprimés](#12-documents-imprimés)
13. [Pages d'erreur](#13-pages-derreur)
14. [Où modifier quoi](#14-où-modifier-quoi)

---

## 1. Le gabarit commun à toutes les pages

Toutes les pages d'administration partagent le même squelette,
défini dans `resources/views/backend/master.blade.php`.

```
┌────────────────────────────────────────────────────────────────────────────────────┐
│ ① BANDEAU (couleur de marque)                                                      │
│ [Logo MAFORGEX POS]  Caisse  Produits  Ventes  Documents  Achats  Charges          │
│  slogan               Rapports  Gestion ▾          [🔔] [Fr ▾] [👤 Mr Admin ▾]      │
├────────────────────────────────────────────────────────────────────────────────────┤
│ ② BARRE D'ONGLETS de la section active (fond clair)                                │
│   ☰ Liste des produits   + Nouveau produit   Importer …   Retraits …   …           │
├────────────────────────────────────────────────────────────────────────────────────┤
│ ③ EN-TÊTE DE PAGE                                                                  │
│   Produits › Liste des produits                       (fil d'Ariane)               │
│   Liste des produits                                  [ + Ajouter un produit ]     │
│   Gérez votre catalogue, vos prix et vos stocks.      (sous-titre) (boutons)       │
├────────────────────────────────────────────────────────────────────────────────────┤
│ ④ BARRE DE FILTRES                                                                 │
│   [🔍 Rechercher…            ] [Filtre 1 ▾] [Filtre 2 ▾]   [Excel] [Imprimer]      │
├────────────────────────────────────────────────────────────────────────────────────┤
│ ⑤ TABLEAU                                                                          │
│   ☐ | # | … colonnes …                                       | Actions ▾           │
│   ☐ | 1 | …                                                  | [Actions ▾]         │
│                                       pagination  ‹ 1 2 3 ›                        │
└────────────────────────────────────────────────────────────────────────────────────┘
```

### ① Le bandeau (top bar) — `layouts/topnav.blade.php`

- **À gauche** : le logo et le nom du site (« MAFORGEX POS ») avec le
  slogan dessous (« Solutions pour les professionnels… »). Un clic mène à la Caisse.
  Logo, nom et slogan se règlent dans *Gestion › Paramètres généraux › Infos du site* ;
  la couleur du bandeau dans *Couleurs du site*.
- **Au centre, les 8 boutons de section** (icône Font Awesome + libellé) :

  | # | Bouton | Icône | Mène à |
  |---|---|---|---|
  | 1 | **Caisse** | caisse enregistreuse | l'écran de vente |
  | 2 | **Produits** | boîte | Liste des produits |
  | 3 | **Ventes** | facture | Liste des ventes |
  | 4 | **Documents** | feuille | Devis |
  | 5 | **Achats** | chariot | Liste des achats |
  | 6 | **Charges** | facture-dollar | Charges du mois |
  | 7 | **Rapports** | graphique | Résumé des ventes |
  | 8 | **Gestion ▾** | engrenage | menu déroulant (voir §10) |

  Le bouton de la section courante est surligné (fond plus clair, comme
  « Produits » sur la capture). Un bouton n'apparaît que si l'utilisateur a au
  moins un droit dans la section. S'il n'a pas le droit au premier onglet, le
  bouton mène au premier onglet autorisé.
- **À droite, trois pastilles** :
  - **🔔 Cloche** : un badge rouge indique le nombre de notifications non lues
    (« 9+ » au-delà de 9). Le clic ouvre un menu avec les notifications non lues,
    « Tout marquer comme lu » et « Voir toutes les notifications ». Sous 1024 px,
    le clic ouvre directement la page Notifications.
  - **Fr ▾** : choix de langue (Français / العربية). En arabe, toute la page
    passe de droite à gauche.
  - **Avatar + nom ▾** : « Mon profil » et « Déconnexion » (en rouge).
- **Mobile (< 992 px)** : les 8 boutons disparaissent derrière un bouton
  « burger » (☰). Il ouvre un tiroir latéral avec la liste des sections, la langue
  et le nom de l'utilisateur, ainsi qu'une croix pour fermer.

### ② La barre d'onglets (sub-nav) — `layouts/subnav.blade.php`

Elle s'affiche sous le bandeau **seulement si la section a au moins 2 onglets
visibles**. Chaque onglet a une icône Tabler (au trait) et un libellé. L'onglet
actif est souligné d'un trait de couleur.
Le contenu des onglets vient de `layouts/nav-map.php`.

Nombre d'onglets par section : Caisse 0 · Produits 7 · Ventes 2 · Documents 4 ·
Achats 2 · Charges 5 · Rapports 7 · Gestion : selon la sous-section choisie.

### ③ L'en-tête de page — `components/page-header.blade.php`

- **Fil d'Ariane** en petit (« Produits › Liste des produits ») : les étapes
  précédentes sont des liens, la dernière est du texte.
- **Titre** en gros (h1).
- **Sous-titre** gris en dessous.
- **Boutons d'action à droite** (le plus souvent un bouton plein « + Ajouter … »).

### ④ La barre de filtres — `components/filter-bar.blade.php`

- Un grand **champ de recherche** avec une loupe.
- 0 à 2 **listes déroulantes** de filtre (statut, type…).
- Les boutons **Excel** et **Imprimer**, qui exportent toutes les lignes filtrées
  sans la case à cocher, l'image ni les actions.

### ⑤ Le tableau (DataTables)

- **Colonne de cases à cocher** à gauche (seulement si l'utilisateur peut
  supprimer), avec une case « Tout sélectionner » dans l'en-tête. Cocher des
  lignes fait apparaître une **barre d'actions** pour supprimer la sélection.
- Les en-têtes sont **triables** (flèches ▲▼).
- Les montants n'affichent pas « DH » dans les cellules : le symbole est dans
  l'en-tête, par exemple « Prix (DH) ».
- **Statuts en pastilles** : pastille verte « ● Actif », pastille rouge « ● Inactif »…
- **Bouton « Actions ▾ »** en bout de ligne, qui ouvre un petit menu
  (Modifier, Supprimer…).
- Pagination en bas.

### Fenêtres de confirmation

Une suppression, une annulation ou une validation ouvre une fenêtre modale
(SweetAlert) avec un titre, une explication et deux boutons. Celui qui confirme
une action destructrice est rouge.

---

## 2. Écrans de connexion

Fichiers : `resources/views/frontend/authentication/`. Ces écrans ont leur propre
thème (`maforgex-pos-auth-theme.css`, Bootstrap 5).

| Page | URL | Ce qu'on voit |
|---|---|---|
| **Connexion** | `/login` | Deux colonnes : à gauche une **photo** (un vendeur à la caisse), à droite le **logo**, le titre « Connexion » et la phrase « Bon retour ! … ». Champs **E-mail** et **Mot de passe** (avec un œil pour afficher ou masquer), case « Se souvenir de moi », lien « Mot de passe oublié », bouton **Se connecter**. Un sélecteur de langue est en haut. |
| **Inscription** | `/sign-up` | Même mise en page, avec un formulaire de création de compte. |
| **Mot de passe oublié** | `/forget-password` | Champ e-mail et bouton pour recevoir un code. |
| **Code reçu** | `/new-password` | Saisie du code OTP, avec un lien pour renvoyer le code. |
| **Nouveau mot de passe** | `/password-reset` | Nouveau mot de passe et confirmation. |
| **Code de connexion** | `login-otp` | Saisie d'un code envoyé par e-mail. |

Sous 1200 px, la photo disparaît et le formulaire prend toute la largeur.

---

## 3. Caisse

**URL** `/admin/cart` · **Vue** `backend/cart/index.blade.php` · **Composant React**
`resources/js/components/Pos.jsx` (+ `Cart.jsx`, `CutomerSelect.jsx`,
`AddCustomerModal.jsx`, `PaymentMethodSelect.jsx`).

Cette page n'a ni onglets ni en-tête : elle occupe **tout l'écran** sous le bandeau.

```
┌──────────────────────────────────────────────────────┬─────────────────────────────┐
│ Produits                                             │ Client                      │
│ [🔍 Chercher un produit...] [▮▮ Scanner ou saisir...] │ [Client de passage ▾] [+]  │
│ [Toutes les catégories ▾]  [Toutes les marques ▾]    │                             │
│                                                      │ Panier · 3 ligne(s)         │
│ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐          │  Produit A   [−] 2 [+]  🗑  │
│ │ img  │ │ img  │ │ img  │ │ img  │ │ img  │          │  Produit B   [−] 1 [+]  🗑  │
│ │ Nom  │ │ Nom  │ │ Nom  │ │ Nom  │ │ Nom  │          │  [Vider le panier]          │
│ │ Prix │ │ Prix │ │ Prix │ │ Prix │ │ Prix │          │ ─────────────────────────── │
│ │Stock │ │Stock │ │Stock │ │Stock │ │Stock │          │ Sous-total          …       │
│ │[Ajou]│ │[Ajou]│ │[Ajou]│ │[Ajou]│ │[Ajou]│          │ Remise [   ] ☐ Sans centimes│
│ └──────┘ └──────┘ └──────┘ └──────┘ └──────┘          │ TOTAL À PAYER       …       │
│              … défilement infini …                   │ Montant reçu [      ]       │
│                                                      │ Mode de paiement [Espèces ▾]│
│                                                      │ Monnaie rendue : …          │
│                                                      │ [      ENCAISSER       ]    │
└──────────────────────────────────────────────────────┴─────────────────────────────┘
```

**Colonne de gauche : les produits**
- Le titre « Produits », puis trois éléments :
  - le champ **« Chercher un produit… »** (recherche par nom) ;
  - le champ **« Code-barres »** (« Scanner ou saisir… »), où une douchette tape
    le code ; l'indicateur « Scanner prêt » montre qu'il écoute ;
  - les listes **Catégorie** (« Toutes les catégories ») et **Marque**
    (« Toutes les marques »).
- Sur petit écran, un bouton **« Filtres »** replie les filtres.
- **Grille de cartes produit** : l'image, le nom, le prix, une pastille de stock
  (« En stock : 12 », ou « Stock faible : 3 » en orange à 5 ou moins), une
  mention « Dans le panier : 2 » quand il y en a, et le bouton **Ajouter**. Il
  devient « Indisponible » et grisé quand tout le stock est déjà dans le panier.
- Nombre de colonnes selon la largeur d'écran : 6 dès 1920 px, 5 dès 1440,
  4 dès 1200, 2 entre 900 et 1200 (panier à droite), 3 dès 600, 2 dès 350,
  1 grande carte en dessous.
- **États vides** : « Aucun produit trouvé », « Aucun produit ne correspond à
  « … » » avec un bouton **Effacer les filtres**, ou « Impossible de charger les
  produits » avec un bouton **Réessayer**. Pendant le chargement : « Chargement… ».

**Colonne de droite : le panneau panier** (420 px, ou 360 px sur écran moyen)
- **Client** : une liste déroulante avec recherche (par défaut « Client de
  passage ») et un bouton **Ajouter un client**. Ce bouton ouvre une
  fenêtre avec le **type de client** (Personnel / Professionnel / Entreprise),
  puis Nom, Téléphone, Adresse et, selon le type, les champs société (raison
  sociale, ICE, RC, IF…). Boutons : Annuler, Enregistrer.
- **Panier · N ligne(s)** : chaque ligne montre le nom, le prix, les boutons
  **−** et **+**, un champ de quantité modifiable (« Stock disponible : … » au
  survol) et une corbeille **Retirer**. Si la quantité dépasse le stock, une
  alerte « Stock insuffisant » propose « Utiliser le maximum (n) ». Panier vide :
  « Le panier est vide. »
- Le bouton **Vider le panier** demande une confirmation (« :count article(s)
  seront retirés du panier »).
- **Totaux** : Sous-total, champ **Remise**, case **« Sans centimes »** (remise
  automatique des centimes), puis **Total à payer** en gros.
- Le champ **Montant reçu** et la liste **Mode de paiement** (Espèces, Carte,
  Chèque, Virement, Autre).
- Selon le montant reçu, la ligne **Reste à payer** ou **Monnaie rendue : …**.
- Le grand bouton **ENCAISSER**. Il ouvre une confirmation qui récapitule
  Total à payer, Montant reçu, Monnaie à rendre et Reste à payer, puis affiche
  « Encaissement en cours… » et ouvre le **ticket de caisse**.

**Sur mobile (< 900 px)** : le panneau panier devient un **tiroir qui monte du
bas de l'écran**. Une barre fixe en bas affiche « N art. — total » et un bouton
**Panier**. Le tiroir a un bouton **Réduire** et se ferme avec Échap.

> ⚠ Recharger cette page vide le panier de l'utilisateur.

---

## 4. Produits (7 onglets)

Barre d'onglets : **☰ Liste des produits · + Nouveau produit · Importer des
produits · Retraits de stock · Catégories · Marques · Unités** (comme sur
la capture).

### 4.1 Liste des produits — `/admin/products` · `products/index.blade.php`

- **En-tête** : « Liste des produits », sous-titre « Gérez votre catalogue, vos
  prix et vos stocks. », bouton **+ Ajouter un produit**.
- **Filtres** : la recherche « Rechercher un produit ou une référence… », la liste
  **Tous les statuts / Actif / Inactif**, la liste **Tous les produits / Expirés
  en stock**, puis **Excel** et **Imprimer**.
- **Colonnes** : ☐ · # · *image* (une vignette « No image available » s'il n'y
  en a pas) · **Nom** · **Prix (DH)** · **Stock** · **Créé le** · **Statut** ·
  **Actions**.
  - Le prix remisé s'affiche au-dessus et l'ancien prix **barré** en dessous
    (ex. 191,84 / ~~436,00~~).
  - Le stock est suivi de l'unité (« 7 pcs », « 1 kg », « 3 box », « 0 L ») et
    d'un badge **« Expiré »** quand la date est passée.
  - Le statut est une pastille **● Actif** verte ou **● Inactif** rouge.
- **Menu Actions ▾** : **Retirer du stock** (si le stock est supérieur à 0),
  **Modifier**, **Supprimer**.
- **Fenêtre « Retirer du stock »** (`products/partials/write-off-modal.blade.php`) :
  le nom du produit et son stock, le **Type** (Expiré / Endommagé), la
  **Quantité** avec un bouton « Tout le stock », un **Motif** obligatoire, puis
  Annuler et Valider.

### 4.2 Nouveau produit / Modifier le produit — `products/create|edit.blade.php`

Deux cartes côte à côte (empilées sur mobile).

| Carte gauche « Informations générales » | Carte droite « Prix et autres détails » |
|---|---|
| Nom * | Prix de vente (DH) * |
| SKU * (le code-barres) | Prix d'achat (DH) * |
| Marque * (liste avec recherche) | TVA (%) : « Taux par défaut (20 %) », 20, 14, 10, 7, 0, avec la note « Le prix de vente est TTC » |
| Catégorie * (liste avec recherche) | Type de remise (Fixe / Pourcentage) |
| Unité * | Montant de la remise |
| Description | Date d'expiration |
| | Image du produit (zone de dépôt avec aperçu, PNG/JPG/WebP ≤ 2 Mo) |
| | Interrupteur **Actif** |

Boutons en bas : **Annuler** et **Enregistrer**. En modification, le
sous-titre affiche le nom du produit.

### 4.3 Importer des produits — `products/import.blade.php`

Le titre « Importer des produits », avec le sous-titre « Ajoutez plusieurs produits à partir d'un fichier Excel ».
La page est découpée en **étapes numérotées** : d'abord **« Télécharger le modèle »**
(bouton **Télécharger le modèle Excel**), ensuite une **zone de dépôt de fichier** avec un
bouton **Parcourir**, puis les boutons Annuler et Importer.

### 4.4 Retraits de stock — `/admin/stock-write-offs` · `stock-write-offs/index.blade.php`

Le titre « Retraits de stock », avec le sous-titre « Historique des sorties de stock pour produit
expiré ou endommagé ».
- **Filtres** : la recherche « Produit, référence, motif… », la liste **Type de
  retrait** (Tous / Expiré / Endommagé), Excel et Imprimer.
- **Colonnes** : Date · Produit · Type · Quantité · Coût unitaire (DH) · Perte
  (DH) · Motif · Utilisateur.
- La page n'a **aucun bouton d'action** : un retrait ne se modifie pas.

### 4.5 Catégories — `categories/index|create|edit.blade.php`

- **Liste** : le titre « Catégories de produits » et le bouton **+ Ajouter**.
  Colonnes : ☐ · # · *image* · Nom · Statut · Actions (Modifier, Supprimer).
- **Formulaire** : le nom, l'image, l'interrupteur de statut, puis Annuler et Enregistrer.

### 4.6 Marques — `brands/…`

Même mise en page que les catégories : le titre « Marques », les colonnes ☐ · # · *image* ·
Nom · Statut · Actions.

### 4.7 Unités — `units/…`

Le titre « Unités », avec le sous-titre « Unités de mesure utilisées par vos produits ».
Colonnes : ☐ · # · Nom · **Abréviation** · Actions. Le formulaire a deux champs : le nom
(ex. Kilogramme) et l'abréviation (ex. kg).

---

## 5. Ventes (2 onglets)

Barre d'onglets : **Factures · Avoirs**.

### 5.1 Liste des ventes — `/admin/orders` · `orders/index.blade.php`

- **En-tête** : « Liste des ventes » et le bouton **+ Nouvelle vente** (qui mène à la
  Caisse).
- **Filtres** : la recherche « N° de facture, client… », la liste **Règlement** (Tous /
  Payé / Reste à payer) et la liste **État** (Tous / Complétée / Partiellement
  retournée / Retournée / Annulée / Remplacée).
- **Colonnes** : # · N° facture (FA-2026-0001) · Client · Articles ·
  Sous-total · Remise · Total · Payé · Reste à payer · **Règlement** (pastille
  Payé / Reste à payer) · **État** (pastille de couleur) · Actions.
- **Menu Actions** : **Détail**, **Facture** (impression A4), **Encaisser le
  solde** (si un montant reste dû), **Transactions**.

### 5.2 Fiche facture — `/admin/orders/{id}` · `orders/show.blade.php`

```
Ventes › FA-2026-0012
Facture FA-2026-0012                         [🖨 Imprimer] [🧾 Ticket de caisse]
Créé par Admin le 27 oct. 2026, 14:02
┌───────────────────────────────────────────────┐ ┌──────────────────────────┐
│ CLIENT (bloc)              État : [Complétée]  │ │ Actions                  │
│                            Règlement : [Payé]  │ │ [ Encaisser le solde ]   │
│                            Date : 27/10/2026   │ │ [ ↶ Retour ]             │
│ N° | Produit | Qté | Retourné | Prix | Remise  │ │ [ ⇄ Modifier / Échanger ]│
│    | TVA | Total                               │ │ [ ⊘ Annuler ] (rouge)    │
│ ...                                            │ └──────────────────────────┘
│ Sous-total / Remise / Total HT / TVA           │ ┌──────────────────────────┐
│ TOTAL TTC / Avoirs / Payé / Reste à payer      │ │ Documents liés           │
│ Tableau récapitulatif de la TVA par taux       │ │ Remplace / Remplacée par │
│ Note                                           │ │ Avoir AV-… / BL-…        │
└───────────────────────────────────────────────┘ └──────────────────────────┘
┌───────────────────────────────────────────────┐ ┌──────────────────────────┐
│ Règlements                                     │ │ Historique (frise)       │
│ Date | Type | Mode | Encaissé par | Montant    │ │ ● Facture créée — Admin  │
└───────────────────────────────────────────────┘ └──────────────────────────┘
```

- La colonne de gauche fait 2/3 de la largeur, celle de droite 1/3.
- Une ligne dont le prix a été forcé porte un badge jaune « Prix forcé ».
- La carte **Actions** n'affiche que les actions permises maintenant. Une facture
  annulée, retournée ou remplacée affiche à la place « Cette facture est « … » :
  elle ne peut plus être corrigée ».
- La fenêtre **Annuler la facture** contient un texte d'explication, un **Motif** obligatoire,
  une liste « Remis en stock / Non restockable » pour chaque produit, le **Mode de
  remboursement** si le client a déjà payé, puis les boutons Fermer et **Annuler la facture**
  (rouge).

### 5.3 Retour — `/admin/orders/{id}/return` · `orders/return.blade.php`

Le titre « Retour sur la facture FA-… », avec le sous-titre « Indiquez les quantités rendues… ».
- Le tableau a les colonnes Produit · Vendu · Déjà retourné · Retournable · **Quantité à
  retourner** (champ) · **Devenir de l'article** (Remis en stock / Non
  restockable) · Avoir (DH). Un bouton **Tout retourner** remplit tout d'un coup.
- La colonne de droite contient le **Motif**, le **Mode de remboursement**, la **Référence**
  (n° de chèque…), le bouton de validation et le bouton **Retour à la facture**.

### 5.4 Modifier / Échanger — `/admin/orders/{id}/replace` · React `OrderCorrection.jsx`

Le titre « Modifier / échanger la facture FA-… », avec le sous-titre « La facture d'origine est
conservée : un avoir l'annule et une nouvelle facture la remplace ».
- La carte **Lignes de la nouvelle facture** a un champ de recherche « Code-barres ou nom
  du produit » avec des suggestions (stock affiché). Le tableau a les colonnes Produit ·
  Quantité · Prix unitaire · Total · Actions, et chaque ligne porte un badge **Conservé** ou
  **Nouveau**, un badge « Prix forcé » si besoin, et un bouton **Retirer**.
- La carte **Articles rendus par le client** liste chaque produit rendu avec un choix
  « Remis en stock / Non restockable » (« Service, sans stock » pour le transport).
- Puis le **Motif**, et un récapitulatif : Sous-total, Remise, Nouvelle facture,
  Avoir sur FA-…, **Différence** → « À rembourser au client » ou « Reste à
  payer », avec le Montant reçu et le Mode de paiement.
- Les boutons **Remplacer la facture** et **Retour à la facture**.

### 5.5 Encaisser le solde — `/admin/orders/due/collection/{id}` · `orders/collection/create.blade.php`

Un petit formulaire : le rappel du montant dû, le **Montant**, le **Mode de paiement**, la
**Référence (n° de chèque, virement…)**, puis **Valider**. On arrive ensuite sur le reçu
d'encaissement imprimable.

### 5.6 Transactions — `orders/collection/index.blade.php`

Le titre « Encaissements ». Colonnes : # · N° transaction · Type · Montant ·
Encaissé par · Mode de paiement · Date · lien vers le reçu.

### 5.7 Avoirs — `/admin/credit-notes` · `credit-notes/index|show.blade.php`

- **Liste** : le titre « Liste des avoirs », avec le sous-titre « Retours, annulations et
  remplacements de factures ». Filtres : la recherche « N° d'avoir, n° de facture… » et
  la liste **Nature** (Retour / Annulation / Remplacement). Colonnes : # · N° avoir ·
  N° facture · Client · Nature · Total · Remboursé · Date · Émis par · Actions
  (**Voir**, **Imprimer**).
- **Fiche** : le titre « Avoir AV-2026-0001 » avec le bouton **Imprimer**, le bloc client, puis
  un tableau N° · Produit · Quantité · Devenir de l'article · Prix · TVA · Total.

---

## 6. Documents (4 onglets)

Barre d'onglets : **Devis · Bons de commande · Bons de livraison · Factures**.
Les trois premiers partagent les mêmes vues (`documents/…`) ; seuls les
libellés changent.

### 6.1 Liste d'un type — `/admin/documents/{devis|commande|livraison}` · `documents/index.blade.php`

- **En-tête** : le titre au pluriel (« Devis », « Bons de livraison »…), avec le sous-titre
  « Documents commerciaux : consultez, transformez et imprimez ». Les boutons sont
  **Facturer plusieurs documents** (sur les BL) et **+ Nouveau devis /
  Nouveau bon de commande / Nouveau bon de livraison**.
- **Filtres** : la recherche « N°, client… » et la liste **Statut** (Brouillon, Envoyé,
  Accepté, Refusé, Confirmé, Validé, Transformé, Facturé, Annulé, selon le type).
- **Colonnes** : ☐ · # · N° (DV-2026-0001) · Date · Client · Total · **Statut**
  (badge : gris Brouillon, bleu clair Envoyé, bleu Accepté/Confirmé/Validé,
  vert Transformé/Facturé, rouge Refusé/Annulé) · Actions.
- **Actions** : **Voir**, **Modifier** (si modifiable), **Imprimer** (masqué
  sur un BL non validé), **Supprimer**.

### 6.2 Éditeur — `…/create`, `…/{id}/edit` · `documents/form.blade.php` + React `DocumentEditor.jsx`

Le titre « Nouveau devis » (ou équivalent), avec le sous-titre « Choisissez le client puis ajoutez
les produits ».
- **Ligne du haut** : la liste **Client** (avec recherche) et le bouton **+ Ajouter un
  client**, la **Date**, le champ **Valable jusqu'au** (devis seulement) et la **Référence
  client** (« N° de commande du client… »).
- La **recherche produit** « Code-barres ou nom du produit » propose des suggestions avec
  le stock. Un bouton **Ajouter le transport** apparaît sur les bons de livraison.
- **Tableau des lignes** : Produit (avec « Stock disponible : … ») · Qté · Prix
  unitaire · Remise / unité · Total · une corbeille **Supprimer**. Une ligne
  **Transport** s'ajoute quand l'option est active : prix, liste des taux de TVA, bouton
  « Retirer le transport ». Sans ligne, le tableau affiche « Recherchez un produit pour l'ajouter ».
- Pour un BL lié à une commande, un message d'aide indique : « Ajustez les quantités à livrer… »,
  et le client et les prix sont verrouillés.
- **Bas de page** : la **Note** (« Conditions, délai de livraison, remarque… »),
  la case **Imprimer les prix**, puis le récapitulatif Sous-total, **Remise globale**,
  Transport et **Total**, et enfin les boutons **Annuler** et **Enregistrer**.

### 6.3 Fiche document — `documents/show.blade.php`

- **En-tête** : le titre « Devis DV-2026-0003 », le sous-titre « Créé par … le … ». Les boutons
  sont **Modifier**, **Imprimer** et **Imprimer sans les prix**. Sur un BL en brouillon,
  le bouton Imprimer est grisé et accompagné d'une note : « Validez le bon de livraison
  pour l'imprimer… ».
- **Colonne gauche (2/3)** :
  - le bloc client (« Destinataire », « Livré à »…) ;
  - un encadré avec Statut, Date, Valable jusqu'au et Référence client ;
  - pour un **bon de commande**, le tableau **« Suivi des livraisons »** :
    Produit · Commandé · Livré · En préparation · Reste à livrer ;
  - le tableau des lignes : N° · Produit · Quantité · Prix · Remise · Total, suivi de
    Sous-total, Remise, Transport et **Total**.
- **Colonne droite (1/3)** :
  - les **boutons de statut** possibles (« Marquer comme envoyé », « Marquer comme
    accepté », « Confirmer », « Valider », « Annuler le document » en rouge…), chacun
    avec sa fenêtre de confirmation ;
  - les **boutons de transformation** (« Transformer en bon de commande »,
    « Livrer », « Facturer »…) ;
  - les documents liés et l'historique.

### 6.4 Facturer plusieurs documents — `documents/convert-many.blade.php`

Le titre « Facturer plusieurs documents », avec le sous-titre « Cochez les documents d'un même
client : ils seront regroupés sur une seule facture ». Tableau à cocher : ☐ · N° ·
Date · Total, avec une ligne Total et un bouton de validation.

### 6.5 Registre des factures — `/admin/documents/factures` · `documents/invoices.blade.php`

Le titre « Registre des factures », avec le sous-titre « Toutes les factures : celles qui font foi et
celles qui ont été remplacées ». Le formulaire de filtres (période, nature) a un bouton
**Réinitialiser**. Colonnes : N° facture · Date · Client · Total · État · **Nature**
(En vigueur / Remplacée / De remplacement) · Actions.

---

## 7. Achats (2 onglets)

Barre d'onglets : **Liste des achats · Nouvel achat**.

### 7.1 Liste des achats — `/admin/purchase` · `purchase/index.blade.php`

- **En-tête** : « Achats » et le bouton **+ Nouvel achat**.
- **Filtres** : la recherche « Rechercher un achat, un fournisseur… », avec 24 lignes
  par page.
- **Colonnes** : # · Fournisseur · N° · Total · **Déjà payé** · **Reste à
  payer** · **Paiement** (pastille Non payé / Partiellement payé / Payé / À
  confirmer) · **Date d'échéance** · Date · Actions (**Voir**, **Modifier**).

### 7.2 Nouvel achat / Modifier l'achat — React `Purchase/Purchase.jsx`

Le titre « Nouvel achat », avec le sous-titre « Enregistrez une entrée de stock auprès d'un
fournisseur ».
- **Haut** : la **Date d'achat** (calendrier) et le **Fournisseur** (liste avec recherche,
  plus un bouton pour en créer un).
- **Recherche produit** « Code-barres ou nom du produit » avec le bouton **Ajouter le
  produit**. Le bouton **Nouveau produit** déplie un mini-formulaire de création ; le produit
  est créé avec un stock nul et cet achat ajoutera la quantité reçue.
- **Tableau** : Produit · Prix d'achat (champ) · Stock actuel · Qté (champ) ·
  Sous-total · Supprimer. Sans ligne : « Ajoutez un produit à l'achat ».
- **Bas gauche** : les champs **Taxe**, **Remise** et **Frais de port**.
  **Bas droit** : le récapitulatif Sous-total, Taxe, Remise, Frais de port et **Total général**.
- La carte **Paiement fournisseur** contient la **Date d'échéance** ou le **Délai de paiement
  (jours)**, le **Montant payé maintenant**, le **Mode de paiement**, la **Référence** et le
  **Reste à payer**. Elle rappelle : « Le stock est ajouté dès l'enregistrement, même si le
  fournisseur n'est pas encore payé ».
- Les boutons **Annuler** et **Enregistrer l'achat**, ce dernier avec une confirmation.

### 7.3 Détail d'un achat — `/admin/purchase/products/{id}` · `purchase/products.blade.php`

- Le tableau des lignes : # · Produit · Prix d'achat · Quantité · Sous-total.
- L'encadré des totaux : Sous-total, Taxe, Remise, Frais de port et **Total**.
- La partie **Paiements** contient un formulaire en ligne (**Montant**, **Date**, **Mode de
  paiement**, **Référence**, puis Enregistrer) et le tableau Date · Montant · Mode de
  paiement · Référence · Utilisateur.
- Pour un ancien achat « À confirmer », un bouton orange au contour **« Confirmer le
  solde restant »** (ou **« Confirmer que la totalité reste due »** s'il n'y a eu
  aucun paiement).

---

## 8. Charges (5 onglets)

Barre d'onglets : **Charges du mois · Nouvelle charge · Vue annuelle · Charges
récurrentes · Catégories de charges**.

### 8.1 Charges du mois — `/admin/expenses` · `expenses/index.blade.php`

```
Charges › Charges du mois
Charges — octobre 2026                                    [ + Nouvelle charge ]
[‹] [octobre ▾] [2026 ▾] [Aller] [›]  Mois en cours   [Vue annuelle]   [Imprimer]
┌─────────────────┐┌─────────────────┐┌─────────────────┐┌─────────────────┐
│ ▣ Total TTC     ││ ✓ Payé          ││ ⌛ Reste à payer ││ 💵 Décaissé ce  │
│   imputé        ││   …             ││   …             ││    mois …       │
│   12 charges    ││ sur les charges ││                 ││ toutes périodes │
└─────────────────┘└─────────────────┘└─────────────────┘└─────────────────┘
⚠ 2 charges à compléter — Les afficher
┌ Charges manquantes ce mois ──────── [⟳ Générer les charges récurrentes de ce mois] ┐
│ Libellé | Catégorie | Fournisseur | Montant HT prévu | Actions                  │
└──────────────────────────────────────────────────────────────────────────────────┘
┌ Par catégorie: Catégorie | Nombre | TTC | Payé | Reste  (+ ligne Total) ┐
┌ Charges imputées / Paiements du mois (bascule) ┐
│ Date | Libellé | Catégorie | Fournisseur | HT | TVA | TTC | Payé | Reste |   │
│ Statut | Actions                                                         │
│ — ou — Date de paiement | Charge | Mois comptable | Mode | Réf. | Montant │
```

- La **barre de mois** a des flèches précédent et suivant, des listes mois et année, un
  bouton **Aller** et un lien **Mois en cours**.
- Les **4 cartes statistiques** ont chacune une tuile d'icône colorée.
- Un **bandeau orange** apparaît quand des charges sont « à compléter ».
- La carte **Charges manquantes** n'apparaît que si des charges récurrentes manquent.
- Les statuts sont affichés en pastilles : À compléter, Non payée, Partiellement payée, Payée,
  Annulée.

### 8.2 Nouvelle charge / Modifier — `expenses/create|edit.blade.php` + `_form.blade.php`

Champs : **Libellé**, **Catégorie**, **Fournisseur**, **Référence**, **Montant**
(avec une bascule HT / TTC), **TVA**, **Date de la facture**, **Mois comptable**,
**Période du … au …**, **Note**, **Pièce jointe**. Un avertissement de doublon
possible demande une confirmation. Boutons : **Annuler** et **Enregistrer**.

### 8.3 Fiche charge — `expenses/show.blade.php`

- **En-tête** : le libellé, le sous-titre « Charge n° 12 — Loyer » et les boutons
  **Modifier**, **Ajouter un paiement**, **Annuler la charge** et **Imprimer**.
- Le détail des montants (HT, TVA, TTC, payé, reste), des dates et la pièce jointe.
- Le tableau **Paiements** : Date · Mode · Référence · Montant · Saisi par · Actions
  (**Annuler ce paiement**).
- Le tableau **Historique** : Date · Utilisateur · Action · Détail.
- **Trois fenêtres** :
  - Ajouter un paiement : Montant, Date du paiement, Mode, Référence, Note ;
  - Annuler ce paiement : Motif ;
  - Annuler la charge : Motif.

### 8.4 Vue annuelle — `/admin/expenses/report` · `expenses/report.blade.php`

Le titre « Charges 2026 — vue annuelle ». La barre d'outils permet de choisir l'**Année** et la
base (**Imputées** ou **Payées**), et propose **Export Excel / CSV** et **Imprimer**.
Le tableau croisé a une ligne par **Catégorie** et une colonne par **mois** (janvier à décembre),
plus une colonne **Total** et une ligne de total en bas.

### 8.5 Charges récurrentes — `expense-templates/…`

- **Liste** : le titre « Charges récurrentes », le bouton **+ Nouvelle charge récurrente** et la recherche.
  Colonnes : Libellé · Catégorie · Fournisseur · Montant HT · TVA · Jour · Actif
  · Dernier mois généré · Actions (**Modifier**, Archiver).
- **Formulaire** : Libellé, Catégorie, Fournisseur, Montant HT, TVA, Jour du
  mois, Fréquence, puis Annuler et **💾 Enregistrer**.

### 8.6 Catégories de charges — `expense-categories/…`

Le titre « Catégories de charges », avec le sous-titre « Une catégorie utilisée ne se supprime pas :
désactivez-la ». Colonnes : Nom · TVA par défaut · Unique par mois · Active · Ordre
· Nombre de charges · Actions. Le formulaire a les champs Nom, TVA par défaut, Ordre et les
cases « Unique par mois » et « Active ».

---

## 9. Rapports (7 onglets)

Barre d'onglets : **Résumé des ventes · Détail des ventes · Inventaire · Pertes
et meilleures ventes · Meilleurs clients · Créances clients · Achats non payés**.

| Onglet | Fichier | Ce qu'on voit |
|---|---|---|
| **Résumé des ventes** | `reports/sale-summery.blade.php` | Une barre d'outils avec le bouton **📅 Filtrer par date ▾** (calendrier de plages : Aujourd'hui, Hier, 7 derniers jours, 30 derniers jours, Ce mois-ci, Le mois dernier, Personnalisé) et **Imprimer**. Un **bandeau de chiffres** : Sous-total, Total des remises, (Total facturé, Avoirs), **Total vendu (net des avoirs)**, Payé par les clients, **Reste à encaisser**. |
| **Détail des ventes** | `reports/sale-report.blade.php` | Le même filtre de dates et le sous-titre « Ventes de la période … — … ». Tableau : # · N° vente · Client · Date · Articles · Sous-total · Remise · Total · Payé · Reste à payer · Statut. |
| **Inventaire** | `reports/inventory.blade.php` | La recherche, puis un tableau : # · Nom · SKU · Prix · Stock. |
| **Pertes et meilleures ventes** | `reports/products.blade.php` | Une barre d'outils avec la liste **Afficher** (Tout / Expiré / Endommagé / Meilleures ventes), **du [date] au [date]**, **Filtrer** et Imprimer. La carte **Produits retirés du stock** commence par un bandeau (Lignes, Quantité retirée, **Perte**, puis un sous-total par origine, avec la mention « Valeur incomplète » si nécessaire) suivi d'un tableau Date · Produit · Type · Origine · Quantité · Coût unitaire · Perte · Motif · Utilisateur, plus une ligne Total. La carte **Meilleures ventes** a un tableau Rang · Produit · Vendu · Retourné · Net vendu · Chiffre d'affaires net. |
| **Meilleurs clients** | `reports/top-customers.blade.php` | Les filtres de période et la case **« Inclure le client de passage »**. Tableau : Rang · Client · Ventes · Total · Panier moyen · **Évolution** · Reste dû · Dernier achat. |
| **Créances clients** | `reports/receivables.blade.php` | Le sous-titre « Ventes non soldées, au [date] », des filtres et le bouton **Réinitialiser**. Le tableau par client a des **tranches d'ancienneté** : Client · Ventes · 0–30 j · 31–60 j · 61–90 j · +90 j · Total dû · Plus ancienne vente. Le tableau par vente : N° vente · Client · Date · Ancienneté · Total · Payé · Reste à payer · lien. |
| **Achats non payés** | `reports/payables.blade.php` | Le sous-titre « Ce qui reste à payer aux fournisseurs, au [date] », la case **« En retard seulement »** et le bouton **Réinitialiser**. Tableau : N° · Fournisseur · Date · Date d'échéance · Total · Déjà payé · Reste à payer · **Retard** (badge). |

Tous ces rapports suivent la langue de l'interface et peuvent s'imprimer : les filtres et
les boutons sont masqués à l'impression.

---

## 10. Gestion (menu déroulant)

Le bouton **Gestion ▾** du bandeau n'ouvre pas une page mais un **menu
déroulant de 3 sous-sections**. Chaque entrée a une icône dans une tuile, un titre, un
indice gris et une flèche › :

| Entrée | Indice | Onglets une fois dedans |
|---|---|---|
| 👤 **Personnes** | Clients et fournisseurs | Clients · Fournisseurs |
| 👥 **Utilisateurs** | Gérer les utilisateurs de l'application | Utilisateurs · Rôles · Permissions |
| 🎚 **Paramètres généraux** | Informations, coordonnées et factures | (un seul onglet, donc pas de barre d'onglets) |

### 10.1 Clients — `customers/…`

- **Liste** : le titre « Clients », avec le sous-titre « Gérez vos clients et consultez leur historique
  d'achats », et le bouton **+ Ajouter un client**. Filtres : la recherche « par nom, téléphone ou
  adresse » et la liste **Type de client** (Personnel / Professionnel / Entreprise).
  Colonnes : ☐ · # · Nom · **Type** · Téléphone · Adresse · Créé le · Actions
  (**Modifier**, **Supprimer**, **Ventes**).
- **Formulaire** (`customers/partials/form.blade.php`) : on choisit d'abord le **type**,
  ce qui fait apparaître ou disparaître les champs société. Pour une entreprise :
  raison sociale, ICE, RC, IF, téléphone fixe et mobile de la société, adresse. Ensuite
  viennent les champs du contact : Nom, Téléphone, Adresse. Boutons : Annuler et Enregistrer.
- **Ventes du client** (`customers/orders/{id}`) : la liste de ses factures.

### 10.2 Fournisseurs — `suppliers/…`

- **Liste** : le titre « Fournisseurs » et le bouton **+ Ajouter**. Colonnes : ☐ · # · Nom ·
  Téléphone · Adresse · Créé le · Actions (**Achats**, **Modifier**,
  **Supprimer**).
- **Formulaire** : Nom, Téléphone, Adresse.
- **Historique** (`suppliers/{id}/purchases`) : le titre porte le nom du fournisseur, avec le
  sous-titre « Historique des achats et paiements fournisseur ». Tableau : N° · Date
  · Total · Déjà payé · Reste à payer · Paiement · Date d'échéance.

### 10.3 Utilisateurs — `users/…`

- **Liste** : le titre « Utilisateurs », avec le sous-titre « Gérez les utilisateurs de votre système
  POS », et le bouton **+ Ajouter**. Filtres : la recherche et le **Statut**. Colonnes : ☐ · # ·
  Nom · E-mail · Rôle · Créé le · Statut · Actions (**Modifier**,
  **Suspendre/Activer**, **Supprimer**).
- **Formulaire** : Nom complet, E-mail de connexion, **Rôle et permissions**
  (liste), Mot de passe et Photo de profil.

### 10.4 Rôles — `settings/role/index.blade.php` et `permissions.blade.php`

- Le bouton **⊕ Ajouter** ouvre la fenêtre « Nouveau rôle » (champ Nom, puis Fermer et Valider).
- Le tableau a les colonnes Nom · Actions, avec trois petits boutons : **⚙ noir** (configurer les
  permissions), **✎ bleu** (renommer, dans une fenêtre) et **🗑 rouge** (supprimer). Le rôle
  Admin n'a que ⚙.
- La page **Permissions du rôle** liste toutes les permissions sous forme de **cases à cocher
  regroupées par module**, avec le bouton **Enregistrer**.

### 10.5 Permissions — `settings/permission/index.blade.php`

Le titre « Permissions », avec le sous-titre « Liste des permissions disponibles dans l'application ».
Le tableau a les colonnes Nom · Identifiant (`product_view`…) · Actions.

### 10.6 Paramètres généraux — `settings/website-settings/general.blade.php`

Le titre « Paramètres généraux ». Il y a **5 onglets horizontaux**, chacun avec une icône. Chaque onglet a
son propre bouton **💾 Enregistrer** en haut à droite.

| Onglet | Contenu |
|---|---|
| 🖥 **Infos du site** | Titre du site, **Slogan du site**, logo et icônes (zones d'image avec aperçu) |
| 🎨 **Couleurs du site** (`colors.blade.php`) | Sélecteurs de couleur pour la marque, le bandeau, etc. Chaque couleur est contrôlée : si le contraste est insuffisant, elle est refusée avec un message |
| 📇 **Coordonnées** | Adresse, Téléphone, Fax, Mobile, E-mail (imprimés sur les factures) |
| ⏻ **État du site** | Interrupteur site en ligne ou hors ligne, **Message de fermeture** (éditeur de texte enrichi Summernote), interrupteur de la barre de débogage |
| 🧾 **Paramètres de facture** | **Note au client**, interrupteurs **Logo / Nom du site / Téléphone / E-mail / Adresse / Client / Note au client** (ce qui s'imprime), **Largeur du ticket de caisse** |

---

## 11. Compte, notifications

### Mon profil — `/admin/profile` · `profile/index.blade.php`
On y accède depuis le menu de l'avatar. Le titre est « Mon profil », avec le sous-titre « Vos informations de compte ».
- La carte **Informations** contient le Nom complet, l'E-mail et la Photo de profil.
- La carte **Mot de passe** contient le Mot de passe actuel, le Nouveau mot de passe et la confirmation.
- Le bouton **Mettre à jour**.

### Notifications — `/admin/notifications` · `notifications/index.blade.php`
Le titre « Notifications », avec le sous-titre « N notifications non lues » ou « Aucune nouvelle
notification ». Le bouton **Tout marquer comme lu** est en haut à droite. La page liste les notifications
(`partials/item.blade.php`) avec une icône, un texte (par exemple « L'achat N° … arrive à
échéance dans 2 jours » ou « La facture FA-… est impayée depuis 5 jours ») et une date.
Un clic ouvre la page concernée et marque la notification comme lue.

---

## 12. Documents imprimés

Ces pages n'ont **ni bandeau ni onglets** : elles affichent une feuille prête à
imprimer, avec une petite barre d'outils (Imprimer, Retour) qui est masquée à
l'impression (`partials/print-toolbar.blade.php`). Elles sont toujours dans la
langue des documents, quelle que soit celle de l'interface.

| Document | Fichier | Contenu visuel |
|---|---|---|
| **Facture A4** | `orders/print-invoice.blade.php` | En haut, le vendeur (`<x-issuer-party />` : logo, nom, coordonnées, ICE…) et le client (`<x-customer-party>`). Le numéro FA-… et la date. Le tableau Référence · Produit · Quantité · Prix · Total, puis les totaux, le **récapitulatif TVA** (Désignation · Taux · HT · TVA · TTC), la mention « Selon : BL-… » si besoin, les tampons d'état (`partials/stamps` : ANNULÉE, REMPLACÉE…) et la note au client. |
| **Ticket de caisse** | `orders/pos-invoice.blade.php` | Une bande étroite (largeur réglable) : en-tête vendeur, liste Produit / Total, totaux, montant reçu, monnaie, et le bouton **🖨 Imprimer**. |
| **Reçu d'encaissement** | `orders/collection/invoice.blade.php` | Le vendeur en mode adresse, la facture concernée (N° · Produit · Quantité · Prix · Sous-total), puis Sous-total, Remise, Total, **Déjà payé**, **Montant encaissé** et **Reste à payer**. |
| **Avoir** | `credit-notes/print.blade.php` | Comme une facture, avec le titre AVOIR AV-… et la référence de la facture d'origine. |
| **Devis / BC / BL** | `documents/print.blade.php` | Vendeur et client (« Destinataire », « Livré à »), le tableau Référence · Produit · Quantité (· Prix · Total si les prix sont affichés), les totaux, les mentions (« Ce devis n'est pas une facture », « Produits reçus en bon état… ») et le **cadre de signature** (« Bon pour accord », « Reçu par (nom, date, signature et cachet) »). |

---

## 13. Pages d'erreur

`resources/views/errors/` : **404** (page introuvable) et **500** (erreur
serveur), sur une mise en page commune (`layout.blade.php`) avec un message et un
lien de retour. Un accès refusé (403) affiche la page d'erreur par défaut de Laravel.

---

## 14. Où modifier quoi

| Je veux changer… | Fichier |
|---|---|
| Les 8 boutons du bandeau, les onglets, leur ordre ou leurs icônes | `resources/views/backend/layouts/nav-map.php` |
| L'apparence du bandeau (cloche, langue, compte) | `resources/views/backend/layouts/topnav.blade.php` |
| La barre d'onglets | `resources/views/backend/layouts/subnav.blade.php` |
| Le squelette commun (CSS et JS chargés) | `resources/views/backend/master.blade.php` |
| L'en-tête de page (fil d'Ariane, titre, boutons) | `resources/views/components/page-header.blade.php` |
| La barre de recherche, les filtres, Excel et Imprimer | `resources/views/components/filter-bar.blade.php` + `public/js/maforgex-pos-filters.js` |
| Les cases à cocher et la suppression multiple | `public/js/maforgex-pos-table-actions.js` |
| Le contenu du menu « Actions ▾ » d'une ligne | le contrôleur de la page (`app/Http/Controllers/…`, méthode `index`, colonne `action`) |
| Une page précise | `resources/views/backend/<section>/<page>.blade.php` |
| La caisse, l'achat, l'éditeur de documents, l'échange | `resources/js/components/…` (puis rebuild, voir `CLAUDE.md`) |
| Les couleurs, arrondis et ombres | `public/css/maforgex-pos-tokens.css` (ou *Paramètres › Couleurs du site*) |
| Le style des pages | `public/css/maforgex-pos-theme.css` |
| Le style des écrans de connexion | `public/css/maforgex-pos-auth-theme.css` |
| L'affichage en arabe (droite à gauche) | `public/css/maforgex-pos-rtl.css` |
| Un texte affiché | la phrase française dans la vue, puis sa traduction dans `lang/ar.json` (ou `lang/ar/js.php` pour React) |
