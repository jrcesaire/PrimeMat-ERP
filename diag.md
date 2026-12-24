# Diagnostic de l'ERP Matériaux de construction

Date : 23/12/2026. Version analysée : commit `1e4c8ec`, branche `main`.
Statut : **lots 1 à 4 réalisés (sections 10 et 12), plan comptable mis en conformité (section 13). Lot 5 en attente de décision.**

Les sections 1 à 9 décrivent l'état **avant** correction.

Ce document complète [diagnostic_metier.md](diagnostic_metier.md) (14–15/12/2026). Les défauts déjà corrigés n'y sont pas repris.

## 1. L'essentiel

Le socle est solide : périmètre métier riche, 211 tests backend et 301 tests frontend réussis, 28 écrans sans erreur console. Mais **l'ERP ne devrait pas servir à facturer ou à encaisser en réel avant la correction du lot 1**. Les tests passent sans voir ces défauts, que j'ai reproduits :

| # | Ce qui se passe | Constaté |
|---|---|---|
| 1 | Vendre un produit stocké en caisse échoue | Erreur 500 à chaque essai |
| 2 | Le rapport de clôture d'une caisse ayant des ventes échoue | Erreur 500 |
| 3 | La TVA est comptée deux fois sur l'acompte et le solde | 131 721 F facturés pour un devis de 118 000 F |
| 4 | Une commande peut être facturée deux fois | 200 000 F validés pour 100 000 F commandés |
| 5 | Payer un acompte crée un bon de livraison sans produit | Seule ligne du BL : « Acompte 30 % » |
| 6 | Une réception peut être comptée deux fois | 20 unités en stock pour 10 commandées |
| 7 | À l'expiration de la session, l'écran reste figé | Aucun retour à la connexion après 15 s |

Deux constats de fond s'y ajoutent :

- **Le stock ne suit pas les ventes.** Un devis validé crée une commande qui reste en brouillon : ni réservation, ni besoin d'achat, ni contrôle de crédit.
- **Le tableau de bord ne supportera pas la croissance.** Avec environ 3 900 factures, il se charge en 3 s pour un utilisateur et en 15 s pour trois.

### Notes par critère

Ces notes sont mon appréciation, pas une mesure.

| Critère | Note | Raison principale |
|---|---:|---|
| Pertinence | 7/10 | Très bonne couverture du métier (tôles à la longueur, caisse, multi-sites, paie, OHADA), mais certains indicateurs sont trompeurs |
| Logique métier | 4/10 | Facturation, stock et crédit contournables dans le parcours normal |
| Fluidité des appels API | 6/10 | Aucun appel en double ni en erreur sur les écrans, mais session figée et listes tronquées à 100 |
| Rapidité d'exécution | 5/10 | Bonne sur petite base, forte dégradation des rapports avec le volume |
| Ergonomie | 6/10 | Interface cohérente sur ordinateur, faible sur mobile, contrastes insuffisants |

## 2. Méthode et limites

**Fiabilité des constats.** Chaque constat porte l'un de ces repères :

- **[R]** reproduit ou mesuré en exécutant l'application ;
- **[L]** déduit de la lecture du code, non exécuté.

**Ce qui a été fait.** Scénarios métier sur une copie de la base ; mesures sur une petite base et sur une base gonflée artificiellement ; audit de 28 écrans en 1440 px et 390 px avec axe-core ; compilation de production ; lecture seule des données de développement.

**Ce qui n'a pas été vérifié :**

- PostgreSQL, le réseau réel et la production. Les temps viennent de SQLite, avec un seul processus serveur : **l'ordre de grandeur compte, pas la valeur exacte**.
- Lecteur d'écran, zoom à 200 % et parcours complet au clavier.
- La conformité fiscale, comptable et sociale, qui relève d'un expert.
- La console d'administration, seulement lancée et non auditée.

Le MCP google-devtools n'était pas disponible dans cette session. Je l'ai remplacé par Playwright avec Chromium et axe-core.

## 3. Architecture

| Élément | Technologie | Port |
|---|---|---|
| ERP | Next.js 15.5, React 19, react-query 5, Tailwind 3 | 3000 |
| Console d'administration | Next.js | 3100 |
| API de l'ERP | FastAPI, SQLAlchemy 2 asynchrone, Alembic | 8001 |
| API d'administration | FastAPI | 8002 |
| Données | SQLite en développement, PostgreSQL en production | – |
| Tâches et documents | Celery/Redis, WeasyPrint/Chromium | – |

L'API compte 439 opérations et 106 tables, découpées par module métier (API, services, modèles).

**Points forts**

- Le découpage par module est clair et régulier.
- Le cloisonnement entre entreprises et sites est automatique : le filtre est ajouté à chaque requête ORM.
- Les jetons de couleur sont centralisés et le mode sombre existe.
- Aucune facture validée ni aucun paiement réglé n'est dépourvu d'écriture comptable dans la base de développement [R].

**Points faibles**

| Constat | Conséquence | Preuve |
|---|---|---|
| Le filtre de cloisonnement ignore `count(*)` ([database.py:196](backend/app/core/database.py#L196)) | Un site sans facture obtient un total de 64. Seuls des compteurs fuient dans ce test, pas les fiches | [R] |
| Les événements métier n'ont aucun abonné ([events.py](backend/app/shared/events.py)) | `purchase.need.created` est émis dans le vide | [L] |
| Le contrôle qualité ne retient que les erreurs de syntaxe ([ruff.toml:16](backend/ruff.toml#L16)) | Le nom inexistant qui casse la clôture de caisse passe la CI | [R] |
| Les tests de caisse n'utilisent pas le même réglage de session (`autoflush`) que la production | Le défaut n° 1 reste invisible | [L] |
| 118 relations sont chargées d'office | 11 à 13 requêtes SQL même pour un appel simple | [R] |
| Des écrans dépassent 1 000 lignes ([achats](frontend/src/app/dashboard/purchases/page.tsx) : 2 591) | Modifications risquées, règles dupliquées | [R] |

## 4. Processus métier

### 4.1 Vente, facturation, livraison

Parcours prévu : devis → commande → facture → paiement → bon de livraison à 72 h.

| Constat | Conséquence | Preuve |
|---|---|---|
| **La TVA est appliquée deux fois** : l'acompte est calculé sur le TTC, puis traité comme un montant HT ([invoice_service.py:431](backend/app/modules/invoicing/services/invoice_service.py#L431)) | Acompte de 41 772 F au lieu de 35 400 F ; total surfacturé de 11,6 % | [R] |
| **La validation ne revérifie pas le reste à facturer** ([ligne 778](backend/app/modules/invoicing/services/invoice_service.py#L778)) | Deux brouillons complets peuvent être validés | [R] |
| **Le BL copie les lignes de la facture** au lieu de celles de la commande ([delivery_service.py:291](backend/app/modules/delivery/services/delivery_service.py#L291)) | Après un acompte, rien de livrable ; le BL est ensuite réutilisé par les factures suivantes [L] | [R] |
| **La commande issue d'un devis reste en brouillon** ([quote_service.py:666](backend/app/modules/sales/services/quote_service.py#L666)) | 35 commandes sur 37 dans la base de développement, et aucune réservation | [R] |
| **Confirmer deux fois réserve deux fois** ([order_service.py:431](backend/app/modules/sales/services/order_service.py#L431)) | 60 unités réservées au lieu de 30 | [R] |
| **Le plafond de crédit est contournable** ([credit_service.py:16](backend/app/modules/crm/services/credit_service.py#L16)) | Facture de 100 000 F acceptée pour un plafond de 1 000 F | [R] |
| Quantité négative et remise de 150 % acceptées | Commandes à −5 000 F et à −500 F | [R] |
| Annuler une facture validée supprime son écriture ([ligne 893](backend/app/modules/invoicing/services/invoice_service.py#L893)) | Piste d'audit rompue ; une contre-passation est attendue | [L] |
| Une commande créée directement ne calcule pas de TVA | Total différent de celui du devis équivalent | [L] |

La base de développement ne contient aucun acompte surfacturé, car ses acomptes sont tous à 0 % de TVA. **La production reste à contrôler.**

### 4.2 Caisse

| Constat | Conséquence | Preuve |
|---|---|---|
| **Vente d'un produit stocké impossible** : relecture du mouvement avant son enregistrement ([stock_service.py:620](backend/app/modules/stock/services/stock_service.py#L620)) | Erreur 500 ; seules les lignes libres, sans produit, passent | [R] |
| **Rapport de clôture impossible** : `PosSessionSaleLine` n'existe pas ([pos_session_service.py:253](backend/app/modules/sales/services/pos_session_service.py#L253)) | Erreur 500 dès qu'il y a une vente | [R] |
| Le solde théorique du rapport additionne aussi le mobile money et le crédit ([ligne 264](backend/app/modules/sales/services/pos_session_service.py#L264)) | Faux écarts de caisse, une fois le rapport réparé | [L] |
| Une vente sans encaissement affiche le total comme reçu ([pos_service.py:199](backend/app/modules/sales/services/pos_service.py#L199)) | 7 000 F « reçus » pour 0 F encaissé | [R] |
| Le stock réservé à d'autres clients n'est pas contrôlé | Survente possible | [L] |

### 4.3 Stock et achats

| Constat | Conséquence | Preuve |
|---|---|---|
| **La validation d'une réception ne revérifie pas le reste à recevoir** ([reception_service.py:170](backend/app/modules/purchases/services/reception_service.py#L170)) | +20 unités pour 10 commandées | [R] |
| Chaque ligne de réception est enregistrée séparément ([ligne 189](backend/app/modules/purchases/services/reception_service.py#L189)) | Réception à moitié faite en cas d'erreur | [L] |
| Le stock de développement n'est pas fiable | 3 niveaux de stock, tous négatifs ; 5 BL livrés sans aucune sortie | [R] |
| Le dernier prix d'achat remplace le coût ([stock_service.py:572](backend/app/modules/stock/services/stock_service.py#L572)) | Valorisation et marges faussées ; un coût moyen pondéré est attendu | [L] |
| Libérer un produit libère toutes les réservations de la commande ([ligne 113](backend/app/modules/stock/services/stock_service.py#L113)) | Réservations perdues sur les autres lignes | [L] |
| Aucun verrou lors de la mise à jour du stock | Deux ventes simultanées peuvent se fausser | [L] |
| Une sortie supérieure au stock répond 500 au lieu de 400 | L'utilisateur ne comprend pas le refus | [R] |

### 4.4 Finance et indicateurs

| Constat | Conséquence | Preuve |
|---|---|---|
| Trois montants différents pour les créances | 2 239 740 F réels, 1 981 340 F sur l'indicateur, 3 323 240 F sur l'alerte | [R] |
| L'encaissé inclut des paiements en brouillon ([analytics.py:89](backend/app/modules/reporting/services/analytics.py#L89)) | 333 400 F de trop | [R] |
| La « marge brute » vaut le facturé TTC moins les dépenses ([ligne 143](backend/app/modules/reporting/services/analytics.py#L143)) | Ce n'est pas une marge : le coût des marchandises est absent | [L] |
| La balance mélange deux codifications (411 et 411000, 701 et 701000…) | Soldes éclatés sur plusieurs comptes | [R] |
| Un superadministrateur ne peut pas saisir de dépense ([expense_service.py:25](backend/app/modules/finance/services/expense_service.py#L25)) | Erreur 500 | [R] |

La paie et les RH n'ont pas fait l'objet de nouveaux scénarios. Leurs tests existants passent.

## 5. Fluidité des appels API

- **Bon point :** 2 à 10 appels par écran, sans doublon ni erreur [R].
- **Session expirée [R].** Si le renouvellement du jeton est refusé, la demande attend sa propre réponse ([client.ts:57](frontend/src/lib/api/client.ts#L57)). L'écran reste figé jusqu'au rechargement.
- **Changement de site impossible depuis l'en-tête [R].** Dès qu'un site est actif, `/select-agency` renvoie aussitôt à l'accueil ([agency-selection.ts](frontend/src/lib/agency-selection.ts)). Le test simulait un compte ayant deux sites.
- **Données de l'ancien site [L].** Après un changement, seuls l'utilisateur et la liste des sites sont rafraîchis ([useAuth.ts:110](frontend/src/hooks/useAuth.ts#L110)). Les autres données peuvent rester affichées jusqu'à 5 minutes.
- **Listes tronquées [L].** L'écran Ventes charge 100 éléments au plus, puis filtre et pagine sur place. Au-delà, des documents deviennent introuvables sans avertissement.
- **Limites non bornées [L].** 36 listes de l'API acceptent n'importe quelle valeur de `limit`.
- **Réponses lourdes [R].** `/core/auth/me` exécute 20 requêtes SQL et renvoie 33 Ko.

## 6. Rapidité d'exécution

**Appels isolés**, médiane de 4 mesures [R] :

| Appel | Petite base | Environ 3 900 factures |
|---|---:|---:|
| Indicateurs | 71 ms | 812 ms |
| Évolution des ventes | 46 ms | 421 ms |
| Statut des factures | 45 ms | 430 ms |
| Meilleurs clients | 38 ms | 396 ms |
| Meilleurs produits | 41 ms | 316 ms |
| La plupart des autres appels | 20 à 75 ms | – |

**Tableau de bord complet** : 9 appels simultanés par utilisateur, sur la base volumineuse [R] :

| Utilisateurs simultanés | Temps de chargement |
|---:|---:|
| 1 | environ 3 s |
| 2 | environ 8,5 s |
| 3 | environ 15 s |

Avec 5 utilisateurs, des appels ont dépassé 25 s. Sur la petite base, le même test prend 0,4 s pour un utilisateur et 1,9 s pour cinq.

**Cause.** Les rapports chargent toutes les factures et leurs lignes en mémoire, puis calculent en Python. Pendant ce temps, le serveur ne traite presque rien d'autre. Un calcul en SQL supprimerait l'essentiel de ce coût.

**Frontend.** La compilation de production réussit. Les pages chargent 103 à 250 Ko de JavaScript ; la plus lourde est Rapports (250 Ko), à cause des graphiques. Ce n'est pas la priorité.

## 7. Ergonomie et design

Revue selon les skills « better-* », « interface-review », « design-critique » et « dashboard-design ».

| Domaine | Couverture |
|---|---|
| Accessibilité, couleurs, mise en page, typographie, textes | 28 écrans, thème clair ; thème sombre sur 2 écrans |
| Animations | Lecture du code seulement |
| Clavier, lecteur d'écran, zoom 200 % | Non vérifié |

| Gravité | Domaine | Où | Aujourd'hui | Proposition | Pourquoi |
|---|---|---|---|---|---|
| Haute | Mise en page | Tableau de bord, 390 px | Le menu occupe environ la moitié de l'écran | Menu en tiroir | Inutilisable sur téléphone |
| Haute | Mise en page | Catalogue, Nouveau devis, Ventes, 390 px | Débordement de 430, 228 et 185 px | Cartes empilées ou tableau défilant dans son cadre | Actions hors écran |
| Haute | Couleurs | 28 écrans | Texte discret à 3,52:1, très discret à 2,04:1, alerte à 3,99:1, danger à 4,00:1 | Assombrir ces jetons jusqu'à 4,5:1 | Minimum WCAG AA pour ce texte |
| Haute | Accessibilité | Achats, plus 9 signalements sur d'autres écrans | Boutons, listes et champs sans nom | Ajouter des libellés | Champs muets au lecteur d'écran |
| Haute | Navigation | [header.tsx:34](frontend/src/components/layout/header.tsx#L34) | « Tableau de bord » affiché sur tous les modules | Titre et fil d'Ariane réels | L'utilisateur ne sait pas où il est |
| Moyenne | Textes | [Catalogue:49](frontend/src/app/dashboard/catalogue/page.tsx#L49) | « En stock » et « Rupture » sur la même fiche | « Produit stocké » pour le type | Informations contradictoires |
| Moyenne | Couleurs | Facturation | Reste en rouge même à 0 F ou sur une facture annulée | Rouge réservé aux montants dus | Le rouge perd son sens |
| Moyenne | Mise en page | Caisse | Le bouton « Nouvelle vente » couvre des actions et la pagination | Le placer dans l'en-tête | Erreurs de clic |
| Moyenne | Accessibilité | Ventes (25), caisse (42) | Cibles de moins de 24 px | 24 px au minimum, 40 px en caisse | Usage tactile et rapide |
| Moyenne | Cohérence | Ventes et Facturation | 6 icônes par ligne d'un côté, menu « ⋮ » de l'autre | 1 action principale et un menu | Un seul geste à apprendre |
| Moyenne | Mise en page | Comptabilité | 12 pastilles et des onglets au-dessus du titre | Titre d'abord, rubriques groupées | Trop de choix d'un coup |
| Moyenne | Parcours | Caisse, vente | L'écran s'ouvre sur l'historique | L'ouvrir sur la vente | C'est la tâche principale |
| Basse | Typographie | Tous | Textes de 10 et 11 px | 12 px au minimum | Lisibilité |
| Basse | Accessibilité | Tous | Même titre d'onglet ; pas de titre principal en caisse | Titre par page | Repérage entre onglets |
| Basse | Animations | Global | Réduction des animations prise en compte à 2 endroits | Règle globale | Confort des personnes sensibles |

**Verdict design : à corriger avant un usage mobile ou une exigence d'accessibilité.** Sur ordinateur, l'interface est cohérente et exploitable.

## 8. Plan proposé

Chaque correction du backend commencera par un test qui échoue. Un lot est terminé quand tous les tests passent et que ses scénarios sont rejoués à l'écran.

### Lot 1 – Bloquants

| Action | Résultat attendu |
|---|---|
| 1.1 Réparer la vente en caisse et le rapport de clôture (espèces seules dans le solde théorique) | Vente et clôture sans erreur |
| 1.2 Corriger la TVA des acomptes et des soldes | Total facturé = 118 000 F dans le scénario de test |
| 1.3 Contrôler le reste à facturer à la validation | Deuxième facture refusée |
| 1.4 Créer le BL depuis les lignes de la commande | Produits et quantités exacts |
| 1.5 Bloquer la double confirmation et la double réception ; réception en une seule transaction | 30 réservés, +10 en stock |
| 1.6 Ramener à la connexion quand la session expire | Plus d'écran figé |
| 1.7 Activer la règle `F821` et aligner les tests sur la production | Ces défauts seront détectés à l'avenir |

### Lot 2 – Fiabilité du métier

| Action | Résultat attendu |
|---|---|
| 2.1 Confirmer la commande dans le parcours devis (réservation, besoin d'achat, crédit) | Le stock suit les ventes |
| 2.2 Protéger le stock réservé, verrouiller les mises à jour, corriger la libération | Pas de survente |
| 2.3 Refuser les quantités négatives et les remises supérieures à 100 % ; messages 400 clairs | Plus d'erreur 500 sur une saisie invalide |
| 2.4 Réparer le changement de site et vider les données de l'ancien site | Bascule réelle |
| 2.5 Corriger les compteurs non cloisonnés | Totaux propres à chaque site |
| 2.6 Une seule définition des créances et de l'encaissé | Même montant partout |
| 2.7 Contre-passer au lieu de supprimer une écriture validée | Piste d'audit conservée |

### Lot 3 – Vitesse

| Action | Résultat attendu |
|---|---|
| 3.1 Calculer les rapports en SQL | Objectif : tableau de bord sous 1 s avec 3 900 factures, sur le même banc de mesure |
| 3.2 Paginer et filtrer côté serveur ; borner `limit` | Aucun document introuvable |
| 3.3 Réduire les relations chargées d'office et alléger `/core/auth/me` | Moins de requêtes par appel |

### Lot 4 – Ergonomie

| Action | Résultat attendu |
|---|---|
| 4.1 Menu mobile et tableaux adaptés | Aucun débordement à 390 px |
| 4.2 Contrastes, libellés et tailles de cible | Aucun signalement axe A/AA sur les 28 écrans |
| 4.3 Titres de page, « Produit stocké », couleur du reste, bouton de caisse | Écrans sans contradiction |
| 4.4 Actions de ligne et rubriques de Comptabilité harmonisées | Mêmes gestes partout |

### Lot 5 – Fond, à planifier séparément

- Coût moyen pondéré et vraie marge brute.
- Unification du plan comptable, avec reprise des soldes existants.
- Découpage des écrans de plus de 1 000 lignes.

### Précautions

- **Aucune donnée existante ne sera corrigée automatiquement.** Je fournirai un contrôle en lecture seule des acomptes surfacturés, des doubles factures et des doubles réceptions, à lancer sur la production.
- Toute migration sera testée sur une copie de la base.
- Chaque lot sera livré séparément, pour pouvoir revenir en arrière.

## 9. Décisions à prendre

| # | Question | Ma recommandation | Pourquoi |
|---|---|---|---|
| A | Quels lots lancer ? | Lots 1 et 2, puis 3 et 4 | Argent et stock d'abord |
| B | Quand réserver le stock ? | À la validation du devis | C'est l'engagement du client. En contrepartie, un client qui ne paie pas immobilise du stock |
| C | Dépassement du plafond de crédit ? | Bloquer, avec dérogation d'un responsable | Protège sans arrêter la vente |
| D | Facture validée à annuler ? | Avoir ou contre-passation, jamais de suppression | À confirmer avec le comptable |
| E | TVA de l'acompte ? | Acompte ventilé en HT et TVA, au taux de la commande | À confirmer avec le comptable |
| F | Assombrir les couleurs trop claires ? | Oui, sans changer la teinte | Change légèrement l'aspect visuel |

Répondre « OK lots 1 et 2 » suffit : les recommandations B à E s'appliqueront. La F ne concerne que le lot 4.

## 10. Réalisation des lots 1 et 2

Les 14 actions des lots 1 et 2 sont faites, sur la branche `fix/diagnostic-lots-1-2`.

### Vérifications

| Contrôle | Résultat |
|---|---|
| Tests backend | 243 réussis, dont 32 nouveaux qui échouaient avant correction |
| Tests frontend et console | 310 et 141 réussis |
| Accès simultanés, sur PostgreSQL | Pas de survente, de double facture ni de double réception |
| Migration | Aller, retour, aller : sans perte de lignes sur une copie de la base SQLite ; sans erreur sur une base PostgreSQL vide |
| Écran, sur une copie de la base | Plafond et dérogation, changement de site, session expirée, tableau de bord et clôture de caisse conformes |

Quatre scripts isolés échouaient déjà avant ces travaux et échouent toujours : `test_sale_modes.py`, `test_smoke.py`, `test_variant_flow.py`, `test_export_flow.py`.

### Défauts découverts en chemin, corrigés aussi

- Les totaux de pagination comptaient les données des autres entreprises.
- Deux ventes simultanées pouvaient recevoir le même numéro, ce qui provoquait une erreur 500.
- Un plafond de crédit saisi depuis un établissement était ignoré pour les devis plus anciens du même client.

### Ce qui change pour les utilisateurs

- Valider un devis confirme la commande et réserve le stock disponible.
- Un dépassement de plafond bloque la vente. Les rôles administrateur et manager peuvent l'autoriser ; la dérogation est tracée.
- Une facture déjà validée ne se supprime plus, même remise en brouillon : elle s'annule, et son écriture est corrigée en négatif (section 11).
- Le rapport de clôture distingue la part des ventes en espèces.

### Limites connues

- L'encours comparé au plafond est celui de l'établissement actif, pas de toute l'entreprise.
- Si deux personnes créent au même instant le tout premier document d'un type, l'une peut recevoir une erreur et doit recommencer.
- Les commandes restées en brouillon avant la correction n'ont pas été modifiées.
- Au démarrage, les deux serveurs ajoutent chacun les nouvelles permissions, qui apparaissent donc en double (56 l'étaient déjà). Les droits accordés restent corrects.

### Contrôle des données existantes

Commande, en lecture seule : `python backend/scripts/check_business_anomalies.py`. Sur la base de développement, elle signale 39 cas : 35 devis validés dont la commande est restée en brouillon, 3 stocks négatifs et 1 facture supérieure de 750 F à sa commande. Aucun acompte surfacturé, aucune double facture, aucune double réception.

### Réponses comptables

Voir la section 11 : l'AUDCIF tranche l'annulation et sa date. Seul le traitement de l'acompte reste à confirmer.

### Mise en production

1. Sauvegarder la base.
2. Lancer le contrôle ci-dessus et traiter les cas signalés.
3. Appliquer la migration (`alembic upgrade head`), puis redémarrer les serveurs.

## 11. Conformité à l'AUDCIF

Source : Acte uniforme relatif au droit comptable et à l'information financière (26/01/2017), lu en entier. Cette lecture ne remplace pas l'avis de l'expert-comptable.

### Réponse aux trois questions

| Question | Réponse | Base | Dans l'ERP |
|---|---|---|---|
| Comment annuler une facture validée ? | Par inscription **en négatif** des montants, dans les mêmes colonnes. Ni suppression, ni inversion débit/crédit | Art. 20 al. 2, art. 22-2° | Corrigé : la première version inversait débit et crédit |
| À quelle date ? | À la date de la correction. Si la période est clôturée, au premier jour de la période ouverte, en mentionnant la date d'origine | Art. 16, 22-3° et 22-4° | Corrigé : la date d'origine figure dans le libellé, et l'écriture exacte suit la correction |
| Comment traiter l'acompte et sa TVA ? | L'AUDCIF ne le dit pas. La TVA relève du Code général des impôts, absent du dossier | – | **À confirmer**, voir ci-dessous |

### Acompte : point à trancher avec le comptable

L'ERP enregistre l'acompte facturé directement en ventes (compte 701). Le plan de comptes prévoit pourtant le compte **4191 « Clients, avances et acomptes reçus »**, et l'article 59 demande de rattacher chaque produit à son exercice. Un acompte encaissé en décembre pour une livraison en janvier gonfle donc le résultat de décembre.

Ma recommandation : enregistrer l'acompte en 4191, puis le solder à la facture finale. Je ne l'ai pas modifié, car cela change la présentation des comptes.

### Autres écarts relevés

| Article | Exigence | État de l'ERP |
|---|---|---|
| 20 al. 3 | Une erreur significative sur un exercice antérieur se corrige par le report à nouveau, avec mention dans les Notes annexes | L'ERP l'inscrit par nature dans l'exercice en cours (logique de l'art. 61). Le comptable doit reclasser si l'erreur est significative |
| 22-2° | Aucune suppression après validation | Conforme. La réouverture d'un exercice supprimait des écritures : corrigé |
| 22-2° et 22-3° | Validation au moins mensuelle et clôture informatique au moins trimestrielle | **Absent** : seul l'exercice entier se clôture |
| 44 | Stocks évalués au coût moyen pondéré ou en premier entré, premier sorti | **Absent** : prévu au lot 5 |
| 19 et 66 | Livre-journal, grand-livre, balance et livre d'inventaire | Livre d'inventaire **non produit** |
| 24 | Pièces conservées dix ans | À garantir par la politique de sauvegarde |

## 12. Réalisation des lots 3 et 4

Branche `feat/diagnostic-lots-3-4`, créée à partir de celle des lots 1 et 2.

### Lot 3 – Vitesse

Mesures sur la même base d'environ 3 900 factures que la section 6 :

| Mesure | Avant | Après |
|---|---:|---:|
| Tableau de bord, 1 utilisateur | environ 3 s | 0,16 s |
| Tableau de bord, 3 utilisateurs simultanés | environ 15 s | 0,37 s |
| Tableau de bord, 5 utilisateurs simultanés | plus de 25 s | 0,63 s |
| `/core/auth/me` | 20 requêtes SQL, 33 Ko | 8 requêtes, 4 Ko |
| Liste des commandes | 28 requêtes SQL | 14 |
| Liste des catégories | 27 requêtes SQL | 6 |

- Les rapports sont calculés par la base. Les résultats sont identiques à l'ancien calcul sur 112 comparaisons.
- Devis et commandes sont cherchés, filtrés et paginés par le serveur. Les autres listes et les sélecteurs sont lus en entier, page par page.
- Aucune liste n'accepte plus de 1 000 lignes par appel.

Défauts découverts et corrigés :

- La fiche d'un paiement ou d'une dépense devenait « introuvable » au-delà des 100 dernières pièces.
- Les factures d'une commande étaient cherchées seulement parmi les 100 dernières.

### Lot 4 – Ergonomie

| Contrôle automatique, 28 écrans | Avant | Après |
|---|---:|---:|
| Signalements axe A/AA, thème clair | 28 écrans touchés | 0 |
| Signalements axe A/AA, thème sombre | non mesuré | 0 |
| Écrans qui débordent à 390 px | 5 | 0 (1 px d'arrondi dans Paramètres) |

- **Mobile :** menu en tiroir ; les tableaux défilent dans leur cadre.
- **Couleurs :** textes et états assombris sans changer de teinte, y compris dans les palettes optionnelles. Texte de 12 px au minimum.
- **Repérage :** le fil d'Ariane et le titre de l'onglet indiquent la vraie page.
- **Ventes :** une action principale par ligne et un menu, comme en Facturation.
- **Comptabilité :** rubriques groupées en cinq familles à gauche, titre en premier.
- **Caisse :** elle s'ouvre sur la vente, avec des boutons de 40 px ; « Nouvelle vente » ne couvre plus la liste.

Défaut découvert et corrigé : dans l'onglet Commandes, « Confirmer » validait **le devis portant le même numéro interne**, et non la commande. Des devis ont pu être confirmés par erreur.

### Limites

- Lecteur d'écran, navigation complète au clavier et zoom à 200 % : non vérifiés. Le contrôle automatique ne couvre qu'une partie des critères.
- Les écrans de détail et les fenêtres de saisie n'ont pas été mesurés un par un.
- La console d'administration n'a pas été modifiée.

## 13. Plan comptable et comptes auxiliaires

### Comparaison avec la liste fournie

La liste (1 315 comptes) ne peut pas servir seule de référence : les classes 71 à 76 y manquent presque entièrement et une vingtaine de comptes y portent un mauvais numéro (TVA en 4334 au lieu de 4434, banques en devises en 5212 au lieu de 5215…). Chaque écart a donc été arbitré selon la structure du SYSCOHADA révisé et recoupé avec le plan SYCEBNL quand c'était possible. Ces arbitrages ont ensuite été contrôlés avec deux autres documents (voir ci-dessous).

| Correction du plan implémenté | Nombre |
|---|---:|
| Intitulés qui désignaient un autre compte | 21 |
| Comptes manquants ajoutés | 11 |
| Comptes étrangers au plan retirés | 15 |
| Intitulés corrigés au total, coquilles et accents compris | 724 |

Exemples d'intitulés faux : 4452 (« TVA récupérable sur achats » portait un autre nom), 194 (pertes de **change**), 711 (à l'**exportation**), 754 (cessions **courantes**), 6515, 6714, 4731.

Détail complet et justification : [chart_corrections.py](backend/scripts/chart_corrections.py).

### Contrôle avec les documents fournis ensuite

| Document | Nature | Résultat |
|---|---|---|
| « Ohada_syscohada_plan_comptable.pdf », janvier 2007 | **Ancien** SYSCOHADA de 2000, abrogé par l'article 112 de l'AUDCIF ; ne s'applique plus depuis le 01/01/2018 | Ne peut pas servir de référence |
| « Exemple application états financiers.pdf » | Guide d'application du SYSCOHADA **révisé** | Plan conforme pour tous les comptes employés dans le guide, après deux corrections : 2714 « Créances de location-financement » et ajout du 4856 |

Le document de 2007 contient notamment les comptes 20 (charges immobilisées), 201, 202, 206, 486 et 687, supprimés par la réforme. Il lui manque les instruments de monnaie électronique (55), les actifs biologiques et la location-acquisition. Le reprendre aurait rendu le plan non conforme. 1 170 comptes sont communs aux deux versions, dont 521 (banques) et 571 (caisse).

**Le plan n'est donc pas encore marqué comme définitif** : le comptable doit valider la version révisée.

### Défauts corrigés dans les états financiers

- Le bilan **ajoutait** les amortissements et dépréciations à l'actif au lieu de les déduire.
- Il ignorait les clients créditeurs (419), les dettes hors activités ordinaires (48) et les pertes reportées (129).
- Le compte de résultat ignorait toute la classe 8.
- La TVA récupérable était classée en dette.

Un test vérifie désormais, compte par compte, que le bilan s'équilibre.

### Comptes auxiliaires des tiers

- Compte collectif suivi du numéro, sur **sept chiffres fixes** : client n° 1 au 4111 → **4111001** ; fournisseur n° 1 au 4011 → **4011001**. Une saisie courte (41111) est complétée automatiquement.
- Chaque compte collectif accepte donc 999 numéros. Au-delà, il faut allonger le format (`AUXILIARY_ACCOUNT_LENGTH`) avant d'atteindre la limite.
- Saisie facultative à la création et à la modification : Contacts, Achats, caisse et devis. Le prochain numéro libre est proposé.
- Un numéro n'appartient qu'à un tiers. Il est présent dans l'import, l'export, la recherche et le grand livre auxiliaire.
- Un tiers peut être client **et** fournisseur : il a alors deux grands livres.
- Les écritures restent centralisées au 411 et au 401.

### Reste à faire de votre côté

- Faire valider par le comptable le plan **révisé** (1 407 comptes).
- En production, vérifier que chaque compte de trésorerie pointe sur 521000 (banque) ou 571000 (caisse). C'est fait sur la base de développement.
- D'anciennes écritures utilisent encore l'ancienne codification (411, 4431, 511, 531…). Elles ne sont pas modifiées ; leur reprise relève du lot 5.

## 14. Ergonomie du module Paie / RH

Mesure sur une copie de la base, avec 6 salariés, 4 périodes et tous les états : 7 pages, leurs onglets, fenêtres, menus et erreurs, en clair, en sombre et à 390 px de large.

### Contraste

- **Défaut trouvé, en mode sombre seulement :** onglets actifs et lignes TOTAL des déclarations en blanc sur blanc (contraste 1,18:1, pour 4,5:1 exigé). Corrigé ; un test interdit désormais cette combinaison dans tout le frontend.
- Les champs avaient un fond noir en sombre et aucun repère visible au clavier. Ils utilisent maintenant les champs communs.

### Parcours

- **Le lot de paie disparaissait au rechargement**, avec les boutons « Valider » et « Payer ». `GET /payroll/periods` renvoie maintenant le résumé du lot, et une seule étape est proposée à la fois.
- Valider un lot ou un bulletin, et faire avancer une déclaration, demandent une confirmation avec les montants ou la conséquence. Le paiement demande la date et la banque ou la caisse.
- « Ajouter une prime » ouvre une vraie fenêtre, au lieu de trois questions du navigateur.
- La liste des bulletins affiche le nom du salarié. Les états sont en français et en couleur.
- L'export d'une déclaration porte sur l'onglet affiché (2 boutons au lieu de 6).
- La fiche salarié est découpée en sections, et les erreurs s'affichent sous le champ concerné.
- La RICF estimée suit les paramètres de paie ; elle était figée à 11 000 FCFA par part.
- Suivi d'une suppression : le message nommait le niveau suivant au lieu de celui qui venait de valider.

### Effet sur toute l'application

- Une fenêtre ouverte sans bouton dédié rend le focus clavier à l'élément d'origine en se fermant.
- Les en-têtes de colonnes triables ont le même style que les autres.

### À décider

- **Veuf ou veuve sans enfant :** le calcul donne 2 parts fiscales, alors que la règle écrite dans le code en annonce 1. À trancher avec le comptable ; le calcul n'a pas été modifié.
- Deux primes de même code sur un bulletin : la seconde remplace la première. L'écran le signale ; aucune suppression de prime n'est encore possible.

## 15. Fenêtres de saisie, tiers, bons de commande, sections et annulation de devis

### Fenêtres de saisie

- Tous les formulaires d'ajout de l'ERP et de la console s'ouvrent dans une fenêtre, sur un fond flouté. Échap la ferme et le focus clavier y reste. Une adresse `/new` ouvre la liste avec la fenêtre.
- « Ajouter un tiers » propose client, fournisseur ou **autre tiers** (type libre et compte pris dans les classes 1 à 5). Le module Achats utilise la même fenêtre.
- La période de paie se choisit dans un calendrier.

### Devis

- **Sections** : titres et sous-totaux sur le devis, la commande, la facture et leurs PDF. Elles ne figurent pas sur les bons de livraison ni sur les bons de commande.
- **Annuler** (devis confirmé, non facturé) : après confirmation, la commande est supprimée, les quantités réservées sont libérées et le bon de commande fournisseur non confirmé est annulé. **Remettre en devis** rend ensuite le devis modifiable, sans confirmation. Un devis annulé ne peut pas être confirmé directement.

### Bon de commande depuis un devis

- Un seul bon par devis confirmé, sans fournisseur (« À répartir »), avec les prix d'achat du catalogue. La référence du devis reste interne.
- Le PDF se compose dans une fenêtre : fournisseur et produits à inclure. Le bon enregistré n'est pas modifié. **Plus aucun PDF de bon de commande n'affiche de prix.**
- Le système ne garde pas la trace des produits déjà envoyés à chaque fournisseur.

### Défauts trouvés et corrigés

- **Modifier un tiers pouvait échouer** (erreur 500) lorsque sa fiche était chargée sans ses adresses.
- La version locale d'un tiers partagé perdait l'adresse et les contacts, et son nom disparaissait des anciens devis, factures, paiements et achats.
- **Tout devis ouvert paraissait modifié** : l'enregistrement automatique le réécrivait après une minute.
- Un superadministrateur ne pouvait pas créer de dépense.
- Les onglets d'un devis confirmé (Notes, Autres informations) étaient inaccessibles.

### Notes internes

- Les « Notes internes (non imprimées) » d'un devis étaient imprimées sur son PDF ; elles n'y figurent plus.

### Défauts vus lors de la mise en production

- Modules `reportlab` et `qrcode` absents de `requirements.txt` : PDF sans filigrane ni numéro de page, étiquette QR en erreur. Ajoutés, et un test compare désormais les imports aux dépendances déclarées.
- **Relances clients inutilisables** : deux colonnes manquaient et la relance était enregistrée sans son entreprise. L'écran répondait à tort « Relance déjà enregistrée ». Un test vérifie désormais que les migrations créent toutes les colonnes attendues.
