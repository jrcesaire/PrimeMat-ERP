# PrimeMat ERP — logo (SVG)

Logo de marque PrimeMat ERP : symbole « M de tôle » + logotype vectorisé.
Tous les fichiers sont des SVG propres (aucune police, aucun raster, aucun filtre).

## Fichiers

| Fichier | Usage |
| --- | --- |
| `primemat-logo-horizontal.svg` | Version principale : en-tête d'application, devis/factures PDF, site, signature mail |
| `primemat-logo-vertical.svg` | Formats carrés / verticaux (splash, écran de connexion, réseaux sociaux) |
| `primemat-symbol.svg` | Le M seul : favicon, avatar, coin de dashboard, badge |
| `primemat-logo-horizontal-mono-dark.svg` | Impression 1 couleur, fax, tampon, gravure |
| `primemat-logo-horizontal-mono-white.svg` | Fond sombre / violet / photo |
| `primemat-symbol-mono-dark.svg` / `-mono-white.svg` | Symbole seul en 1 couleur |
| `primemat-app-icon.svg` | Icône d'application 512×512 (squircle 22 %) : PWA, raccourci, store |

## L'idée

Le **M** de PrimeMat est découpé comme une **tôle bac** : deux ondes, épaisseur constante,
extrémités coupées droit comme un bord de tôle. Le signe dit à la fois le nom (M) et le
métier (matériaux, tôles, profils) — sans dessiner une maison ni une brique.
Déclinable en frise/pattern pour les fonds d'écran, les entêtes PDF et les slides.

## Couleurs (charte de l'application)

| Rôle | Hex | Nom |
| --- | --- | --- |
| Violet | `#6852D6` | Primaire — symbole |
| Encre | `#25263D` | Texte, logotype |
| Ocre | `#AA7330` | Accent — « ERP » |
| (vert) | `#21876B` | Secondaire de l'app, non utilisé dans le logo retenu |

## Typographie

Logotype : **Montserrat Bold** (« PrimeMat ») + **Montserrat SemiBold** lettrespacé (« ERP »),
convertis en contours. Montserrat est publiée sous SIL Open Font License 1.1 : usage
commercial et intégration dans un logo autorisés. Aucune police n'est requise pour ouvrir
les fichiers ; le mot ne peut plus être retapé, seulement redessiné.

## Espace de respiration et tailles minimales

- Zone de respiration : **X = hauteur du symbole / 3** sur les quatre côtés.
- Taille minimale **symbole** : 16 px (écran) / 6 mm (impression).
- Taille minimale **verrou horizontal** : 140 px de large / 40 mm (le mot « ERP » disparaît
  en dessous ; utiliser le symbole seul ou la version verticale).
- En dessous de 24 px de haut, utiliser le symbole seul.

## Usages à éviter

- **Ne pas poser le logo sur un aplat violet `#6852D6`** : le symbole se fond dans le fond.
  Sur violet, utiliser la version mono blanche (`-mono-white`).
- Ne pas déformer, incliner, recomposer, recolorer, ajouter d'ombre ou de dégradé.
- Impression 1 couleur : `mono-dark` (encre) ou `mono-white`.
- En favicon 16 px, utiliser `primemat-symbol.svg` (le verrou n'est pas lisible).

## Notes

- Aucune recherche d'antériorité n'a été faite : avant dépôt, faire une recherche
  INPI/OAPI + une recherche d'images inversée.
- Grille 256×256 pour le symbole, 256 de haut pour les verrous ; angles calés (60°/90°).
- Source de génération : `restora-primemat/tools/build.py` (espace de travail Cline).

---

# Logo GEA (entreprise)

`gea-logo.svg` — logo du groupe, **sans la mention « S.A.R.L. »** ni sa barre.

| | |
|---|---|
| Source | `Logo carré GEA nouveau.png` (870×946, fond transparent) |
| Recadrage | **870×822** — le logo s'arrête à `y=821`, la barre « S.A.R.L. » commence à `y=851` |
| `viewBox` | `0 0 870 822` (redimensionnable) |
| Poids | ~25 Ko |
| Fidélité mesurée | écart moyen **4,57/255** (1,8 %) contre la source, rendu Chromium |
| Usage | favicon / icône d'application de l'ERP (`frontend/src/app/icon.svg`) |

## Comment il a été obtenu

Vectorisation par **tracé** (vtracer, mode couleur), pas une reconstruction à
la main — la géométrie vient donc du fichier original.

Trois pièges rencontrés, à connaître avant de retoucher ce fichier :

1. **Un sliver de 2 px de la barre subsistait** au bas du recadrage à `y=856` :
   la barre commence en réalité à `y=851` par 1 puis 2 pixels isolés, avant le
   bloc plein. Recadrer à `y=851` les inclut ; le bon seuil est **`y < 851`**.
2. **Le `path` quasi blanc (`#FEFEFE`) n'est pas un fond parasite.** C'est la
   contre-forme du `E` et du `A`. Le retirer fusionne les lettres en pâtés —
   vérifié visuellement : le `E` devient un rectangle plein.
3. **Ne pas regrouper les `path` par couleur.** Le tracé est en mode *stacked* :
   l'ordre d'empilement porte une partie de l'information. Regrouper en
   `<g fill=...>` réordonne les calques et détruit le rendu (l'encre passe de
   32 % à 25 %).

## Lisibilité aux petites tailles

À **48 px** le bloc « GEA » reste lisible ; à **32 px** il devient confus et à
**16 px** illisible. C'est une limite du logo (trois chevrons + trois lettres
sur une seule hauteur), pas du fichier : pour un 16 px, un symbole simplifié
(chevrons seuls) serait plus efficace qu'une réduction du verrou complet.

