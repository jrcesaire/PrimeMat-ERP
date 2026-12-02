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
