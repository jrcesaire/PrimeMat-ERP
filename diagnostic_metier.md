# Diagnostic métier — ERP Matériaux de construction

> **Périmètre évalué** : Vente, Paie & RH, Comptabilité, Facturation, puis extension du 15/12/2026 aux modules Point de vente, Contact, Catalogue, Stock, Livraison, Paiements, Dépenses, Trésorerie et Achats.
> **Cible** : `D:\Travail\Projets\JR\ERP Matériaux de construction`
> **Date** : 15/12/2026 · **Version** : 1.1 · **Auteur** : Cline
> **Méthode** : lecture du code backend (FastAPI / SQLAlchemy) et des écrans frontend, cartographie des services et des statuts, revue multi-lentilles « review-team » (correction, sécurité, architecture, qualité, simplicité, performance, tests) et lentilles « founder » (board, CFO, pricing, concurrence, opérations).
> **Preuve d'exécution** : `python test_payroll.py` → **103 contrôles passés** (moteur de paie 2026) ; `python -m pytest -q` → **196 tests passés** ; test isolé de numérotation à deux entreprises → collision historique corrigée et couverte par `tests/test_sequence_company.py`.

> ⚠️ **Portée et limites** : ce document est un **diagnostic statique et fonctionnel**, pas un audit exhaustif ni un audit légal. Aucun test de bout en bout complet des quatre processus n'a été exécuté sur une base de production. Les prix concurrents cités sont publics et datés ; les hypothèses commerciales non sourcées sont explicitement signalées. Les conclusions comptables, fiscales et sociales doivent être validées par un expert-comptable et un expert paie avant mise en production.

---

## 0. Synthèse exécutive

### 0.1 Verdict

Le produit n'est **pas un prototype** : les modèles, les services, les écritures OHADA, le moteur de paie et l'interface existent réellement, avec une profondeur métier rare sur les **tôles BAC multi-longueurs**, la **caisse**, le **multi-établissement** et la **paie ivoirienne 2026**. Le socle est crédible.

En revanche, l'ERP **n'est pas encore apte à une exploitation comptable sérieuse sans corrections bloquantes**. Quatre ruptures structurent le risque :

1. **La vente ne consomme pas le stock** : les réservations sont posées mais jamais transformées en sortie ; le stock physique ne baisse pas à la livraison.
2. **La chaîne achat/vente est rompue** : le « besoin d'achat » calculé par la confirmation de commande n'est **pas persisté** et l'événement émis n'a **aucun abonné**.
3. **La comptabilité peut diverger silencieusement du métier** : règlements fournisseurs partiels non comptabilisés, paiement de la paie non comptabilisé, écritures automatiques en échec avalées sans alerte.
4. **Le multi-entreprise n'est pas fiable** : la numérotation des documents utilise `company_id = 1` par défaut, ce qui casse les références uniques dès qu'une deuxième entreprise existe.

### 0.2 Notes par processus

| Processus | Note logique métier | Maturité | Risque dominant |
|---|---:|---|---|
| **Vente** | **5 / 10** | Flux devis → commande → facture → paiement → BL très complet, mais stock et approvisionnement non bouclés | Stock faux, sur-vente, promesse « sans stock » non tenue |
| **Facturation** | **5 / 10** | Acomptes, solde, TVA héritée, relances, PDF, envoi WhatsApp ; mais avoirs et échéances incomplets | Numérotation multi-entreprise, brouillons comptés comme facturés, avoirs non traçables |
| **Comptabilité** | **6 / 10** | Plan OHADA, journaux, équilibre, idempotence, verrouillage d'exercice, TVA, immobilisations | Écritures manquantes silencieuses, lettrage à deux vérités, bilan et TVA perfectibles |
| **Paie & RH** | **7 / 10** | Moteur sûr (AST), barème ITS 2026, RICF, CNPS plafonnée, bulletins PDF, déclarations | Lots duplicables, prorata/absences absents, conformité CI incomplète (CMU, FDFP, État 301, DISA) |
| **Transverse / SaaS** | **4 / 10** | Multi-agences, rôles, audit, PDF, sauvegarde ; mais isolation documentaire et événements non opérationnels | Numérotation, absence d'abonnés aux événements, pas d'offline |

> Les neuf modules complémentaires (Point de vente, Contact, Catalogue, Stock, Livraison, Paiements, Dépenses, Trésorerie, Achats) sont évalués séparément en **section 14**, avec leurs constats, notes et priorités.

### 0.3 Top 10 des constats

| # | ID | Processus | Sévérité | Constat | Impact business |
|---|---|---|---|---|---|
| 1 | **C-01** | Comptabilité | 🔴 Critique | Les règlements fournisseurs cumulent `paid_amount` mais une seule écriture est générée par facture (idempotence sur `invoice.id`) | Dette fournisseur et trésorerie surévaluées dès le 2ᵉ règlement |
| 2 | **V-01** | Vente | 🔴 Critique | Aucune sortie de stock à la livraison ; les réservations ne sont jamais consommées | Stock théorique faux, réappro inutile, sur-vente |
| 3 | **P-01** | Paie | 🔴 Critique | Un lot de paie peut être généré plusieurs fois pour la même période | Doubles bulletins, double comptabilisation, double paiement |
| 4 | **F-01** | Facturation | 🔴 Critique | `SequenceService.next_value()` utilise `company_id = 1` par défaut ; ~20 appels ne passent pas l'entreprise — **collision confirmée par test** | Collisions de références, deuxième entreprise bloquée |
| 5 | **V-02** | Vente/Achats | 🔴 Critique | Le besoin d'achat n'est ni stocké ni consommé ; `purchase.need.created` n'a aucun abonné | Distribution sans stock et mode hybride non opérationnels |
| 6 | **C-05** | Comptabilité | 🔴 Critique | Les échecs de comptabilisation automatique sont avalés (`except Exception`) ; la facture reste `posted` | Écart comptable invisible, clôture impossible à justifier |
| 7 | **C-02** | Paie/Compta | 🔴 Critique | Le paiement d'un lot de paie ne génère aucune écriture de décaissement (D 422 / C 521) | Compte 422 créditeur perpétuel, trésorerie fausse |
| 8 | **F-02** | Facturation | 🟠 Haute | Les factures **brouillon** comptent dans le « déjà facturé » d'une commande | Commande bloquée, vente impossible à clôturer |
| 9 | **P-02** | Paie | 🟠 Haute | Aucun prorata entrée/sortie ni déduction d'absence ; les jours travaillés sont décoratifs | Paie erronée pour les embauches/départs en cours de mois |
| 10 | **C-03** | Comptabilité | 🟠 Haute | Le total d'actif **additionne** les amortissements/dépréciations au lieu de les déduire | Bilan surévalué et non équilibré |

### 0.4 Ce qui est déjà solide

- **Moteur de paie** : évaluation sûre par AST (pas d'`eval`), barème ITS 2026, RICF, CNPS plafonnée à 45 × SMIG, paramétrable sans code. Les exemples officiels sont reproduits au centime et **59 contrôles** passent.
- **Comptabilité OHADA** : plan SYSCOHADA et SYCEBNL, alias de comptes, écritures équilibrées, idempotence par `source_type/source_id`, verrouillage des exercices clôturés, annulation/reprise symétrique des paiements.
- **Tôles BAC** : la formule `Σ(quantité × longueur × prix)` est portée du devis à la commande, à la facture et au BL manuel, sans perte des coupes.
- **Traçabilité** : audit des suppressions, remises en brouillon, paiements ; PDF ; envoi WhatsApp/e-mail.
- **Multi-établissement** : filtrage automatique par entreprise et agence, surcharge locale des données de socle (copy-on-write).
- **Caisse** : sessions, clôture automatique, rapport d'écart, mouvements de fonds.

### 0.5 Recommandation générale

> **Ne pas vendre « comptabilité fiable » ni « paie conforme » avant les corrections P0.** Positionner d'abord le produit comme **ERP de négoce de matériaux assisté**, avec 3 à 5 clients pilotes, clôture mensuelle accompagnée et réconciliation contradictoire. La valeur est réelle ; la confiance se gagne sur l'intégrité des chiffres, pas sur le nombre d'écrans.

---

## 1. Cartographie des flux observés

### 1.1 Flux transversal

```text
Prospect / Client
      │
      ▼
   DEVIS ──(confirmation)──► COMMANDE ──(confirmation)──► Réservation stock
      │                         │                              │
      │                         │                              └──► Besoins d'achat (RETOURNÉS, NON PERSISTÉS)
      │                         │
      │                         ├──► BON DE LIVRAISON (manuel ou planifié au 1er paiement +72 h)
      │                         │        └──► Aucun mouvement de stock, aucun retour vers la commande
      │                         │
      │                         └──► FACTURE (brouillon ou comptabilisée)
      │                                   ├──► Écriture : D 411 / C 701 + C 4431
      │                                   └──► Paiement : D 511|531 / C 411
      │
      └──► Vente comptoir (POS) : commande « pos » → sortie stock → facture → paiement → ticket
```

### 1.2 Modules et responsabilités observés

| Domaine | Services principaux | Points d'entrée | Statuts réellement utilisés |
|---|---|---|---|
| Devis | `QuoteService` | `/sales/quotes` | `draft`, `confirmed` |
| Commandes | `OrderService`, `PosService` | `/sales/orders`, `/sales/pos` | `draft`, `confirmed`, `delivered`, `cancelled` |
| Stock | `StockService` | `/stock/*`, appels internes | mouvements `inbound/outbound/transfer/adjustment/loss/damage/return` |
| Livraison | `DeliveryService` | `/delivery/*` | `draft`, `pending`, `in_progress`, `delivered`, `completed`, `cancelled` |
| Facturation | `InvoiceService`, `DunningService` | `/invoicing/invoices` | `draft`, `posted`, `paid`, `partially_paid`, `cancelled` |
| Paiements | `PaymentService` | `/payments` | `draft`, `paid` (et `pending` toléré en compta) |
| Comptabilité | `LedgerService`, `PostingService`, `VATService`, `OHADAService`, `FinancialService` | `/accounting/*` | écritures `draft`, `posted` ; exercices `open`, `closed` |
| Paie | `PayslipService`, `RuleEngine`, `DeclarationService` | `/payroll/*` | bulletins `draft`, `verify`, `done`, `paid` ; lots `draft`, `validated`, `paid` |

### 1.3 Statuts et champs déclarés mais jamais utilisés

| Élément | Constat | Conséquence |
|---|---|---|
| `SalesOrderStatus.PROFORMA`, `RESERVED`, `SHIPPED`, `RETURNED` | Jamais affectés dans le code | Le parcours affiché est plus riche que le parcours réel ; pas de retour |
| `InvoiceStatus.PROFORMA`, `CREDIT` | Jamais affectés | Les avoirs ne se traduisent pas en statut de facture |
| `SalesOrderLine.quantity_purchased`, `quantity_delivered` | Jamais mis à jour | Suivi d'approvisionnement et « reste à livrer » faux |
| `QuoteUpdate.status`, `SalesOrderUpdate.status` | Acceptés par le schéma mais ignorés par le service | Contrat d'API trompeur |
| `Partner.credit_limit`, `payment_terms_days` | Stockés, jamais appliqués | Aucun contrôle de crédit, aucune échéance par défaut |
| `ExchangeRate` | CRUD existe, jamais utilisé dans la comptabilisation | Multi-devises comptabilisé 1:1 |

---

## 2. Processus Vente

### 2.1 Flux réel observé

1. **Devis** (`QuoteService.create_quote`) : lignes standard ou BAC, variantes, prix résolus, remise ligne, remise globale, TVA en métadonnée, expédition, commercial, validité par défaut +1 mois.
2. **Confirmation** (`confirm_quote`) : crée une **commande brouillon**, recopie montants, TVA, remise, expédition, coupes, adresse de facturation, commercial. L'opération est idempotente : un second appel renvoie la commande existante.
3. **Confirmation de commande** (`confirm_order` → `analyze_fulfillment`) : pour chaque ligne, calcule le disponible, réserve le stock, calcule `to_purchase`, **retourne** les besoins et émet deux événements.
4. **Facturation** (`InvoiceService.create_from_order`) : totale, acompte %, acompte fixe ou solde ; conserve les coupes ; hérite de la TVA du devis ; ajoute expédition et remise globale en pied.
5. **Paiement** (`PaymentService.create_payment`) : contrôle la facture, le sur-paiement, met à jour `paid_amount` et le statut, comptabilise, puis **planifie un BL à +72 h**.
6. **Livraison** (`DeliveryService`) : BL manuel depuis la commande (coupes copiées) ou BL planifié depuis la facture (sans coupes), transitions de statut contrôlées, aucun impact stock.
7. **Clôture de vente** (`close_order`) : exige une facture active **entièrement payée** et tous les BL `delivered`/`completed`, puis passe la commande à `delivered`.

### 2.2 Règles métier correctement implémentées

- **Formule BAC** : `Σ(quantité × longueur × prix)` conservée dans `QuoteLine.compute_totals`, `build_order_line_from_quote`, `InvoiceLine.compute_totals`.
- **Modes de vente** : `unit`, `length`, `dual` dérivés de la catégorie ; le devis refuse une vente au mètre sur un produit vendu à l'unité et convertit une pièce standard en coupe.
- **Prix** : base + écarts d'attributs, prix absolu de variante prioritaire (`resolve_prices`).
- **Disponibilité produit/agence** : `assert_available` empêche de vendre un produit retiré de l'établissement, même en forgeant l'identifiant.
- **Modes de fulfillment** : `stock`, `direct`, `hybrid` sont reconnus ; le type `on_demand` ne touche jamais au stock.
- **Annulation/reprise** : brouillon uniquement, garde-fous facture/BL, libération des réservations, audit.

### 2.3 Incohérences et ruptures

#### V-01 — 🔴 Critique — Le stock n'est jamais consommé par une vente

- **Preuve** : `stock_service.py:192-267` ne connaît que les mouvements explicites ; seuls le POS (`pos_service.py:128-144`) et la réception fournisseur (`reception_service.py:189`) appellent `record_movement`. Aucun appel depuis `DeliveryService`, `InvoiceService` ou `OrderService` à la livraison.
- **Effet** : `quantity_on_hand` ne baisse jamais pour une vente classique ; `quantity_reserved` augmente à la confirmation et **reste bloqué** (aucune consommation, seule la remise en brouillon libère). Le disponible diminue donc à vie, le stock physique et le stock théorique divergent, et une même marchandise peut être revendue.
- **Scénario** : 100 sacs en stock ; commande de 80 confirmée → 20 disponibles ; livraison effectuée → toujours 100 en stock et 80 réservés ; le stock réel est 20 mais tous les écrans affichent 100 (dont 80 réservés).
- **Correction** : à la validation du BL (ou à la facturation si le BL est optionnel), consommer la réservation et créer un mouvement `outbound` par ligne/warehouse ; mettre à jour `SalesOrderLine.quantity_delivered` ; refuser une quantité livrée supérieure au commandé ; test d'intégration stock → BL → facture.

#### V-02 — 🔴 Critique — Le besoin d'achat est un retour de fonction, pas un objet métier

- **Preuve** : `order_service.py:448-522` construit `needs`, le renvoie dans la réponse HTTP et émet `purchase.need.created`. Aucun `@event_bus.subscribe` n'existe dans le dépôt (`shared/events.py` ne contient que le bus) ; aucune entité « besoin d'achat » n'est créée.
- **Effet** : la promesse « distribution sans stock » et « mode hybride » ne fonctionne pas au-delà de l'écran. Le besoin disparaît dès que l'utilisateur quitte la page ; les achats sont des demandes manuelles sans lien avec la commande client.
- **Correction** : persister un `PurchaseNeed` (commande, ligne, quantité, statut, commande fournisseur liée), brancher un abonné idempotent, exposer un écran « Besoins à traiter » et mettre à jour `quantity_purchased` à la réception.

#### V-03 — 🟠 Haute — La commande directe contourne les règles du devis

- **Preuve** : `order_service._build_line` (`order_service.py:42-125`) ne vérifie ni `sale_mode`, ni la présence de coupes, ni la positivité des longueurs/quantités, ni l'appartenance de la variante au produit. `quote_service.prepare_line_data` (lignes 123-229) le fait.
- **Effet** : une création de commande via l'API peut vendre un produit « unité » au mètre, une quantité négative, une remise > 100 %, ou une variante d'un autre produit. Les mêmes données passent ensuite en facture et en comptabilité.
- **Correction** : réutiliser `prepare_line_data` pour toute ligne de commande/facture/POS, ajouter des contraintes Pydantic (`quantity > 0`, `0 ≤ discount ≤ 100`, `length > 0`) et des tests de non-contournement.

#### V-04 — 🟠 Haute — La vente comptoir n'est pas atomique

- **Preuve** : `pos_service.py:103-144` crée et **commit** la commande, puis écrit la sortie de stock et commit encore ; `create_from_order(..., post=True)` crée et **commit** la facture et son écriture ; le contrôle d'encaissement insuffisant (`pos_service.py:155-161`) intervient **après**. Une erreur à ce stade laisse une vente, un mouvement de stock et une facture comptabilisée sans paiement.
- **Effet** : tickets orphelins, stock décrémenté sans recette, caisse incohérente. La vente est une transaction métier unique, mais le code la découpe en quatre transactions distinctes.
- **Correction** : une seule unité de travail (session/transaction) ou saga avec compensation explicite ; valider l'encaissement **avant** toute écriture ; test de panne injectée entre chaque étape.

#### V-05 — 🟠 Haute — Le POS ignore les lignes au mètre et autorise le stock négatif

- **Preuve** : `pos_service.py:132` conditionne la sortie de stock à `not line.sell_by_length` : une tôle BAC vendue au comptoir ne bouge pas. `stock_service.py:241-243` décrémente sans contrôle de disponibilité ni refus de négatif.
- **Effet** : ventes de tôles invisibles en stock ; ventes d'articles au-delà du disponible → stock négatif silencieux, valorisation fausse.
- **Correction** : traiter les lignes au mètre par conversion vers l'unité de stock (ml/kg/pièce), contrôler `available` avant sortie, refuser ou alerter sur stock négatif selon paramètre.

#### V-06 — 🟠 Haute — La validité du devis et les retours ne sont pas gérés

- **Preuve** : `confirm_quote` (`quote_service.py:666-731`) ne compare jamais `valid_until` à la date du jour. Les statuts `returned` et les avoirs de vente ne sont jamais posés ; aucun service de retour marchandise n'existe.
- **Effet** : un devis expiré depuis six mois peut être confirmé au prix ancien. Un retour client ne peut être traité que par une note de crédit comptable manuelle, sans réintégration de stock ni statut de commande.
- **Correction** : refuser ou exiger une validation explicite si `valid_until < today` ; modéliser un retour (ligne, quantité, motif, warehouse, mouvement `return`, avoir lié) et l'exposer dans le parcours.

#### V-07 — 🟠 Haute — Limite de crédit et conditions de paiement jamais appliquées

- **Preuve** : `Partner.credit_limit` et `payment_terms_days` existent (`crm/models/partner.py:69-70`) mais aucune occurrence métier ailleurs que dans l'import/export CRM. La facture ne dérive pas `due_date` des conditions du client ni du devis (`invoice_service.py:378`).
- **Effet** : un client à crédit peut commander sans plafond ; les factures n'ont pas d'échéance par défaut, donc **jamais de relance** ; l'encours peut exploser sans alerte.
- **Correction** : calculer l'encours (factures non soldées + commandes en cours), bloquer/avertir au-delà du plafond, reporter les conditions de paiement jusqu'à la facture et alimenter `due_date`.

#### V-08 — 🟠 Haute — Le rapport de caisse suppose que tout est encaissé en espèces

- **Preuve** : `pos_session_service._sales_total` (`pos_session_service.py:311-324`) somme `SalesOrder.amount_total` de la session, sans filtrer le mode de paiement ni l'absence de paiement. `get_close_report` ajoute ce total au fonds initial.
- **Effet** : une vente par Mobile Money ou une vente non encaissée gonfle le solde théorique de caisse ; l'écart affiché est faux, le caissier est suspecté à tort, et le rapprochement bancaire ne correspond pas.
- **Correction** : ne compter dans le théorique caisse que les paiements `cash` effectivement reçus (moins la monnaie rendue), et présenter les autres moyens dans des colonnes séparées (MM, carte, virement, crédit).

#### V-09 — 🟡 Moyenne — Remises, prix et annulations insuffisamment auditables

- **Preuve** : l'audit est appelé pour les suppressions et remises en brouillon, mais aucune trace n'est posée lors d'une modification de prix, d'une remise exceptionnelle (> seuil) ou d'un changement de commercial.
- **Effet** : la spécification §22 (opérations sensibles journalisées) n'est pas tenue ; la fraude commerciale est difficile à détecter.
- **Correction** : journaliser `quote.updated`, `order.updated`, `invoice.updated` avec ancien/nouveau prix et remise, seuil d'autorisation par rôle, alerte au-delà.

#### V-10 — 🟠 Haute — Le BL planifié automatiquement perd les coupes BAC

- **Preuve** : `DeliveryService.create_from_order` (`delivery_service.py:373-394`) copie les coupes ; `plan_from_invoice` (`delivery_service.py:219-232`) crée les lignes **sans** `DeliveryLineCut` et reprend `quantity = iline.quantity`. Pour une ligne BAC, la quantité facturée vaut déjà la longueur totale (190 m dans l'exemple du cahier des charges) : le BL affiche « 190 » sans dire 10 × 5,50 m + 20 × 4,50 m + 15 × 3,00 m.
- **Effet** : le magasinier ne peut pas préparer la découpe ; le document ne respecte pas la règle « le système ne doit jamais perdre le détail des longueurs » (spécifications §6.6). Deux chemins de BL produisent des documents différents.
- **Correction** : factoriser la construction des lignes de BL, copier systématiquement les coupes, porter la quantité en pièces **et** la longueur totale, et tester les deux chemins (manuel et planifié).

### 2.4 Améliorations prioritaires — Vente

| Priorité | Amélioration | Effet attendu |
|---|---|---|
| P0 | Consommer la réservation et sortir le stock à la livraison | Stock fiable, fin des sur-ventes |
| P0 | Persister les besoins d'achat et brancher un abonné | Mode « sans stock » et hybride réellement opérationnels |
| P1 | Unifier la validation des lignes (devis/commande/facture/POS) | Fin des contournements, montants bornés |
| P1 | Rendre la vente comptoir atomique | Caisse et stock cohérents |
| P1 | Contrôle de crédit + conditions de paiement | Maîtrise de l'encours, relances automatiques |
| P2 | Retours/avoirs de vente avec mouvement de stock | Boucle commerciale complète |
| P2 | Écran de pilotage « commande → stock → achat → BL → facture » | Vision unique, fin des statuts morts |

---

## 3. Processus Facturation

### 3.1 Flux réel observé

- **Création uniquement depuis une commande** (`POST /invoices/from-order`) : totale, acompte en %, acompte fixe, ou solde du reste à facturer.
- **TVA héritée** : taux nominal du devis (`metadata_json.tax_percent`) sinon taux effectif `TVA / HT` de la commande.
- **Lignes de pied** : expédition (position 9999) hors assiette TVA, remise globale (position 9998) en négatif, hors assiette.
- **Cycle** : `draft` → `posted` (comptabilisation) → `partially_paid` / `paid` ; `cancelled` ; remise en brouillon possible sans paiement.
- **Relances** : file d'attente par palier J+3/J+7…, historique, marquage manuel.
- **Diffusion** : PDF A4, envoi e-mail/WhatsApp, repli manuel si canal non configuré.
- **Avoirs** : créés dans le module Comptabilité (`CreditNote`), émis puis imputés sur une facture.

### 3.2 Points forts

- Numérotation par établissement (préfixe, code site, période, suffixe) et nomenclature configurable.
- Préservation des coupes BAC dans les factures issues d'une commande.
- Contrôle du sur-paiement, refus d'encaisser un brouillon ou une annulée, reprise symétrique.
- Idempotence comptable, PDF centralisé, envoi asynchrone avec repli.
- Rafraîchissement du taux de TVA sur édition brouillon.

### 3.3 Incohérences et ruptures

#### F-01 — 🔴 Critique — Numérotation des documents rattachée à l'entreprise 1 par défaut

- **Preuve** : `sequence_service.py:64-68` déclare `company_id: int = 1` (et `preview` également, ligne 90). Les appels de `next_value` pour devis, commande, facture, paiement, BL, dépense, paie, achats (`quote_service.py:359`, `order_service.py:129`, `invoice_service.py:369`, `payment_service.py:89`, `delivery_service.py:200`, `payslip_service.py:163`…) **ne passent pas** `company_id`.
- **Effet** : le filtre d'isolation ajoute `company_id = <entreprise courante>` à la requête qui cherche déjà `company_id = 1`. Pour toute entreprise ≠ 1, aucun compteur n'est trouvé → un nouveau compteur `company_id = 1` est créé à chaque document → le numéro repart à `000001` → collision sur `reference` (colonne `unique=True`). La deuxième entreprise ne peut produire qu'un document par type, puis échoue.
- **Scénario** : entreprise A (id 1) a émis `INV-000001` ; entreprise B émet sa première facture → `INV-000001` → violation d'unicité ; en cas de codes agences différents, elle peut émettre une fois, puis la deuxième facture B repart encore à `000001`.
- **Vérifié empiriquement le 14/12/2026** : base SQLite temporaire, contexte entreprise B (id = 2), deux appels successifs à `next_value("invoice", "INV")` → **`FAC-000001` puis `FAC-000001`**. La trace SQL montre `WHERE sequences.company_id = 1 AND sequences.company_id = 2` (aucune ligne), puis la création d'un compteur `company_id = 1` à chaque appel.
- **Correction** : supprimer la valeur par défaut, résoudre `company_id` depuis le document ou `get_current_company()`, ajouter une contrainte d'unicité `(company_id, model, agency_id)` sur `sequences`, et un test à deux entreprises.

#### F-02 — 🟠 Haute — Un brouillon de facture est compté comme facturé

- **Preuve** : `invoice_service.get_order_invoiced_total` (`invoice_service.py:112-126`) exclut seulement `cancelled` et `credit` ; `list_billable_orders` (128-197) fait de même ; `close_order` (`order_service.py:377-395`) compte les factures actives, brouillons inclus.
- **Effet** : créer une facture brouillon puis l'abandonner laisse la commande « partiellement/entièrement facturée » ; l'utilisateur ne peut plus créer la vraie facture. Dans `close_order`, la facture brouillon est « active » mais ne peut pas être payée (le paiement refuse un brouillon) : la vente ne peut donc jamais être clôturée tant que le brouillon n'est pas confirmé ou annulé.
- **Correction** : ne compter que `posted`, `partially_paid`, `paid` dans « déjà facturé » ; afficher les brouillons dans une colonne séparée.

#### F-03 — 🟠 Haute — Pas de facture autonome

- **Preuve** : le seul point de création est `POST /invoices/from-order` (`invoicing/api/invoices.py:233-255`) ; aucun service `create_invoice` hors commande. Le modèle autorise pourtant `order_id = NULL`.
- **Effet** : contraire au principe « le module Facturation peut fonctionner sans commande » (§13 des spécifications) : impossible de facturer un service, un solde repris, un avoir commercial ou une prestation hors circuit commande.
- **Correction** : exposer `POST /invoices` avec partenaire, lignes, TVA, échéance ; conserver le lien commande optionnel ; réutiliser la même validation de lignes.

#### F-04 — 🟠 Haute — Aucune échéance par défaut, donc aucune relance

- **Preuve** : `create_from_order` fixe `due_date` seulement si `due_days > 0` (`invoice_service.py:378`). Les conditions du devis (`payment_term` textuel) et `Partner.payment_terms_days` ne sont jamais converties.
- **Effet** : une facture à crédit 30 jours créée sans saisie manuelle n'a **pas d'échéance** ; la file de relances et l'encours échu l'ignorent. Le recouvrement dépend d'une saisie que personne ne fait.
- **Correction** : cascade `conditions du devis → conditions du client → paramètre société` ; parser les termes connus (« 30 jours », « fin de mois ») ; échéancier multi-lignes pour les paiements partiels.

#### F-05 — 🟠 Haute — Les avoirs sont déconnectés de la facture et non partiellement traçables

- **Preuve** : `InvoiceStatus.CREDIT` n'est jamais posé. `CreditNote.amount_due` renvoie toujours `amount_total` (`credit_note.py:92-95`). `apply_credit_note` (`credit_notes.py:214-280`) plafonne le montant imputé mais **ne le stocke pas** et passe l'avoir à `applied` même si l'imputation est partielle. Aucun mouvement de stock de retour.
- **Effet** : impossible de savoir ce qui reste à imputer ; un avoir de 100 000 imputé à 40 000 est déclaré soldé. La balance âgée ne déduit pas les avoirs non imputés, donc les créances sont surévaluées.
- **Correction** : ajouter `applied_amount`, `remaining_amount`, statuts `partially_applied`, créer l'avoir depuis la facture avec lignes/quantités, générer le retour de stock et le statut de facture `credit`/`credited`.

#### F-06 — 🟡 Moyenne — TVA, régime fiscal et multi-devises insuffisamment contrôlés

- **Preuve** : `Invoice.tax_percent` vaut 0 par défaut (`invoice.py:58`) ; `SalesOrderCreate` n'expose ni TVA ni remise (`sales/schemas/__init__.py:206-214`) ; le blocage TVA des régimes TEE/RME n'est calculé que pour les factures fournisseurs (`supplier_invoice_service.py:74-110`) ; `ExchangeRate` n'est jamais appliqué.
- **Effet** : une vente directe hors devis est facturée sans TVA ; un assujetti TEE/RME peut appliquer une TVA interdite ; une facture en EUR est comptabilisée comme des FCFA.
- **Correction** : taux par défaut paramétrable par société/produit, contrôle backend `tva_blocked`, conversion à la date de facture avec écart de change.

#### F-07 — 🟡 Moyenne — Acomptes et soldes en lignes forfaitaires

- **Preuve** : `create_from_order` crée une ligne « Acompte X % » ou « Solde » sans détail produit (`invoice_service.py:401-447`).
- **Effet** : la facture de solde ne permet pas de contrôler la quantité livrée par article ; la comptabilisation crédite directement le compte de ventes pour un acompte, alors que la pratique OHADA privilégie souvent un compte d'avance (4191) jusqu'à la facture définitive. À valider avec l'expert-comptable.
- **Correction** : conserver les lignes produits avec quantités facturées, ou au minimum une référence de détail ; rendre le traitement comptable des acomptes paramétrable.

#### F-08 — 🟡 Moyenne — Numérotation et références sans contrôle de séquence

- **Preuve** : aucune vérification de continuité ni de doublon par entreprise ; les références sont globalement uniques mais les compteurs ne sont pas cloisonnés (voir F-01).
- **Effet** : en cas de correction manuelle ou de restauration, des trous de séquence peuvent apparaître sans justification, ce qui est un point de contrôle fiscal.
- **Correction** : journaliser chaque consommation de numéro, exposer un état des séquences, alerter sur trou/doublon, ne jamais réutiliser un numéro annulé.

### 3.4 Améliorations prioritaires — Facturation

| Priorité | Amélioration | Effet attendu |
|---|---|---|
| P0 | Corriger `company_id` et ajouter l'unicité des séquences | Multi-entreprise fiable, conformité des numéros |
| P0 | Exclure les brouillons du « déjà facturé » | Facturation non bloquée, CA exact |
| P1 | Échéance par défaut et relances automatiques | Trésorerie pilotée |
| P1 | Avoir complet (lignes, imputation partielle, retour stock) | Retours clients maîtrisés |
| P1 | Facture autonome | Respect du module indépendant |
| P2 | Conversion multi-devises | Ouverture aux achats/ventes en devises |
| P2 | Numérotation certifiée (piste d'audit, trous justifiés) | Sérénité fiscale |

---

## 4. Processus Comptabilité

### 4.1 Flux réel observé

| Flux métier | Écriture générée | Source d'idempotence |
|---|---|---|
| Facture client | D 411 client / C 701 ventes + C 4431 TVA | `invoice` |
| Facture fournisseur | D 601 achats + D 4452 TVA / C 401 | `supplier_invoice` |
| Encaissement client | D 511/531 trésorerie / C 411 | `payment` |
| Décaissement fournisseur | D 401 / C 511/531 | `supplier_payment` (⚠️ par facture) |
| Dépense | D charge selon catégorie / C trésorerie | `expense` |
| Avoir client | D 709 + D 4431 / C 411 | `credit_note` |
| Avoir fournisseur | D 401 / C 609 + C 4452 | `credit_note` |
| Bulletin de paie | D 661 brut + patronal / C 422 net + C 43x cotisations + C 447 ITS | `payslip` |
| TVA | Liquidation des comptes 4431/4452 vers 441, puis règlement | `vat_return`, `vat_payment` |
| Paie payée | **Aucune écriture** | — |

### 4.2 Points forts

- **Équilibre contrôlé** avant publication (`journal_service.py:132-150`), comptes existants vérifiés, ligne non mixte débit/crédit.
- **Exercice comptable** : rattachement par date, refus d'écriture sur exercice clôturé, refus de publier un brouillon après clôture.
- **Clôture OHADA** : soldage des classes 6/7/8, résultat en 121/129, report à nouveau 111/119, création de l'exercice suivant, réouverture possible.
- **Idempotence** : une source déjà comptabilisée n'est jamais dupliquée ; les reprises suppriment l'écriture avant re-confirmation.
- **Trésorerie** : comptes, relevés, rapprochement manuel et automatique, rapport de rapprochement.
- **TVA** : calcul collectée/déductible par compte, liquidation, crédit reportable identifié, règlement.
- **Immobilisations** : amortissements, comptabilisation des dotations, cessions.

### 4.3 Incohérences et ruptures

#### C-01 — 🔴 Critique — Les règlements fournisseurs partiels ne sont pas comptabilisés

- **Preuve** : `SupplierInvoiceService.pay` cumule `paid_amount` et commit à chaque appel (`supplier_invoice_service.py:335-393`). `PostingService.post_supplier_payment` utilise `source_type="supplier_payment"` et `source_id=invoice.id` (`posting_service.py:283-323`) : le deuxième règlement de la même facture est considéré comme déjà comptabilisé et **ignoré**.
- **Effet** : la dette fournisseur (401) reste au montant initial, la banque/caisse n'est débitée que du premier règlement. Le solde fournisseur et la trésorerie divergent du réel. Aucune entité « paiement fournisseur » n'existe, donc pas d'historique ni de lettrage.
- **Correction** : créer un `SupplierPayment` (référence, date, montant, mode, compte, facture), comptabiliser **chaque règlement** avec `source_id=payment.id`, et dériver `paid_amount` de la somme des règlements.

#### C-02 — 🔴 Critique — Le paiement de la paie n'est pas comptabilisé

- **Preuve** : `PayslipService.pay` (`payslip_service.py:421-442`) change les statuts et écrit un audit, sans appel à `PostingService` ni écriture D 422 / C 521. La validation du bulletin crédite pourtant 422.
- **Effet** : le compte 422 « personnel — rémunérations dues » reste créditeur indéfiniment ; la trésorerie n'est jamais diminuée du net payé ; le bilan et le cash-flow sont faux.
- **Correction** : générer à la paie une écriture de règlement (D 422 / C banque|caisse) par lot ou par bulletin, avec référence du virement, idempotente et verrouillée par exercice.

#### C-03 — 🟠 Haute — Le bilan additionne les amortissements au lieu de les déduire

- **Preuve** : `financial_service._section` (`financial_service.py:352-367`) fait `total += amount` pour toutes les sections, y compris celles marquées « déduction » (`is_deduction=True`). Le mode `deduction` renvoie un montant positif (`max(-balance, 0)`) qui est donc **ajouté** à l'actif.
- **Effet** : l'actif net est surévalué du cumul des amortissements/dépréciations ; le bilan ne s'équilibre pas. Les sections mixtes (comptes 41/40 selon le signe) laissent aussi disparaître les soldes créditeurs de clients (419) et débiteurs de fournisseurs (401) : ils ne sont repris ni à l'actif ni au passif.
- **Correction** : soustraire les déductions, ventiler les comptes mixtes par signe dans les deux colonnes, tester `total_actif = total_passif` sur un jeu d'écritures complet.

#### C-04 — 🟠 Haute — La TVA ne reporte pas le crédit et solde trop vite

- **Preuve** : `VATService.compute_lines` (`vat_service.py:78-143`) ne calcule que les écritures de la période, sans reprendre le crédit de la déclaration précédente ; `credit_carry` est stocké mais jamais imputé. `pay` (`vat_service.py:418-478`) accepte un règlement partiel puis passe la déclaration à `paid`, ce qui interdit de régler le solde.
- **Effet** : un crédit de TVA d'un mois ne réduit pas la TVA due du mois suivant ; un paiement partiel clôt la déclaration et laisse une dette non suivie.
- **Correction** : reporter automatiquement le crédit (compte 441/445), suivre `paid_amount`/`remaining_due`, statut `partially_paid`, et générer un échéancier.

#### C-05 — 🔴 Critique — Les échecs de comptabilisation sont silencieux

- **Preuve** : `InvoiceService._post` (`invoice_service.py:764-777`), `PaymentService.create_payment` (`payment_service.py:170-182`) et `payslip_service.py:380-393` entourent la comptabilisation d'un `try/except Exception` qui journalise puis `rollback`. Or le statut métier (`posted`, `paid`, `done`) a déjà été commité **avant**.
- **Effet** : une facture peut être « comptabilisée » aux yeux de l'utilisateur sans aucune écriture (référentiel absent, compte manquant, exercice clôturé, panne). Aucune file de reprise ni alerte : la clôture est impossible à justifier et le CA comptable est inférieur au CA commercial.
- **Correction** : file d'attente « écritures à rejouer » (outbox), statut `accounting_pending` visible, alerte dashboard, blocage de clôture tant qu'il reste des sources non comptabilisées, test de panne.

#### C-06 — 🟠 Haute — Deux vérités pour le lettrage client

- **Preuve** : `InvoiceAllocation` (`journal_service.py:394-461`) enregistre un lettrage sans mettre à jour `Invoice.paid_amount` ; `PaymentService` met à jour `paid_amount` sans créer d'allocation. Le résumé des allocations calcule le reste par `amount_total - allocated` (`allocations.py:128-139`) tandis que l'encours facture calcule `amount_total - paid_amount` (`invoice_service.py:250-266`).
- **Effet** : les écrans « lettrage » et « encours » donnent des restes différents. Un paiement peut être lettré sur la facture d'un autre client ou dans le mauvais sens (le contrôle ne vérifie ni le partenaire ni `direction`, seulement l'entreprise).
- **Correction** : une seule source de vérité (idéalement les allocations, avec `paid_amount` dérivé), contrôles partenaire/sens/statut, génération automatique de l'allocation lors d'un paiement lié à une facture.

#### C-07 — 🟡 Moyenne — Compte de résultat OHADA incomplet

- **Preuve** : `INCOME_SECTIONS` et `EXPENSE_SECTIONS` (`financial_service.py:82-104`) couvrent 60–79 mais ignorent les comptes 81–89 (activités hors ordinaires, participation, impôt sur le résultat).
- **Effet** : le résultat affiché n'est pas le résultat net OHADA complet ; les opérations HAO et l'impôt sur les sociétés sont absents.
- **Correction** : ajouter les sections 81–89 avec la même logique de signe, et un contrôle `résultat = produits - charges`.

#### C-08 — 🟡 Moyenne — Les indicateurs de pilotage ne sont pas des marges

- **Preuve** : `AnalyticsService.kpis` (`analytics.py:108-144`) calcule `gross_margin = total_invoiced - total_expenses`, sans coût d'achat des marchandises ni avoirs ; `outstanding = total_invoiced - total_collected` ignore les avoirs ; `pending_delivery` s'appuie sur `quantity_delivered`, jamais mis à jour.
- **Effet** : la « marge brute » inclut le loyer et les salaires ; l'encours est faux en présence d'avoirs ; le reste à livrer est égal au commandé. Les décisions commerciales sont prises sur des chiffres erronés.
- **Correction** : marge brute = CA net - coût d'achat des ventes ; encours = factures - paiements - avoirs ; reste à livrer = commandé - livré issu des BL.

#### C-09 — 🟡 Moyenne — Régime fiscal non appliqué automatiquement

- **Preuve** : `detect_ca_threshold` n'est appelé que par l'API de diagnostic (`fiscal_regime.py:75-92`), jamais après une facture ou une clôture. Le blocage TVA n'est pas vérifié à l'émission d'une facture de vente.
- **Effet** : l'entreprise peut dépasser le seuil TEE/RME sans alerte et continuer à facturer avec une TVA non autorisée ; le conseil de changement de régime n'arrive jamais.
- **Correction** : recalcul du CA TTC glissant à chaque facture/clôture, alerte et blocage TVA backend, journal d'audit du changement de régime.

### 4.4 Améliorations prioritaires — Comptabilité

| Priorité | Amélioration | Effet attendu |
|---|---|---|
| P0 | Comptabiliser chaque règlement fournisseur | Dettes et trésorerie justes |
| P0 | Comptabiliser le paiement de la paie | 422 soldé, cash-flow exact |
| P0 | Rendre les échecs de comptabilisation visibles et rejouables | Clôture justifiable |
| P1 | Corriger le bilan et la ventilation des comptes mixtes | États financiers fiables |
| P1 | Unifier lettrage et `paid_amount` | Un seul encours |
| P1 | Reporter le crédit de TVA et gérer les paiements partiels | Déclarations conformes |
| P2 | Compléter le compte de résultat (81–89) | Résultat OHADA complet |
| P2 | Refondre les KPI marge/encours | Pilotage réel |

---

## 5. Processus Paie & RH

### 5.1 Flux réel observé

1. **Salarié** : identité, situation familiale, personnes à charge, `tax_parts` dérivées automatiquement, N° CNPS, NCC, banque, lien partenaire optionnel.
2. **Contrat** : structure de paie, salaire de base, type de salaire, taux d'activité, avantages, dates, état `draft/open/done/cancelled`.
3. **Période** : nom, dates, date de paiement, exercice comptable, état `draft/open/closed`.
4. **Lot** : un bulletin par contrat `open` chevauchant la période ; calcul immédiat de chaque bulletin.
5. **Calcul** : règles ordonnées par `sequence`, contexte enrichi (`SALAIRE_BASE`, `BRUT`, `PARTS`, `SENIORITY`, `INPUTS_TOTAL`, paramètres SMIG/CNPS/RICF, résultats précédents), évaluation AST restreinte.
6. **Validation** : bulletin `verify → done`, comptabilisation idempotente ; validation du lot en boucle.
7. **Paiement** : lot `validated → paid`, bulletins `paid`.
8. **Déclarations** : bordereau CNPS, état ITS, PDF.

### 5.2 Points forts

- **Sécurité du moteur** : opérateurs et fonctions whitelistés, pas d'attribut, d'import ni de lambda ; une règle invalide est rejetée.
- **Conformité 2026** : ITS progressif 0/16/21/24/28/32 %, RICF par demi-part, CNPS salarié 6,3 % plafonnée à 45 × SMIG, CNPS patronal 15,45 %, SMIG 75 000.
- **Paramétrage sans code** : SMIG, taux, plafond, RICF, barème ITS, exonération transport sont des données ; `apply` les reporte dans la structure.
- **Bulletins** : PDF A4, lignes groupées par catégorie, brut/retenues/net/coût employeur.
- **Déclarations** : CNPS par organisme, ITS net de RICF, exports PDF.
- **Tests** : 59 contrôles, y compris cas officiels, plafond et barème modifiables, idempotence comptable.

### 5.3 Incohérences et ruptures

#### P-01 — 🔴 Critique — Un lot de paie peut être généré plusieurs fois

- **Preuve** : `generate_run` (`payslip_service.py:181-220`) crée un `PayrollRun` et un bulletin par contrat sans vérifier qu'un lot existe déjà pour la période. `PayrollPeriod` n'a aucune contrainte d'unicité (`period.py:20-41`) et `PayrollRun.reference` n'est unique que par `(company_id, reference)`.
- **Effet** : un double clic ou un second appel API crée un deuxième lot, de nouveaux bulletins et, à la validation, **une seconde comptabilisation** de la même paie. Le risque de double virement est direct.
- **Correction** : contrainte unique `(company_id, period_id)` sur les lots (ou `(company_id, period_id, structure)`), refus explicite si un lot non annulé existe, verrou par période, test de double génération.

#### P-02 — 🟠 Haute — Aucun prorata ni déduction d'absence

- **Preuve** : la règle `SALAIRE_BASE` renvoie `SALAIRE_BASE` (`payroll_ci.py:53-54`) ; `worked_days` alimente seulement `ctx["days"]` et n'est utilisé par aucune règle du jeu par défaut (`rule_engine.py:145-149`).
- **Effet** : un salarié embauché le 25 ou sorti le 5 est payé tout le mois ; une absence non payée ne réduit pas le salaire ; les heures supplémentaires ne sont pas calculées. La paie est fausse dès qu'un mois n'est pas complet.
- **Correction** : règles de prorata (base × jours travaillés / jours ouvrés), déduction absence, taux horaire, majorations 15/50/75/100 %, prime d'ancienneté, et tests de milieu de mois.

#### P-03 — 🟠 Haute — Le « net à payer » est incomplet

- **Preuve** : `net_wage = brut - (COTIS + IMPOT)` (`payslip_service.py:347-350`) ; `DEDUCTION_CODES` ne contient que `COTIS` et `IMPOT` (`payslip_service.py:40-44`). Les avances, acomptes, prêts et oppositions n'ont pas de catégorie dédiée. `PRIMES = INPUTS_TOTAL` (`payroll_ci.py:55-58`) rend **tous** les éléments variables imposables, y compris l'indemnité de transport, alors que le paramètre `transport_exempt` existe (`settings_service.py:41`).
- **Effet** : le net payé ne correspond pas au net réellement versé ; l'indemnité de transport exonérée est sur-imposée et sur-cotisée ; les avances ne sont pas retenues.
- **Correction** : séparer gains imposables/exonérés, ajouter les retenues post-net (avances, prêts, oppositions), calculer un `net_a_payer` distinct du `net_wage`, et des tests de bulletin avec transport et avance.

#### P-04 — 🟠 Haute — Le paiement du lot n'est ni comptabilisé ni outillé

- **Preuve** : voir C-02. Aucune génération de fichier de virement, aucun rapprochement bancaire spécifique paie, aucune référence de paiement sur le bulletin.
- **Effet** : l'entreprise doit ressaisir les virements dans sa banque et pointer manuellement ; le compte 422 reste créditeur ; le coût de traitement augmente avec l'effectif.
- **Correction** : générer un ordre de virement (CSV/SEPA-like selon banque locale), une écriture de règlement par lot, un état de rapprochement et un statut `payment_sent`.

#### P-05 — 🟠 Haute — La remise en brouillon d'un bulletin ignore l'exercice clôturé

- **Preuve** : `back_to_draft` (`payslip_service.py:444-466`) supprime l'écriture liée sans vérifier le statut de l'exercice. À l'inverse, `PaymentService._assert_posting_reversible` (`payment_service.py:220-253`) refuse explicitement cette suppression.
- **Effet** : une paie validée sur un exercice clôturé peut être « dé-validée » et son écriture supprimée, ce qui casse les états financiers déjà arrêtés.
- **Correction** : appliquer le même garde-fou que les paiements ; exiger une écriture de correction sur l'exercice courant plutôt qu'une suppression.

#### P-06 — 🟡 Moyenne — Le bordereau CNPS prend le brut total comme base

- **Preuve** : `PayrollDeclarationService.cnps_bordereau` calcule `base = sum(p.gross)` (`declaration_service.py:56-62`), sans plafonner chaque salarié à `45 × SMIG`.
- **Effet** : la base déclarée est supérieure à la base cotisable réelle ; le bordereau ne correspond pas aux cotisations calculées (qui, elles, sont plafonnées). Risque de rejet ou de contrôle.
- **Correction** : calculer la base par salarié comme `min(brut, plafond)` et agréger ; afficher la base plafonnée et la base brute en colonnes distinctes.

#### P-07 — 🟡 Moyenne — Le RH est embryonnaire

- **Preuve** : le module ne contient que `Employee`, `PayrollContract`, `PayrollStructure`, `PayrollRule`, `PayrollPeriod`, `PayrollRun`, `Payslip`, `ContributionRegister`. Aucun modèle de congé, absence, visite médicale, formation, évaluation ou disciplinary.
- **Effet** : les congés et absences sont saisis à la main en éléments variables, sans solde ni contrôle ; le dossier RH légal n'est pas tenu ; la valeur « RH » du module est faible face aux SIRH locaux.
- **Correction** : socle congés/absences (droits, demandes, validation, impact paie), visite médicale, registre du personnel, échéances de contrats, et exports réglementaires.

#### P-08 — 🟡 Moyenne — Conformité ivoirienne incomplète pour un usage autonome

- **Preuve** : le module couvre CNPS et ITS, mais aucun code ne mentionne la **CMU**, le **FDFP**, l'**État 301** ou la **DISA** (recherche sur tout le backend). Le comparatif de marché ivoirien les cite pourtant comme le socle minimal d'un logiciel de paie local (source : AfricaPaieRH, consulté le 14/12/2026).
- **Effet** : l'entreprise devra produire ces déclarations hors ERP ou ressaisir ; le module ne peut pas être vendu comme « paie ivoirienne complète ».
- **Correction** : soit étendre (CMU, FDFP, État 301, DISA, exports DGI), soit positionner explicitement le module comme « calcul de paie ITS/CNPS + bulletins », avec un partenariat déclaratif.
- **Mise à jour (15/12/2026)** : P-08 est en cours. Les lots P-08.1 (paramètres versionnés), P-08.2 (CNPS par branche, CMU, FDFP, taxes) et une partie de P-08.3 (déclarations CNPS/ITS/CMU/FDFP/DGI) sont livrés ; P-08.4 (régularisation ITS, État 301, DISA, DASC) reste à faire. Voir `docs/p08_integration_paie_cote_ivoire.md`.

#### P-09 — 🟡 Moyenne — Plusieurs contrats ouverts pour un même salarié

- **Preuve** : `ContractService.create` (`contract_service.py:46-78`) ne vérifie ni chevauchement ni contrat déjà ouvert. `generate_run` prend **tous** les contrats `open` chevauchant la période.
- **Effet** : un salarié avec deux contrats ouverts reçoit deux bulletins, deux nets et deux coûts employeur.
- **Correction** : interdire deux contrats ouverts sur une même période (ou sommer explicitement si temps partiel multi-contrats), avec un contrôle et un test.

### 5.4 Améliorations prioritaires — Paie & RH

| Priorité | Amélioration | Effet attendu |
|---|---|---|
| P0 | Unicité du lot par période | Fin des doubles paies |
| P0 | Écriture de règlement de la paie | 422 soldé, trésorerie juste |
| P1 | Prorata, absences, heures supplémentaires, ancienneté | Paie exacte sur mois incomplet |
| P1 | Net à payer + avances + transport exonéré | Net conforme au versement |
| P1 | Garde-fou exercice clôturé | Intégrité des états |
| P1 | Décision CMU/FDFP/État 301/DISA | Discours commercial honnête |
| P2 | Congés/absences et registre RH | Module RH crédible |
| P2 | Fichier de virement et rapprochement | Productivité paie |

---

## 6. Cohérence inter-processus

### 6.1 Matrice des interfaces

| Interface | État | Preuve / conséquence |
|---|---|---|
| Devis → Commande | ✅ Solide | Montants, TVA, remise, coupes, commercial recopiés ; idempotent |
| Commande → Stock | 🟠 Partiel | Réservation posée, **jamais consommée** ; pas de sortie à la livraison |
| Commande → Achats | 🔴 Rompu | Besoin retourné, non persisté, événement sans abonné |
| Commande → Livraison | 🟠 Partiel | BL manuel avec coupes ; BL planifié **sans coupes** ; pas de retour quantité livrée |
| Commande → Facture | ✅ Solide | Acompte/solde, TVA, coupes, pied de facture |
| Facture → Paiement | ✅ Solide | Sur-paiement contrôlé, statut mis à jour, BL planifié |
| Paiement → Comptabilité | ✅ Solide (client) | Écriture équilibrée, idempotente, reprise symétrique |
| Règlement fournisseur → Comptabilité | 🔴 Rompu | Seul le premier règlement est comptabilisé |
| Paie → Comptabilité | 🟠 Partiel | Bulletin comptabilisé ; **paiement non comptabilisé** |
| Avoir → Facture | 🔴 Rompu | Pas de statut `credit`, imputation partielle non suivie |
| Facture → Relance | 🟠 Partiel | Moteur existant, mais échéance souvent absente |
| Livraison → Stock | 🔴 Rompu | Aucun mouvement, aucune consommation de réservation |
| Paie → Déclarations | 🟠 Partiel | CNPS/ITS OK ; CMU/FDFP/État 301/DISA absents |
| Reporting → Données | 🟠 Partiel | KPI marge/encours/reste à livrer non fiables |

### 6.2 Rapprochements manquants (à créer)

1. **Stock** : `Σ mouvements` vs `StockLevel.quantity_on_hand` vs inventaire physique ; réservations actives vs commandes ouvertes.
2. **Clients** : balance auxiliaire 411 vs `Σ (factures - paiements - avoirs)`.
3. **Fournisseurs** : balance auxiliaire 401 vs `Σ (factures fournisseurs - règlements)`.
4. **Paie** : compte 422 vs `Σ nets des bulletins - Σ règlements de paie`.
5. **TVA** : solde 4431/4452 vs déclarations déposées et crédits reportés.
6. **Comptabilisation** : sources métier (`invoice`, `payment`, `payslip`, `supplier_invoice`, `supplier_payment`) vs écritures existantes.
7. **Séquences** : continuité et unicité par entreprise/établissement.

---

## 7. Évaluation technique — lentilles « review-team »

> Application des sept lentilles demandées : correction, sécurité/abus, architecture, qualité/conventions, simplicité/périmètre, performance/fiabilité, tests. Les constats déjà détaillés sont référencés, pas répétés.

### 7.1 Correction

| Sévérité | Constat | Réf. |
|---|---|---|
| 🔴 Critique | Stock non consommé, réservations à vie | V-01 |
| 🔴 Critique | Besoin d'achat non persisté, événement mort | V-02 |
| 🔴 Critique | Numérotation `company_id=1` | F-01 |
| 🔴 Critique | Règlements fournisseurs partiels non comptabilisés | C-01 |
| 🔴 Critique | Paiement de paie non comptabilisé | C-02 |
| 🔴 Critique | Échecs de comptabilisation silencieux | C-05 |
| 🔴 Critique | Lots de paie duplicables | P-01 |
| 🟠 Haute | Brouillons comptés comme facturés | F-02 |
| 🟠 Haute | Bilan : déductions additionnées | C-03 |
| 🟠 Haute | Avoir partiel déclaré soldé | F-05 |
| 🟠 Haute | POS non atomique, BAC non décrémentée | V-04, V-05 |
| 🟡 Moyenne | Libellés/résultat 12-13 fragiles, P&L 81–89 absent | C-07 |

**Scénario de défaillance le plus dangereux** : clôture mensuelle après une vente livrée. Le stock affiché est faux, la facture peut ne pas avoir d'écriture (C-05), le règlement fournisseur partiel n'est pas passé (C-01), la paie payée n'est pas passée (C-02). Le bilan ne s'équilibre pas (C-03). L'utilisateur ne peut pas savoir **pourquoi** : aucun contrôle ne le lui dit.

### 7.2 Sécurité et abus

| Sévérité | Constat | Scénario |
|---|---|---|
| 🔴 Critique | Séquences rattachées à l'entreprise 1 | Colision de numéros entre tenants ; un tenant peut bloquer la facturation d'un autre |
| 🟠 Haute | Lettrage sans contrôle de partenaire ni de sens | Un encaissement client peut être lettré sur la facture d'un autre client ou un décaissement fournisseur sur un client |
| 🟠 Haute | Aucune limite de crédit, remises non bornées, quantités négatives | Fraude commerciale ou erreur de saisie passant jusqu'à la comptabilité |
| 🟠 Haute | Pas d'audit des changements de prix/remise | Manipulation non traçable |
| 🟡 Moyenne | `include_all_tenants=True` pour lire les paramètres de paie | Lecture de données d'autres tenants ; vérifier l'usage |
| 🟡 Moyenne | `session.get` sans contrôle explicite d'entreprise sur plusieurs routes | Dépend du filtre global ; fragile si le contexte est absent (tâches, superadmin) |

**Mitigation minimale** : test d'isolation à deux entreprises sur chaque flux monétaire, contrôles explicites `company_id` dans les services sensibles, audit systématique des opérations commerciales, seuils de remise par rôle.

### 7.3 Architecture

- **Bus d'événements sans abonné** : l'architecture « événements inter-modules » est déclarée (`shared/events.py`, spécifications §18) mais aucun handler n'est enregistré. Les modules restent couplés par appels directs, et les promesses d'automatisation ne sont pas tenues. **Réf. V-02.**
- **Transactions éclatées dans les services** : `commit()` est appelé à l'intérieur de `StockService.reserve`, `PaymentService.create_payment`, `DeliveryService.plan_from_invoice`, `PayslipService.compute_sheet`, etc. Une opération métier (vente, paie, livraison) ne peut pas être atomique. **Réf. V-04.**
- **Deux sources de vérité** : `Invoice.paid_amount` et `InvoiceAllocation` ; `SalesOrder.amount_total` et factures ; `StockLevel.quantity_reserved` et `StockReservation`. **Réf. C-06, V-01.**
- **Validation dupliquée** : devis valide, commande non ; facture réutilise le devis, POS non. La règle métier n'est pas centralisée. **Réf. V-03.**
- **Couplage circulaire implicite** : Sales → Invoicing → Payments → Delivery → Sales (clôture), avec des imports locaux pour éviter les cycles. La chaîne fonctionne mais le sens de dépendance n'est pas stable.
- **État métier non modélisé** : statuts morts, champs jamais alimentés, API qui accepte des champs ignorés. Le modèle ment sur ses capacités. **Réf. §1.3.**
- **Multi-tenant à deux niveaux** : filtre global correct dans l'intention, mais court-circuité par les séquences et fragile sur les `session.get`.

### 7.4 Qualité et conventions

**Points positifs** : docstrings riches, commentaires expliquant les décisions, nommage cohérent, séparation api/models/schemas/services, français métier, tests autonomes.

**Points à corriger** :
- Champs et statuts morts (voir §1.3) : dette de maintenance et faux contrats d'API.
- `QuoteUpdate.status` accepté puis ignoré : un client peut croire avoir changé le statut.
- Duplication de la logique de ligne entre devis, commande, facture, POS.
- Messages d'erreur parfois trop techniques ou trop défensifs ; certains `except Exception` masquent la cause.
- Absence de typage strict des montants (`float` partout) : centraliser les arrondis en `Decimal`.

### 7.5 Performance et fiabilité

| Sévérité | Constat | Effet |
|---|---|---|
| 🟠 Haute | `generate_run` calcule et **commit** bulletin par bulletin (`payslip_service.py:206-215`) | Lot de 300 salariés = 300 transactions ; lenteur et reprise partielle |
| 🟠 Haute | `validate_run` valide et comptabilise en boucle, un commit par bulletin | Lot long, verrous, échec au milieu non atomique |
| 🟠 Haute | `analyze_fulfillment` interroge le stock par ligne et commit à chaque réservation | Analyse N+1, réservations partielles si erreur ultérieure |
| 🟡 Moyenne | Reporting charge toutes les factures, paiements, commandes en mémoire (`analytics.py:75-103`) | Mémoire et latence croissantes avec l'historique |
| 🟡 Moyenne | `list_billable_orders` agrège en SQL (bon point) mais d'autres listes paginent après filtrage Python | Pagination fausse et coûteuse |
| 🟡 Moyenne | Aucun verrou optimiste sur les factures/commandes | Deux utilisateurs peuvent éditer le même brouillon |

**Correctifs** : traitement de paie en lot transactionnel avec `bulk_insert_mappings`/flush unique, calculs agrégés en SQL, pagination en base, verrou `with_for_update` sur les documents en cours d'édition.

### 7.6 Tests

**Forces** :
- `test_payroll.py` : **59 contrôles** très pertinents (barème, plafond, paramètres, comptabilisation, idempotence).
- Tests dédiés : `test_sale_modes.py`, `test_vat_return.py`, `test_fiscal.py`, `test_fiscal_closing.py`, `test_depreciation.py`, `test_export_flow.py`, `test_tenant_agency.py`, `test_quote_back_to_draft.py`.
- Tests de non-régression sur les parcours de reprise.

**Angles morts majeurs** (aucun test trouvé) :
- Consommation de stock à la livraison et réservation soldée.
- Numérotation à deux entreprises (`company_id ≠ 1`).
- Double génération d'un lot de paie.
- Règlements fournisseurs multiples.
- Avoirs partiels et statut de facture.
- Prorata d'entrée/sortie et net à payer.
- Comptabilisation en échec puis reprise.
- Bilan équilibré après amortissements.

**Recommandation** : un test d'intégration « clôture mensuelle » qui enchaîne achat → réception → vente → BL → facture → paiement → paie → TVA → bilan, avec assertions sur stock, 411, 401, 422, 4431/4452 et équilibre du bilan.

### 7.7 Simplicité et périmètre

Le périmètre est **très large** pour une équipe probablement réduite : ventes, stock, achats, livraison, facturation, paiements, trésorerie, comptabilité complète, paie, RH, reporting, designer documentaire, sauvegarde cloud, multi-tenant, multi-agences, POS, WhatsApp. Chaque module est à 60–80 % de maturité, mais les **jointures** entre modules sont à 30–50 %. Le risque n'est pas le manque de fonctionnalités, c'est **la profondeur d'intégration**.

**Conseil de scope** : figer une version « Négoce » (catalogue, devis, commande, stock, BL, facture, paiement, caisse, compta de base) et reporter paie/RH avancée, multi-devises, portail client et marketplace. Mieux vaut 6 modules à 95 % que 15 à 70 %.

---

## 8. Évaluation commerciale — lentilles « founder »

> Les lentilles sont appliquées **à partir du produit observé et de sources publiques datées**. Aucun chiffre de marché interne (CAC, churn, ARPU réel) n'étant fourni, les éléments quantitatifs sont des **cadres à renseigner**, pas des faits. Les prix concurrents sont publics mais doivent être revalidés et négociés localement.

### 8.1 Cadrage : ce qui est vendu, à qui

| Élément | Lecture issue du produit |
|---|---|
| **Ce que c'est** | ERP vertical de négoce/distribution de matériaux de construction : devis, commandes, stock, achats, livraison, facturation, caisse, comptabilité OHADA, paie ivoirienne. |
| **Pour qui** | Quincailleries, négoces, distributeurs de matériaux, entreprises multi-agences en Côte d'Ivoire (FCFA, OHADA, CNPS/ITS). |
| **Promesse forte** | « Savoir en temps réel ce que je gagne, ce que je dois, et payer ma paie sans risque », avec les tôles BAC, la caisse et la comptabilité dans le même outil. |
| **Promesse actuellement non tenable** | Comptabilité fiable sans réconciliation, paie ivoirienne complète, distribution sans stock automatique, multi-entreprise SaaS. |

### 8.2 Concurrence et substituts (faits publics)

| Concurrent / substitut | Type | Positionnement observé | Prix public / modèle | Source |
|---|---|---|---|---|
| **Odoo** | ERP générique modulaire, open source | Toutes apps (ventes, stock, POS, compta, RH, paie), page « quincaillerie », localisation CI via intégrateurs | Standard **44–55 CAD/utilisateur/mois** (annuel vs mensuel), Custom **73–91,90 CAD** ; prix affichés en CAD selon géolocalisation | [odoo.com/fr_FR/pricing](https://www.odoo.com/fr_FR/pricing), consulté le 14/12/2026 |
| **Sage 100 Paie** | Paie/comptabilité internationale | Référence, déploiement via intégrateurs, paramétrage CI nécessaire | Non publié | [Comparatif AfricaPaieRH](https://africapaierh.com/preparation-paie/comparatif-des-meilleurs-logiciels-de-paie-en-cote-divoire-quel-est-le-plus-adapte-a-votre-entreprise/), 16/06/2026 |
| **AfricaPaieRH** | Paie/SIRH locale, 14 pays OHADA | Paie ivoirienne, multi-pays, déclarations | **Dès 3 000 FCFA/mois** (offre paie en ligne) | Même source + page éditeur |
| **CloudPaie Africa, Korhi, Akwaba Paie, IvoirePAIE (Softafrica), WakriPaie, Uptimise** | Paie locale | Conformité CNPS, ITS, CMU, FDFP, État 301, DGI, DISA | Non publié | Même comparatif |
| **Excel / papier / logiciel maison** | Substitut | Très répandu dans les PME | Coût caché (temps, erreurs, fraude) | Constat de marché, à documenter par entretiens |

**Lecture concurrentielle** :
- **Odoo est l'étalon de prix bas** : un ERP complet à quelques dizaines de CAD par utilisateur. PrimeMAT ne peut pas gagner sur « plus de modules pour moins cher ».
- **Les acteurs paie locaux sont l'étalon de conformité** : ils couvrent CMU, FDFP, État 301, DISA. PrimeMAT ne peut pas se dire « paie complète » en l'état.
- **Le créneau défendable** est le **vertical matériaux** : tôles BAC multi-longueurs, commande fournisseur par longueur, stock au mètre, caisse de quincaillerie, devis chantier. Ni Odoo standard ni un logiciel de paie ne le font nativement.
- **La menace** : un intégrateur Odoo local qui paramètre le secteur quincaillerie, ou un éditeur paie qui ajoute un module stock/facturation. Le temps de la fenêtre est compté.

### 8.3 Board — trois lentilles, trois votes

#### Lens « Offers » (valeur perçue / obstacles à l'achat)

- **Équation de valeur** : résultat rêvé = stock juste, marge visible, paie sans risque, clôture rapide. Probabilité perçue = **moyenne** : le produit promet beaucoup mais les bugs d'intégrité et l'absence de CMU/FDFP/État 301 réduisent la confiance. Délai = moyen (migration Excel, paramétrage). Effort = élevé (formation, double saisie transitoire).
- **Score : 6/10 — FUND IF**. Conditions : preuve de clôture mensuelle sans correction manuelle, conformité paie clarifiée, migration Excel outillée.

#### Lens « Monopoly » (positionnement défendable)

- **Niche** : matériaux de construction + OHADA + paie CI + BAC. C'est un **coin de marché réel**, mais pas un monopole : pas d'effet de réseau, pas de donnée propriétaire, pas de coût de changement fort au-delà de la migration.
- **Risque** : Odoo et les éditeurs paie peuvent copier 80 % de la valeur ; la profondeur BAC est le seul verrou crédible.
- **Score : 5/10 — PASS** en l'état pour un SaaS horizontal ; **FUND IF** uniquement comme vertical assisté, vendu par un expert métier.

#### Lens « Product » (qualité perçue, « ça marche »)

- **Force** : le produit est pensé, pas bricolé ; les écrans, PDF, statuts, permissions et modules existent. La profondeur de la paie et des documents est impressionnante.
- **Faiblesse** : « ça marche » est contredit par le stock, le besoin d'achat, les règlements fournisseurs, la paie payée et le bilan. Un utilisateur perdra confiance au premier écart de stock ou de bilan.
- **Score : 6/10 — FUND IF**. Conditions : les 7 constats critiques corrigés et prouvés par tests.

**Vote du board : 2 FUND IF, 1 PASS — moyenne 5,7/10.**
**Conditions consolidées** : (1) intégrité stock/compta/paie ; (2) conformité paie CI ou discours honnête ; (3) trois pilotes avec clôture réelle ; (4) offline/caisse ; (5) prix et support validés ; (6) preuve de migration Excel.

### 8.4 CFO — économie unitaire à construire (cadre, pas de chiffres inventés)

**Unité de compte recommandée** : un **site client actif par mois** (une agence/quincaillerie), pas un utilisateur — c'est l'unité qui porte la valeur (caisse, stock, comptabilité).

| Variable | Définition | À renseigner |
|---|---|---|
| `price` | Abonnement mensuel moyen par site (hors taxes) | À partir de la grille de prix validée |
| `variable` | Coût direct par site : hébergement, sauvegarde, support niveau 1, mises à jour réglementaires, SMS/WhatsApp | Coûts réels |
| `fixed_monthly` | Développement, support niveau 2, commercial, administratif, infrastructure | Coûts réels |
| `startup` | Durcissement P0, migration, pilotes, marketing, trésorerie | Budget réel |
| `churn` | Résiliations mensuelles | À mesurer sur pilotes |
| `ramp` | Nombre de sites signés mois par mois | À projeter |

**Formules de pilotage** :
- Contribution par site = `price - variable`.
- Seuil de rentabilité = `fixed_monthly / (price - variable)` sites.
- Retour sur investissement = `startup / (contribution mensuelle × sites - fixed_monthly)`.
- Marge brute logicielle = `(price - variable) / price`.

**Le vrai poste de coût n'est pas l'hébergement, c'est la conformité et le support.** Chaque décret de paie, chaque évolution ITS/CNPS/CMU, chaque migration de données, chaque clôture de client est un coût récurrent. Un ERP de paie vendu à un prix de logiciel de caisse est une bombe à retardement.

**Trois leviers de marge** :
1. **Onboarding outillé** (modèle Excel, import, checklist) pour diviser le coût de mise en service.
2. **Offre modulaire** : vendre la paie/RH uniquement à ceux qui en ont besoin, avec un prix qui couvre la conformité.
3. **Support à niveaux** : self-service + documentation + communauté, puis support payant premium (clôture, audit, formation).

**Ligne à surveiller** : le **taux de clôture sans intervention**. S'il faut 5 jours de support par client et par mois, le modèle n'est pas un SaaS mais un cabinet. C'est le KPI qui décide du prix et de la scalabilité.

### 8.5 Pricing — architecture recommandée

| Offre | Contenu | Cible | Modèle |
|---|---|---|---|
| **Essentiel Caisse** | POS, factures, paiements, catalogue, clients | Petite quincaillerie | Abonnement par site + utilisateurs |
| **Négoce** | Essentiel + stock, achats, BAC, BL, relances, compta de base | Négociant matériaux | Abonnement par site + module |
| **Groupe** | Négoce + multi-agences, comptabilité complète, TVA, immobilisations, consolidation | Distributeur multi-sites | Par site + palier CA + utilisateurs |
| **Paie & RH** | Paie ITS/CNPS, bulletins, déclarations, RH | Clients Groupe ou standalone | Par bulletin ou par salarié, avec mise à jour réglementaire incluse |
| **Services** | Migration, paramétrage, formation, clôture accompagnée | Tous | Forfait de mise en service + journée |

**Garde-fous** :
- Ne pas s'aligner sur les **3 000 FCFA/mois** d'un logiciel de paie seul : ce prix ne couvre ni le stock, ni la caisse, ni la comptabilité, ni le support métier.
- Ne pas vendre « illimité » : les utilisateurs et les sites sont les vrais axes de coût.
- Facturer la **mise en service** : elle protège la marge et filtre les clients non prêts.
- Offre de lancement : **pilote 90 jours** avec reprise Excel et première clôture assistée, contre un témoignage et un droit de référence. Pas de remise permanente.
- Tester **deux prix** sur deux cohortes de prospects, avec les mêmes conditions, et mesurer le taux de signature — pas seulement l'opinion.

### 8.6 Ops — ce qu'il faut pour tenir la promesse

**Cycle quotidien d'une quincaillerie** : ouverture caisse → réception fournisseur → vente comptoir/devis → préparation/livraison → encaissement → clôture caisse → réappro → clôture comptable mensuelle → paie mensuelle.

**SOPs minimaux à livrer avec le produit** :
1. Ouverture/fermeture de caisse et gestion des écarts.
2. Saisie d'un devis BAC multi-longueurs → commande → BL → facture.
3. Réception fournisseur et contrôle des prix.
4. Traitement d'un impayé et d'un avoir.
5. Clôture mensuelle (contrôles de cohérence, TVA, paie).
6. Sauvegarde/restauration et gestion des accès.

**Checklist de mise en service** :
- Reprise des clients, produits, unités, prix, stock initial, encours.
- Paramétrage société, agences, taxes, régime fiscal, plan comptable.
- Paramétrage paie (SMIG, taux, barème, structure), vérification d'un bulletin témoin.
- Formation par rôle (caissier, vendeur, magasinier, comptable, RH).
- Double run 1 mois (ancien + nouveau) sur les flux critiques.
- Clôture témoin avec réconciliation contradictoire.

**Risques opérationnels** :
- **Coupure Internet** : pas d'offline aujourd'hui ; une caisse qui s'arrête = perte de chiffre d'affaires. Prévoir un mode de secours (file locale, ticket manuel, synchronisation différée).
- **Migration** : les fichiers Excel sont sales ; prévoir un nettoyage et une validation des soldes.
- **Compétences** : un client sans comptable ne peut pas exploiter la compta seul ; prévoir un accompagnement.
- **Sécurité des données** : sauvegarde chiffrée, restauration testée, cloisonnement, journal d'audit, conformité ARTCI/RGPD à vérifier.
- **Dépendance homme-clé** : documenter, former un second, éviter le bus factor 1.

### 8.7 Verdict commercial

> **FUND IF — vertical assisté, pas SaaS horizontal.**
>
> L'actif réel est la **profondeur métier matériaux + OHADA + paie CI**. Il y a un business rentable possible en vendant cher à peu de clients exigeants, avec un accompagnement fort. Il n'y a **pas** de business viable en vendant un SaaS self-service bon marché tant que l'intégrité stock/compta/paie n'est pas prouvée.
>
> **Conditions de passage** : 3 pilotes payants, 2 clôtures mensuelles sans correction manuelle, 0 écart stock/compta inexpliqué, conformité paie clarifiée, prix couvrant le support. Si ces conditions ne sont pas tenues sous 90 jours, le bon choix est de **réduire le périmètre** au Négoce + Compta de base et de retirer la paie du discours commercial.

---

## 9. Feuille de route priorisée

### 9.1 P0 — Bloquer la mise en production (0–30 jours)

| # | Action | Constat lié | Effort | Critère d'acceptation |
|---|---|---|---|---|
| 1 | Consommer la réservation et sortir le stock à la validation du BL | V-01 | M | Stock théorique = physique après 10 ventes ; aucun disponible négatif |
| 2 | Rendre les lots de paie uniques par période | P-01 | S | Un second appel renvoie 409, aucun doublon de bulletin/écriture |
| 3 | Comptabiliser le paiement de la paie | C-02 | S | 422 soldé après paiement ; écriture équilibrée |
| 4 | Comptabiliser chaque règlement fournisseur | C-01 | M | 401 = factures - règlements ; chaque paiement a son écriture |
| 5 | Corriger `company_id` des séquences + contrainte d'unicité | F-01 | S | Test à 2 entreprises, 10 factures chacune, aucune collision |
| 6 | Rendre les échecs de comptabilisation visibles et rejouables | C-05 | M | Dashboard « sources non comptabilisées » ; clôture bloquée |
| 7 | Exclure les brouillons du « déjà facturé » | F-02 | S | Une commande reste facturable après suppression d'un brouillon |
| 8 | Décider du périmètre paie (étendre CMU/FDFP/301/DISA ou retirer la promesse) | P-08 | M | Discours commercial et documentation alignés |
| 9 | Tester la restauration de sauvegarde | Transverse | S | Restauration complète sur environnement de test |

### 9.2 P1 — Fiabiliser le cœur (30–90 jours)

| # | Action | Constat lié | Effort |
|---|---|---|---|
| 10 | Valider les lignes de commande/facture/POS avec les règles du devis | V-03 | M |
| 11 | Rendre la vente comptoir atomique | V-04 | M |
| 12 | Gérer les lignes au mètre au POS et le stock négatif | V-05 | M |
| 13 | Contrôle de crédit + conditions de paiement + échéance facture | V-07, F-04 | M |
| 14 | Avoir complet (lignes, imputation partielle, retour stock, statut facture) | F-05 | L |
| 15 | Facture autonome | F-03 | S |
| 16 | Corriger le bilan et unifier le lettrage | C-03, C-06 | M |
| 17 | Reporter le crédit de TVA et gérer les paiements partiels | C-04 | M |
| 18 | Prorata, absences, heures supplémentaires, ancienneté | P-02 | L |
| 19 | Net à payer, avances, transport exonéré | P-03 | M |
| 20 | Audit des prix/remises + seuils par rôle | V-09 | S |
| 21 | Rapport de caisse par mode de paiement | V-08 | M |
| 22 | Tableau de bord de réconciliation (stock, 411, 401, 422, TVA) | §6.2 | M |

### 9.3 P2 — Étendre et scaler (90–180 jours)

| # | Action | Constat lié |
|---|---|---|
| 23 | Persister les besoins d'achat et brancher les abonnés d'événements | V-02 |
| 24 | Retours marchandise et statuts de commande complets | V-06 |
| 25 | Congés/absences, registre RH, visites médicales | P-07 |
| 26 | Fichier de virement et rapprochement paie | P-04 |
| 27 | Conversion multi-devises avec écarts de change | F-06 |
| 28 | Offline caisse + synchronisation | Ops |
| 29 | API Mobile Money et réconciliation automatique | Ops |
| 30 | BI marge par produit/site/chantier | C-08 |
| 31 | Traitement de paie en lot performant | 7.5 |
| 32 | Portail client / suivi de commande | Vision |

---

## 10. Contrôles de recette à mettre en place

### 10.1 Contrôles automatiques (quotidiens)

| Contrôle | Formule / seuil | Alerte |
|---|---|---|
| Stock négatif | `quantity_on_hand < 0` | Bloquante |
| Réservation orpheline | réservation active sans commande ouverte > 30 j | Haute |
| Stock théorique vs mouvements | `Σ mouvements` ≠ `quantity_on_hand` | Haute |
| Facture sans écriture | `invoice.status = posted` et aucune écriture `source_type=invoice` | Critique |
| Paiement sans écriture | `payment.status = paid` et aucune écriture `source_type=payment` | Critique |
| Paie sans écriture | `payslip.state = done` et aucune écriture `source_type=payslip` | Critique |
| Paiement de paie non comptabilisé | lot `paid` sans écriture de règlement 422 | Critique |
| Règlement fournisseur non comptabilisé | `supplier_invoice.paid_amount` > somme des écritures de règlement | Critique |
| Séquence en doublon | même référence sur deux documents, ou compteur `last_number` incohérent | Critique |
| Facture sans échéance | `due_date IS NULL` sur facture à crédit | Moyenne |
| Remise anormale | `discount_percent > seuil` ou remise globale > seuil | Haute |
| Avoir non imputé | avoir `issued` depuis > 30 j | Moyenne |

### 10.2 Contrôles de clôture mensuelle (checklist)

- [ ] Toutes les commandes livrées ont un BL `delivered/completed`.
- [ ] Toutes les factures émises sont `posted` et ont une écriture.
- [ ] Tous les paiements sont lettrés ou justifiés.
- [ ] 411 auxiliaire = balance générale 411.
- [ ] 401 auxiliaire = balance générale 401.
- [ ] 422 paie = nets des bulletins - règlements de paie.
- [ ] 4431/4452 = déclarations de TVA de la période.
- [ ] Stock théorique = inventaire physique (ou écart justifié).
- [ ] Avoirs imputés ou provisionnés.
- [ ] Bilan : actif = passif.
- [ ] Compte de résultat : résultat = produits - charges.
- [ ] Aucune source métier non comptabilisée.
- [ ] Lots de paie : un seul lot validé/payé par période.
- [ ] Sauvegarde du mois restaurée avec succès sur un environnement de test.

### 10.3 Indicateurs de pilotage à corriger

| Indicateur | Définition actuelle | Définition cible |
|---|---|---|
| Marge brute | CA - toutes dépenses | CA net - coût d'achat des ventes |
| Encours client | Factures - paiements | Factures - paiements - avoirs |
| Reste à livrer | Commandé - `quantity_delivered` (jamais mis à jour) | Commandé - livré (BL validés) |
| CA | Factures non annulées (brouillons exclus ?) | Factures comptabilisées + avoirs |
| Trésorerie | Paiements - dépenses | Mouvements bancaires rapprochés |
| Coût employeur | Brut + patronal | Brut + patronal + taxes assises sur salaires |

---

## 11. Annexes

### 11.1 Fichiers et zones inspectés

**Vente / stock / livraison**
- `backend/app/modules/sales/services/{quote_service,order_service,pos_service,pos_session_service}.py`
- `backend/app/modules/sales/models/{quote,order,pos_session,pos_fund_movement}.py`
- `backend/app/modules/sales/schemas/__init__.py`
- `backend/app/modules/stock/services/stock_service.py`
- `backend/app/modules/stock/models/inventory.py`
- `backend/app/modules/delivery/services/delivery_service.py`
- `backend/app/modules/delivery/models/delivery.py`

**Facturation / paiements**
- `backend/app/modules/invoicing/services/{invoice_service,dunning_service}.py`
- `backend/app/modules/invoicing/api/invoices.py`
- `backend/app/modules/invoicing/models/invoice.py`
- `backend/app/modules/payments/services/payment_service.py`
- `backend/app/modules/payments/models/payment.py`

**Comptabilité**
- `backend/app/modules/accounting/services/{posting_service,journal_service,vat_service,financial_service,ohada,fiscal_regime}.py`
- `backend/app/modules/accounting/api/{credit_notes,allocations,posting,financial_reports,ohada}.py`
- `backend/app/modules/accounting/models/{credit_note,invoice_allocation,journal_entry}.py`
- `backend/app/modules/accounting/data/{ohada_chart,sycebnl_chart}.py`
- `backend/app/modules/accounting/services/{account_service,depreciation_service}.py`

**Paie / RH**
- `backend/app/modules/payroll/services/{payslip_service,rule_engine,declaration_service,settings_service,contract_service,employee_service}.py`
- `backend/app/modules/payroll/seed/payroll_ci.py`
- `backend/app/modules/payroll/models/{employee,contract,period,payslip,structure}.py`
- `backend/app/modules/payroll/api/{periods,payslips,declarations,settings,contracts,employees,structures}.py`

**Transverse**
- `backend/app/core/{database,tenant,config}.py`
- `backend/app/core/services/sequence_service.py`
- `backend/app/core/models/{sequence,company}.py`
- `backend/app/shared/{events,enums}.py`
- `backend/app/modules/reporting/services/analytics.py`
- `backend/app/modules/crm/models/partner.py`
- `docs/specifications_core_v2.md`, `docs/note_paie_cote_ivoire_2026.md`, `docs/rapport_integration_paie_OCA.md`
- `README.md`
- Écrans : `frontend/src/app/dashboard/{sales,invoicing,payroll,accounting,treasury}`, `frontend/src/app/dashboard/sales/pos`.

### 11.2 Vérifications exécutées

| Vérification | Commande | Résultat |
|---|---|---|
| Moteur de paie | `python test_payroll.py` (backend) | ✅ **59/59 contrôles passés** |
| Numérotation à deux entreprises | Script isolé SQLite : entreprise B (id 2), deux `next_value("invoice")` | ❌ **COLLISION confirmée : `FAC-000001` deux fois** |
| Recherche des sorties de stock | `Select-String record_movement` sur tout le backend | Seuls POS et réception fournisseur appellent le mouvement |
| Recherche des abonnés événements | `Select-String event_bus.subscribe` | Aucun abonné |
| Recherche CMU/FDFP/État 301/DISA | `Select-String` sur tout le backend | Aucune occurrence |
| Recherche crédit/conditions de paiement | `Select-String credit_limit` | Aucun usage métier |
| Recherche `company_id = 1` | `Select-String` | Deux occurrences dans `sequence_service.py` |
| Documentation de paie | Lecture de `docs/note_paie_cote_ivoire_2026.md` | Barème 2026 et contrôles décrits |

> Les quatre processus n'ont **pas** été rejoués de bout en bout sur une base réelle. Les constats sont issus de la lecture du code et des tests existants ; ils doivent être confirmés par des tests d'intégration avant correction.

### 11.3 Hypothèses et limites

1. **Analyse statique** : aucune donnée de production, aucun journal d'exploitation, aucun entretien utilisateur n'a été consulté.
2. **Multi-tenant** : le constat F-01 est déduit du code (filtre ORM + valeur par défaut) ; il doit être confirmé par un test à deux entreprises, que je recommande d'ajouter.
3. **Prix concurrents** : relevés publics au 14/12/2026, affichés en CAD pour Odoo selon la géolocalisation ; à convertir et à faire confirmer par un partenaire local. Les prix des éditeurs de paie locaux ne sont pas tous publics.
4. **Conformité** : le barème ITS/CNPS 2026 est un jeu de départ ; la validation finale par un expert paie est **obligatoire**. Les obligations CMU/FDFP/État 301/DISA sont citées d'après une source de marché, à confirmer auprès des organismes.
5. **Comptabilité** : les conclusions sur les acomptes (4191) et le traitement TVA sont des points de méthode à valider avec un expert-comptable ; elles ne constituent pas un avis fiscal.
6. **Commercial** : aucun chiffre de marché interne (CAC, ARPU, churn) n'a été inventé ; le modèle CFO est un cadre à remplir avec les coûts réels.

### 11.4 Glossaire

- **BAC** : tôle profilée utilisée en couverture/façade, vendue au mètre linéaire avec coupes multiples.
- **BL** : bon de livraison.
- **CNPS** : Caisse Nationale de Prévoyance Sociale (Côte d'Ivoire).
- **DISA** : Déclaration Individuelle Annuelle des Salaires.
- **FDFP** : Fonds de Développement de la Formation Professionnelle.
- **ITS** : Impôt sur les Traitements et Salaires (remplace IS/CN/IGR).
- **OHADA / SYSCOHADA** : organisation et référentiel comptable applicables en Afrique de l'Ouest.
- **RICF** : Réduction d'Impôt pour Charges de Famille.
- **SMIG** : Salaire Minimum Interprofessionnel Garanti.
- **TEE / RME / RSI / RNI** : régimes fiscaux ivoiriens selon le chiffre d'affaires.

---

## 12. Conclusion

Le produit a **un vrai actif métier** : la profondeur du devis BAC, la caisse, la paie 2026 et la comptabilité OHADA ne s'improvisent pas. Mais un ERP ne se juge pas au nombre d'écrans : il se juge à la **capacité à produire des chiffres justes et traçables** à la clôture. En l'état, quatre chaînes critiques sont rompues (stock, achat, règlement fournisseur, paiement de paie) et deux promesses commerciales ne sont pas tenables (multi-entreprise, paie ivoirienne complète).

La bonne trajectoire n'est pas d'ajouter des modules. C'est de **fermer les boucles existantes**, de prouver par des tests qu'un mois complet se clôture sans correction manuelle, puis de vendre à quelques clients pilotes exigeants. Si cette preuve est faite, le vertical « matériaux + OHADA + paie CI » est défendable. Si elle ne l'est pas, le risque n'est pas commercial : il est de réputation, et il est fatal pour un ERP.


---

## 13. Journal des corrections P0 (14/12/2026)

Les sept corrections logicielles P0 ont été implémentées, couvertes par des tests et validées par la suite complète du backend.

| Constat | Correctif livré | Fichiers clés | Test de non-régression |
|---|---|---|---|
| **V-01** Stock jamais consommé | Sortie de stock à la première validation `delivered`/`completed` : réservations consommées, mouvements `outbound`, idempotence par `stock_consumed_at`, filtrage `company_id` des niveaux | `stock_service.py`, `delivery_service.py`, `delivery.py` | `tests/test_delivery_stock.py` |
| **F-01** Numérotation entreprise 1 | Entreprise résolue depuis le contexte (ou `company_id` explicite) ; repli mono-entreprise ; contrainte `(company_id, model, agency_id)` **et** unicité documentaire `(company_id, reference)` (migration `company_scoped_refs_20261215`) | `sequence_service.py`, `sequence.py`, modèles de documents, migrations | `tests/test_sequence_company.py` (deux entreprises, même `FAC-000001`, insertion réelle) |
| **F-02** Brouillons comptés comme facturés | Brouillons et proformas exclus du « déjà facturé » et de la liste des commandes facturables | `invoice_service.py` | `tests/test_billable_orders.py` (contrat mis à jour) |
| **C-01** Règlements fournisseurs partiels | Nouvelle entité `SupplierPayment` : une écriture `D 401 / C 5xx` par décaissement | `purchases/models/__init__.py`, `supplier_invoice_service.py`, `posting_service.py`, migration | `tests/test_supplier_payment_posting.py` |
| **C-02** Paiement de paie non comptabilisé | Écriture `D 422 / C 521 ou 571` au paiement du lot ; trésorerie et date paramétrables | `posting_service.py`, `payslip_service.py`, `periods.py` | `tests/test_payroll_posting.py` |
| **C-05** Échecs comptables silencieux | Statut métier et écriture validés dans la même transaction ; l'échec propage et laisse le document en brouillon/à valider | `invoice_service.py`, `payment_service.py`, `supplier_invoice_service.py`, `payslip_service.py` | `tests/test_accounting_atomicity.py` |
| **P-01** Lots de paie duplicables | Contrôle service + contrainte `(company_id, period_id)` ; la course concurrente est tranchée par la base | `period.py`, `payslip_service.py`, migration | `tests/test_payroll_posting.py` |
| **Retours marchandise** | Retour total **ou partiel ligne à ligne**, traçabilité `DeliveryReturn`, réintégration du stock et avoir client automatique (D 709 + TVA / C 411), imputé si le solde le permet | `delivery/models`, `delivery_service.py`, `stock_service.py`, `credit_note.py`, migration `delivery_returns_20261215` | `tests/test_delivery_return_credit.py` |
| **Validation lot de paie** | `validate_run()` valide tous les bulletins dans une seule transaction ; aucune écriture partielle en cas de panne | `payslip_service.py` | `tests/test_accounting_atomicity.py` |

**Validation exécutée**

- `python -m pytest tests -q` → **195 tests passés** (dont les scénarios retour partiel/avoir et atomicité du lot de paie).
- `python test_payroll.py` → **59/59 contrôles passés**.
- `python scripts/backup_restore_check.py` → **101 tables, 4 394 lignes identiques**, intégrité `ok` après restauration réelle de `erp_dev.db`.
- `python -m alembic upgrade head` → migrations `p0_corrections_20261214`, `company_scoped_refs_20261215` et `delivery_returns_20261215` appliquées sur `erp_dev.db` et sur une base SQLite neuve.
- `python -m alembic downgrade p0_corrections_20261214` puis `upgrade head` → aller-retour validé ; les contraintes documentaires redeviennent globales au downgrade puis composites au réupgrade.
- `python -m alembic downgrade company_scoped_refs_20261215` puis `upgrade head` → tables de retours créées/supprimées/recréées sans perte de données.
- Règlement fournisseur en espèces via l'API → écriture `D 401 / C 571`, plus de mode de paiement ignoré par la route.
- `ruff check` backend et `npm run type-check` / `npm run lint` frontend → aucun avertissement nouveau.

**Tâches de clôture réalisées**

1. **Sauvegarde/restauration** : `local_backup.py` sauvegarde réellement SQLite (API `backup`, plus de faux fichier marqueur) et PostgreSQL (`pg_dump` custom). Script `scripts/backup_restore_check.py` + test `tests/test_backup_restore.py` + procédure `docs/exploitation_sauvegarde_restauration.md`.
2. **Historique des règlements fournisseurs** : `SupplierPaymentRead.payments` exposé par `SupplierInvoiceRead`, dialogue « Historique des règlements » dans l'écran Achats (référence, date, trésorerie, montant).
3. **Date de sortie/retour de stock** : `stock_consumed_at` et `stock_returned_at` exposés dans `DeliveryRead` et affichés sur la fiche du bon.
4. **Retour de marchandise** : `POST /delivery/notes/{id}/return` accepte un retour total ou une liste de quantités par ligne. `DeliveryReturn` / `DeliveryReturnLine` tracent chaque reprise ; le stock est réintégré dans ses entrepôts d'origine ; un avoir client est créé, comptabilisé puis imputé à la facture si son solde le permet. L'écran BL expose les quantités, l'historique des retours et la référence de l'avoir.

**Limites assumées**

1. **P-08** : P-08.1 à P-08.5 sont livrés (paramètres versionnés, CNPS/CMU/FDFP/taxes, déclarations mensuelles avec exports, statuts et lignes figées, déclarations annuelles avec exports, dashboard conformité) ; la migration PostgreSQL a été appliquée sur le VPS dev le 15/12/2026. La validation experte reste à faire. Voir `docs/p08_integration_paie_cote_ivoire.md`.
2. **Retour sans facture rattachable** : le stock et les quantités sont enregistrés, les montants sont calculés depuis la commande, mais aucun avoir automatique n'est émis ; la régularisation commerciale doit être créée manuellement.
3. **Sauvegarde PostgreSQL** : le script de vérification automatique traite SQLite ; la restauration PostgreSQL doit viser une base cible dédiée et être validée par l'exploitant.



---

## 14. Diagnostic ciblé — modules complémentaires (15/12/2026)

### 14.1 Périmètre et méthode

Modules évalués : **Point de vente, Contact/CRM, Catalogue, Stock, Livraison, Paiements, Dépenses, Trésorerie, Achats**.

Méthode identique aux sections 2 à 6 : lecture du code backend, des schémas, des routes et des services ; vérification des états et des champs réellement utilisés ; recherche des contrôles manquants ; application des lentilles `review-team` (correction, sécurité, architecture, qualité, performance, tests, simplicité) et des lentilles `founder` (Offers, Monopoly, Product).

> **Important** : les corrections P0 de la section 13 sont prises en compte. Les constats V-01 (stock consommé à la livraison), C-01 (règlements fournisseurs), C-02 (paie payée), C-05 (atomicité factures/paiements) et les retours marchandise ne sont **pas** rejoués comme des défauts actuels.

### 14.2 Synthèse par module

| Module | Note logique métier | Maturité | Risque dominant |
|---|---:|---|---|
| **Point de vente** | **5 / 10** | Vente comptoir complète, session de caisse, ticket, stock unitaire | Vente non atomique, stock négatif, lignes au mètre non décrémentées |
| **Contact / CRM** | **4 / 10** | Annuaire tiers, contacts, adresses, chantiers, surcharge par établissement | Crédit client jamais contrôlé, doublons, pas de suivi commercial |
| **Catalogue** | **6 / 10** | Produits, variantes, prix, attributs, disponibilité par établissement | Références non uniques, conversions d'unités ignorées, produits désactivés vendables |
| **Stock** | **4 / 10** | Mouvements, réservations, retours, multi-entrepôts | Stock négatif autorisé, pas de valorisation ni de comptabilisation |
| **Livraison** | **6 / 10** | BL manuel/planifié, coupes, consommation stock, retours et avoirs | BL multiples pour une même commande, reste à livrer non suivi |
| **Paiements** | **6 / 10** | Encaissement, sur-paiement contrôlé, comptabilisation atomique, annulation/reprise | Client du paiement non contrôlé vs facture, lettrage non unifié |
| **Dépenses** | **3 / 10** | Saisie rapide et comptabilisation par catégorie | Dépense enregistrée sans écriture, pas de validation ni de pièce |
| **Trésorerie** | **6 / 10** | Comptes, relevés, rapprochement manuel/automatique, rapport | Clôture de relevé sans contrôle d'exhaustivité |
| **Achats** | **6 / 10** | BC, réceptions partielles, factures, règlements, rapprochement | Facture conforme au BC non exigée avant comptabilisation |

### 14.3 Point de vente

#### POS-01 — 🔴 Critique — La vente comptoir n'est pas une transaction unique

- **Preuve** : `pos_service.py:103-144` crée la commande, écrit la sortie de stock puis **commit** ; `pos_service.py:148-176` crée ensuite la facture comptabilisée et le paiement. Le contrôle « montant reçu insuffisant » intervient seulement à la ligne 157, après ces écritures.
- **Effet** : une erreur de paiement, de facture ou un arrêt du serveur peut laisser une commande, un mouvement de stock et une facture sans encaissement. Le ticket et la caisse divergent.
- **Scénario** : le caissier valide un panier de 500 000 FCFA, le stock est décrémenté, la facture est comptabilisée, puis la connexion tombe avant le paiement. La marchandise est sortie et la créance existe, mais la caisse n'a rien reçu.
- **Correction** : une seule unité de travail pour commande + stock + facture + paiement, ou saga avec compensation explicite ; valider l'encaissement avant les écritures définitives.

#### POS-02 — 🔴 Critique — Le stock négatif et les lignes au mètre restent mal traités

- **Preuve** : `pos_service.py:131-141` ne sort le stock que si `not line.sell_by_length`. `stock_service.py:555-557` décrémente `quantity_on_hand` sans vérifier le disponible ni refuser le négatif. `record_movement` **commit** lui-même à la ligne 579.
- **Effet** : une tôle vendue au comptoir ne sort pas du stock ; un article peut être vendu au-delà du disponible et créer un stock négatif silencieux. La valorisation et le réapprovisionnement deviennent faux.
- **Scénario** : stock réel 2 tôles, deux ventes de 5 mètres passent sans contrôle ; le stock reste à 2 ou devient négatif selon la ligne, et le magasinier ne peut pas préparer la découpe.
- **Correction** : conversion des lignes au mètre vers l'unité de stock, contrôle du disponible avant sortie, refus ou alerte paramétrable sur stock négatif, et suppression des commits internes du service Stock.

#### POS-03 — 🟠 Haute — Le rapport de caisse compte toutes les ventes comme des espèces

- **Preuve** : `pos_session_service.py:311-324` calcule le théorique avec `SUM(SalesOrder.amount_total)` pour la session, sans filtrer le mode de paiement, le crédit ou l'absence de paiement.
- **Effet** : une vente Mobile Money, carte ou à crédit gonfle le solde de caisse théorique ; l'écart de clôture est faux et le caissier peut être suspecté à tort.
- **Scénario** : 1 000 000 FCFA de ventes dont 600 000 en Mobile Money ; la caisse affiche 1 000 000 attendus alors que seuls 400 000 espèces sont présents.
- **Correction** : ne compter dans le théorique caisse que les paiements `cash` effectivement encaissés, et présenter les autres moyens dans des colonnes séparées.

#### POS-04 — 🟡 Moyenne — Pas de paiement fractionné ni de mode hors ligne

- **Preuve** : `PosSaleCreate` (`sales/schemas/__init__.py:253-267`) ne porte qu'un `method` et un `amount` uniques ; le service ne crée qu'un paiement.
- **Effet** : impossibilité de régler une partie en espèces et une partie en Mobile Money, ou de continuer à vendre lors d'une coupure réseau — deux attentes fréquentes en magasin de matériaux.
- **Correction** : liste de paiements par vente, statut `pending` pour les ventes hors ligne, file de synchronisation idempotente.


### 14.4 Contact / CRM

#### CT-01 — 🟠 Haute — La limite de crédit et les conditions de paiement ne sont jamais appliquées

- **Preuve** : `Partner.credit_limit` et `Partner.payment_terms_days` existent (`crm/models/partner.py:69-70`), mais aucune occurrence métier hors CRM, import/export et fournisseurs. Aucun contrôle dans `OrderService`, `InvoiceService` ou `PaymentService`.
- **Effet** : un client peut commander et être facturé bien au-delà de son plafond ; l'encours n'est pas bloqué et les conditions de paiement ne produisent pas d'échéance.
- **Scénario** : plafond 2 000 000 FCFA, encours 1 800 000, nouvelle commande 1 000 000 acceptée sans alerte.
- **Correction** : calculer l'encours (factures non soldées + commandes en cours), bloquer ou exiger une validation au-delà du plafond, reporter les conditions jusqu'à `due_date`.

#### CT-02 — 🟠 Haute — Aucun contrôle de doublon sur les tiers

- **Preuve** : `crm_service.create_partner` (`crm_service.py:25-56`) ne recherche ni téléphone, ni e-mail, ni nom normalisé ; `Partner` n'a pas de contrainte unique sur `code`, `phone` ou `email` (`partner.py:45-53`).
- **Effet** : le même client peut exister plusieurs fois, avec des encours, des factures et des relances dispersés. Les imports Excel amplifient le problème.
- **Correction** : déduplication par téléphone/e-mail/numéro fiscal, fusion de fiches, contrainte d'unicité sur le code par entreprise.

#### CT-03 — 🟡 Moyenne — Suppression d'un tiers sans garde-fou documentaire

- **Preuve** : `crm_service.delete_partner` (`crm_service.py:124-130`) supprime directement ; l'API `partners.py:231-256` ne vérifie ni factures, ni commandes, ni paiements. Les clés étrangères de `Invoice.partner_id` et `SalesOrder.partner_id` sont sans `ondelete`.
- **Effet** : soit la suppression échoue en erreur d'intégrité peu explicite, soit elle laisse des documents orphelins selon le schéma. L'historique commercial devient fragile.
- **Correction** : désactivation logique par défaut, refus explicite si documents ouverts, archivage avec conservation des références.

#### CT-04 — 🟡 Moyenne — Ce n'est pas encore un CRM, mais un annuaire

- **Preuve** : les modèles se limitent à `Partner`, `Contact`, `PartnerAddress`, `Site` et `PartnerCategory` ; aucun modèle d'activité, d'opportunité, de tâche, de relance ou de pipeline.
- **Effet** : le commercial ne peut pas suivre un prospect, une visite, une relance ou un devis non signé dans le module. La valeur « CRM » est surestimée.
- **Correction** : activités, tâches, opportunités et pipeline minimal, ou positionner le module comme « référentiel tiers ».

### 14.5 Catalogue

#### CAT-01 — 🟠 Haute — Référence produit non unique

- **Preuve** : `Product.reference` et `Product.barcode` sont de simples colonnes indexées (`catalogue/models/product.py:154-155`), sans `UniqueConstraint`. `create_product` vérifie le code-barres en applicatif (`product_service.py:265-275`) mais ne vérifie **pas** une référence fournie ni ne protège la course concurrente.
- **Effet** : deux produits peuvent porter `CIM-42` ou le même code-barres, ce qui rend le scan, les prix et les stocks ambigus.
- **Scénario** : deux magasins créent le même jour un produit « Ciment 42,5 » avec la même référence ; les ventes et mouvements se répartissent sur deux fiches.
- **Correction** : contrainte unique `(company_id, reference)` et `(company_id, barcode)` + validation applicative ; migration des doublons existants.

#### CAT-02 — 🟠 Haute — Le facteur de conversion d'unité n'est jamais utilisé dans les flux

- **Preuve** : `Product.conversion_factor`, `purchase_unit_id` et `sale_unit_id` existent (`product.py:171-177`), mais aucun service de vente, stock, achat ou livraison ne les applique. Les quantités sont utilisées telles quelles, par exemple `stock_service.py:555-557`.
- **Effet** : acheter en tonnes et vendre en sacs, ou stocker en mètres et vendre en pièces, produit des quantités et des valorisations fausses.
- **Scénario** : achat de 2 tonnes (conversion 20 sacs/t), stock enregistré comme 2 unités, vente de 10 sacs déduit 10 unités → stock négatif et prix de revient faux.
- **Correction** : définir une unité de stock canonique, convertir à chaque entrée/sortie, stocker la quantité et l'unité d'origine, tester les conversions.

#### CAT-03 — 🟠 Haute — Un produit désactivé ou non vendable reste vendable par API

- **Preuve** : `product_agency_service.assert_available` (`product_agency_service.py:406-421`) ne vérifie que l'exception d'établissement `ProductAgency`. Il ne regarde ni `Product.status`, ni `enable_sales`, ni `enable_pos`, ni la catégorie inactive. `order_service.py:55-58` appelle uniquement ce contrôle.
- **Effet** : un produit brouillon, désactivé ou interdit au POS peut être ajouté à une commande ou à une vente comptoir avec un identifiant forgé.
- **Correction** : centraliser une règle `assert_sellable(product, agency, channel)` vérifiant statut, activation, catégorie et établissement ; l'appliquer au devis, à la commande, à la facture et au POS.

#### CAT-04 — 🟡 Moyenne — Seuils de réapprovisionnement déclarés mais inutilisés

- **Preuve** : `Product.reorder_point` et `reorder_quantity` (`product.py:200-201`) n'ont aucune occurrence dans les services ou les écrans.
- **Effet** : aucune alerte de stock bas, aucun besoin d'achat automatique ; le module Stock ne peut pas piloter le réassort alors que la donnée est saisie.
- **Correction** : calcul quotidien des produits sous seuil, alerte dashboard et proposition de besoin d'achat (lien avec V-02).


### 14.6 Stock

#### STK-01 — 🔴 Critique — Le stock négatif est accepté sans contrôle

- **Preuve** : `stock_service.py:555-557` fait `quantity_on_hand -= quantity` pour un `outbound` ; `:563-565` fait de même pour un transfert ; aucune vérification de `level.available` ni refus de valeur négative. `loss` et `damage` retirent aussi sans plancher (`:573-574`).
- **Effet** : une sortie ou un transfert supérieur au stock crée un stock négatif. Les ventes suivantes, le disponible et la valorisation sont faux ; le stock physique et le stock théorique divergent.
- **Scénario** : stock 10 sacs, transfert de 15 vers un autre entrepôt → source à −5, cible à +15. Le total groupe peut rester cohérent, mais l'entrepôt source est irréel.
- **Correction** : refuser toute sortie/transfert supérieur au disponible (ou paramètre d'alerte explicite), verrouiller la ligne de stock, tracer l'écart d'inventaire.

#### STK-02 — 🔴 Critique — Les mouvements de stock committent à l'intérieur du service

- **Preuve** : `record_movement` appelle `await self.session.commit()` (`stock_service.py:579`) ; `reserve` (`:101`), `release` (`:135`) et `reserve_across_warehouses` (`:181`) committent aussi. Les appelants (POS, réception, livraison) ne peuvent donc pas englober le mouvement dans leur propre transaction.
- **Effet** : une vente ou une réception peut laisser un mouvement de stock validé alors que la facture, le paiement ou le statut du document échoue ensuite. L'atomicité métier est impossible.
- **Correction** : supprimer les commits des services de domaine, laisser l'API/unité de travail committer une seule fois ; tests de panne injectée.

#### STK-03 — 🟠 Haute — Aucune valorisation ni comptabilisation du stock

- **Preuve** : `StockMovement.unit_cost` est stocké (`stock_service.py:542-554`) mais aucun service de comptabilité n'est appelé pour les entrées/sorties/ajustements. La recherche `post_stock`/`inventory.*post` ne retourne aucun posting.
- **Effet** : le stock existe en quantité mais pas en valeur comptable ; le coût des ventes, la marge et le bilan ne sont pas alimentés par les mouvements. Le stock peut être vendu sans écriture de sortie de stock.
- **Correction** : valorisation au coût moyen ou FIFO, écriture `D 603 / C 37` ou `D 37 / C 603` selon le sens, et état de rapprochement stock ↔ grand livre.

#### STK-04 — 🟠 Haute — Pas d'inventaire physique ni d'état de valorisation

- **Preuve** : `stock/api/inventory.py` n'expose que les entrepôts, niveaux, disponible et mouvements. Il n'y a ni session d'inventaire, ni comptage, ni écart, ni état valorisé.
- **Effet** : l'entreprise ne peut pas figer un inventaire annuel, justifier les écarts ni produire une valeur de stock fiable pour la clôture.
- **Correction** : session d'inventaire par entrepôt, comptage, validation des écarts avec motif, génération d'un mouvement d'ajustement et d'un état valorisé.

#### STK-05 — 🟡 Moyenne — Les seuils de réapprovisionnement ne déclenchent rien

- **Preuve** : voir CAT-04 ; `reorder_point` n'est utilisé nulle part.
- **Effet** : le stock peut tomber à zéro sans alerte, alors que le champ est présent dans le catalogue.
- **Correction** : alerte quotidienne et proposition de besoin d'achat.

### 14.7 Livraison

#### LIV-01 — 🔴 Critique — Plusieurs BL complets peuvent être créés pour une même commande

- **Preuve** : `DeliveryNote.order_id` est nullable et sans contrainte d'unicité (`delivery/models/delivery.py:41-43`). `create_from_order` (`delivery_service.py:831-883`) ne vérifie pas l'existence d'un BL antérieur ; à la validation, chaque BL consomme le stock (`:376-377`).
- **Effet** : deux BL complets pour la même commande sortent deux fois la marchandise. Le stock est surestimé en sortie, la commande peut être clôturée avec des quantités incohérentes.
- **Scénario** : l'utilisateur clique deux fois sur « créer le BL » ; deux BL de 100 sacs sont validés → 200 sacs sortis pour une commande de 100.
- **Correction** : contrainte/contrôle « un BL actif par commande », ou BL partiels avec quantités cumulées contrôlées ; idempotence de la création.

#### LIV-02 — 🟠 Haute — `quantity_delivered` n'est jamais mis à jour

- **Preuve** : `SalesOrderLine.quantity_delivered` existe (`sales/models/order.py:129`) mais aucune occurrence dans `delivery_service.py` ou `order_service.py`. Les BL portent leurs propres quantités (`delivery.py:125-126`) sans retour vers la ligne de commande.
- **Effet** : le « reste à livrer » et les indicateurs de commande sont faux ; une commande partiellement livrée peut être clôturée ou relancée sans contrôle.
- **Correction** : mettre à jour la quantité livrée à la validation du BL, contrôler le cumul ≤ commandé, exposer le reste à livrer.

#### LIV-03 — 🟠 Haute — Le BL planifié automatiquement perd les coupes BAC

- **Preuve** : `create_from_order` copie les coupes (`delivery_service.py:875-883`) ; `plan_from_invoice` crée les lignes sans `DeliveryLineCut` (`:247-259`). Le constat V-10 reste donc ouvert.
- **Effet** : le magasinier reçoit « 190 m » sans le détail 10 × 5,50 m + 20 × 4,50 m + 15 × 3,00 m ; la préparation est impossible.
- **Correction** : factoriser la construction des lignes et copier systématiquement les coupes, y compris depuis la facture.

#### LIV-04 — 🟡 Moyenne — Aucun contrôle du statut de commande à la création manuelle

- **Preuve** : `create_from_order` (`:831-846`) charge la commande et crée le BL sans vérifier `order.status` ; seules les transitions du BL sont contrôlées.
- **Effet** : un BL peut être préparé pour une commande brouillon ou annulée.
- **Correction** : n'autoriser que les commandes confirmées/en cours et bloquer les commandes annulées.


### 14.8 Paiements

#### PAY-01 — 🔴 Critique — Le client du paiement peut différer du client de la facture

- **Preuve** : `create_payment` charge la facture (`payment_service.py:113-135`) et contrôle son statut et le reste dû, mais **ne compare pas** `invoice.partner_id` à `data.partner_id`. Le paiement est enregistré avec `data.partner_id` (`:137-142`), puis `post_payment` crédite le compte 411 avec `payment.partner_id` (`posting_service.py:422-428`).
- **Effet** : un encaissement peut solder la facture d'un client tout en créditant le compte d'un autre. Les balances auxiliaires et les relances sont fausses.
- **Scénario** : facture du client A, paiement saisi avec le client B ; la facture A passe à `paid`, mais la dette de B diminue.
- **Correction** : exiger `payment.partner_id == invoice.partner_id` pour tout encaissement lié, ou dériver le partenaire de la facture et le journaliser.

#### PAY-02 — 🟠 Haute — Le lettrage client reste à deux vérités

- **Preuve** : `create_payment` met à jour `Invoice.paid_amount` (`payment_service.py:154-166`) sans créer d'`InvoiceAllocation`. Le constat C-06 reste donc ouvert pour les paiements.
- **Effet** : l'écran de lettrage et l'encours facture peuvent afficher des restes différents ; un paiement lettré sur une autre facture n'est pas correctement réconcilié.
- **Correction** : créer une allocation par paiement, dériver `paid_amount` des allocations et interdire la double saisie.

#### PAY-03 — 🟡 Moyenne — Pas de statut « en attente / rejeté / impayé »

- **Preuve** : `Payment.status` est créé directement à `paid` (`payment_service.py:147-149`) ; les seuls états utilisés sont `paid` et `draft` (retour en brouillon). Aucun traitement d'impayé, de chèque rejeté ou de virement non reçu.
- **Effet** : un chèque ou un virement non encaissé est comptabilisé comme recette définitive ; la trésorerie et le compte client sont faux jusqu'à correction manuelle.
- **Correction** : statuts `pending`, `cleared`, `bounced`, workflow de lettrage bancaire et écriture de rejet.

#### PAY-04 — 🟡 Moyenne — Aucun rapprochement automatique paiement ↔ relevé

- **Preuve** : `Payment` n'a pas de lien vers `BankStatementLine` ; la trésorerie rapproche des écritures, pas des paiements métier. Aucun `payment_id` sur la ligne de relevé.
- **Effet** : le rapprochement bancaire ne peut pas prouver quel encaissement correspond à quel crédit bancaire ; le travail reste manuel.
- **Correction** : conserver la référence paiement dans le libellé ou une colonne dédiée et proposer un rapprochement automatique.

### 14.9 Dépenses

#### DEP-01 — 🔴 Critique — Une dépense peut rester enregistrée sans écriture comptable

- **Preuve** : `expense_service.create_expense` **commit** la dépense (`expense_service.py:49-51`), puis appelle `PostingService.post_expense` dans un `try/except Exception` qui se contente de `rollback` (`:53-65`). Le même schéma C-05 que les factures avant correction subsiste ici.
- **Effet** : en cas de compte manquant, d'exercice clôturé ou de panne, la dépense existe, la trésorerie n'est pas débitée et aucune alerte bloquante n'est émise. Le résultat et la trésorerie divergent.
- **Scénario** : dépense de 250 000 FCFA le 31/12 sur un exercice déjà clôturé ; la dépense est visible, mais aucune charge n'est comptabilisée.
- **Correction** : statut `accounting_pending`, transaction unique dépense + écriture, file de reprise et blocage de clôture.

#### DEP-02 — 🟠 Haute — Aucun contrôle de montant positif

- **Preuve** : `ExpenseCreate.amount` est un `float` sans `gt=0` (`finance/schemas/__init__.py:9-17`) ; le service convertit directement `float(data.amount)` (`expense_service.py:42`).
- **Effet** : une dépense nulle ou négative peut être enregistrée et comptabilisée à l'envers, ce qui réduit artificiellement les charges ou augmente la trésorerie.
- **Correction** : `Field(gt=0)`, contrôle service et test de rejet.

#### DEP-03 — 🟠 Haute — Pas de validation, de pièce jointe ni de taxe

- **Preuve** : `Expense` ne contient que `reference`, `label`, `category`, `amount`, `expense_date`, `payment_method`, `supplier_id`, `notes` (`finance/models/expense.py:17-35`). Aucun statut, approbateur, justificatif, taux de TVA ou compte de charge explicite.
- **Effet** : impossible d'appliquer un circuit d'approbation, de rattacher un reçu ou de justifier la TVA déductible. Le contrôle interne est faible.
- **Correction** : statut brouillon/validé/payé, pièce jointe, taxe et compte de charge, seuils d'approbation.

#### DEP-04 — 🟡 Moyenne — Le module ne sait que créer et lister

- **Preuve** : `finance/api/expenses.py` n'expose que `GET /expenses` et `POST /expenses` ; aucun update, delete, validate, pay, export ou détail.
- **Effet** : une erreur de saisie ne peut pas être corrigée dans l'interface ; le module reste une saisie rapide, pas une gestion de dépenses.
- **Correction** : CRUD complet, workflow et export.


### 14.10 Trésorerie

#### TRE-01 — 🟠 Haute — Un relevé peut être clôturé avec des lignes non rapprochées

- **Preuve** : `close_statement` (`treasury_service.py:191-198`) passe simplement `status = "closed"` ; il ne vérifie ni les lignes non rapprochées, ni l'égalité `solde initial + mouvements = solde final`.
- **Effet** : une clôture bancaire peut masquer des écarts ou des opérations non pointées ; le rapport de rapprochement suivant part d'une base fausse.
- **Correction** : refuser la clôture tant qu'il reste des lignes non rapprochées ou un écart de solde non justifié ; exiger une note d'écart.

#### TRE-02 — 🟠 Haute — Plusieurs relevés ouverts possibles pour un même compte

- **Preuve** : `create_statement` (`treasury_service.py:151-163`) ne vérifie pas qu'un relevé `open` existe déjà pour `account_id`. Aucune contrainte d'unicité partielle n'est posée.
- **Effet** : deux relevés ouverts sur le même compte et la même période peuvent être saisis ; les lignes et les soldes se répartissent entre deux documents.
- **Correction** : un seul relevé ouvert par compte/période, contrôle service et contrainte.

#### TRE-03 — 🟡 Moyenne — Le compte comptable de trésorerie n'est pas validé

- **Preuve** : `create_account` (`treasury_service.py:72-87`) enregistre `account_code` sans vérifier qu'il existe dans le plan comptable ni qu'il s'agit d'un compte de trésorerie (classe 5).
- **Effet** : le rapprochement peut cibler un compte de charge ou un compte inexistant ; les écritures ne sont pas rattachées à la bonne trésorerie.
- **Correction** : valider le compte, son type et son journal à la création ; empêcher la modification d'un compte déjà utilisé.

#### TRE-04 — 🟡 Moyenne — Pas de virement interne ni d'import de relevé

- **Preuve** : les méthodes se limitent aux comptes, relevés, lignes et rapprochement. Aucun transfert entre comptes, aucune importation CSV/OFX.
- **Effet** : les virements caisse → banque et les relevés bancaires doivent être ressaisis hors ERP, avec risque d'oubli et de double saisie.
- **Correction** : virement interne idempotent, import de relevé et règles de rapprochement.

### 14.11 Achats

#### ACH-01 — 🔴 Critique — Le rapprochement BC × BR × facture est informatif, jamais bloquant

- **Preuve** : `create_invoice` calcule `matching_status` (`supplier_invoice_service.py:236-240`), mais `post` (`:301-337`) ne teste jamais ce statut. Une facture avec `qty_diff`, `price_diff` ou `no_reference` peut être comptabilisée puis payée.
- **Effet** : une facture peut être payée sans réception, pour une quantité supérieure ou à un prix différent du bon de commande. Le contrôle à trois voies ne protège pas la trésorerie.
- **Scénario** : BC 100 sacs à 5 000 ; facture 150 sacs à 6 000, aucune réception ; la facture est comptabilisée et réglée.
- **Correction** : bloquer `post` si le matching n'est pas `match_ok`, ou exiger une dérogation tracée et limitée ; tester les trois cas.

#### ACH-02 — 🟠 Haute — Une facture peut référencer le BC d'un autre fournisseur

- **Preuve** : `create_invoice` (`supplier_invoice_service.py:189-243`) accepte `order_id` sans vérifier que `order.supplier_id == data.supplier_id`, ni que les lignes appartiennent au BC.
- **Effet** : la dette est créée chez le mauvais fournisseur, et le rapprochement compare la facture à un BC étranger.
- **Correction** : vérifier le fournisseur, les lignes et le statut du BC avant création ; refuser sinon.

#### ACH-03 — 🟠 Haute — Deux réceptions brouillon peuvent dépasser le reste à recevoir

- **Preuve** : `create_reception` contrôle la quantité au moment de la création (`reception_service.py:122-138`), mais `validate` (`:170-211`) ne refait pas le contrôle. Deux brouillons créés sur le même reste peuvent être validés successivement.
- **Effet** : `quantity_received` dépasse `quantity`, le stock est sur-incrémenté et le statut de commande devient incohérent.
- **Correction** : revalider le reste à réception sous verrou au moment de la validation, ou réserver la quantité à la création du brouillon.

#### ACH-04 — 🟡 Moyenne — Pas de retour/avoir fournisseur structuré

- **Preuve** : les services Achats couvrent BC, réception, facture, paiement et annulation de facture ; aucun flux de retour marchandise fournisseur ou d'avoir fournisseur avec sortie de stock n'est exposé.
- **Effet** : un retour au fournisseur se traite manuellement, sans mouvement de stock ni réduction de dette suivie.
- **Correction** : retour fournisseur ligne à ligne, sortie de stock, avoir fournisseur et lettrage.

#### ACH-05 — 🟡 Moyenne — Le matching compare la facture au commandé avant le reçu

- **Preuve** : `_compute_matching` (`supplier_invoice_service.py:552-573`) ajoute `qty_vs_ordered` et `qty_vs_received`, mais le statut global est calculé sans distinguer les deux. Une facture peut être marquée `qty_diff` pour un écart au commandé alors que la réception est partielle et normale.
- **Effet** : les utilisateurs apprennent à ignorer l'alerte, ce qui vide le contrôle de son sens.
- **Correction** : distinguer `qty_vs_ordered` (information) et `qty_vs_received` (bloquant), avec tolérance paramétrable.


### 14.12 Lecture technique — lentilles « review-team »

#### Correction

- Les défauts de calcul et d'intégrité P0 corrigés en section 13 ne réapparaissent pas dans le code actuel : consommation du stock à la livraison, règlements fournisseurs, paie payée et atomicité facture/paiement sont bien traités.
- Les défauts résiduels les plus graves sont **POS-01/POS-02**, **STK-01/STK-02**, **DEP-01**, **PAY-01** et **ACH-01** : ils peuvent produire un stock, une trésorerie ou une dette faux sans erreur visible pour l'utilisateur.

#### Sécurité et abus

- **PAY-01** permet de créditer le mauvais client ; **CT-01** permet de dépasser un plafond de crédit ; **DEP-02** accepte une dépense négative ; **ACH-01** permet de payer une facture non conforme.
- Les permissions sont bien présentes par module, mais plusieurs contrôles métier ne sont pas doublés côté service : un utilisateur autorisé peut contourner l'écran.

#### Architecture

- Les services de domaine committent eux-mêmes (`stock_service.py:579`, `pos_service.py:144`, `expense_service.py:50`, `treasury_service.py:85`) : l'unité de travail métier est éclatée. C'est la cause racine de POS-01, STK-02 et DEP-01.
- Les intégrations stock → comptabilité, livraison → commande et paiement → lettrage ne sont pas des contrats explicites ; elles reposent sur des champs rarement mis à jour (`quantity_delivered`) ou sur des services qui s'ignorent.

#### Qualité et conventions

- Les services sont lisibles et les schémas Pydantic sont présents, mais les contrôles de cohérence sont dispersés et parfois seulement côté API.
- Les champs déclarés mais inutilisés restent nombreux : `conversion_factor`, `reorder_point`, `quantity_delivered`, `credit_limit`, `payment_terms_days`. Ils donnent une fausse impression de fonctionnalité.

#### Performance et fiabilité

- Les transactions longues et les commits intermédiaires augmentent le risque d'états partiels en cas de coupure.
- Les recherches de doublons produit/tiers se font en applicatif sans contrainte base : deux requêtes concurrentes peuvent créer le même code.

#### Tests

- Les tests existants couvrent bien les corrections P0 : `test_delivery_stock.py`, `test_delivery_return_credit.py`, `test_supplier_payment_posting.py`, `test_accounting_atomicity.py`, `test_sequence_company.py`.
- Il manque des tests de non-régression sur : paiement avec mauvais client, dépense non comptabilisée, stock négatif, double BL, réception concurrente, produit désactivé, conversion d'unité, clôture de relevé avec lignes non rapprochées.

#### Simplicité et périmètre

- Le POS, le CRM et les dépenses sont volontairement simples ; c'est acceptable pour un pilote, à condition de ne pas les vendre comme des modules complets.
- Le catalogue est très riche (variantes, attributs, prix, e-commerce, établissements) mais les règles de vente ne suivent pas toute cette richesse.


### 14.13 Lecture commerciale — lentilles « founder »

#### Lens « Offers » — valeur perçue et obstacles à l'achat

- **Force** : le couple **catalogue BAC + POS + livraison avec coupes** est une proposition concrète pour un négoce de matériaux. La paie ivoirienne et le multi-établissement renforcent la valeur.
- **Faiblesse** : la promesse « stock juste, caisse juste, dépenses justes » n'est pas encore tenue. Un client perdra confiance au premier stock négatif ou à la première dépense non comptabilisée.
- **Score : 6/10 — FUND IF**. Conditions : corriger les cinq constats critiques de cette section avant les pilotes payants.

#### Lens « Monopoly » — positionnement défendable

- **Niche réelle** : matériaux de construction + OHADA + paie CI + découpe BAC + multi-agences. C'est plus défendable qu'un ERP horizontal générique.
- **Limite** : le POS, le CRM et les dépenses sont faciles à copier ; le vrai verrou reste la profondeur métier BAC, la paie locale et la qualité de la migration.
- **Score : 6/10 — FUND IF** si le produit est vendu comme vertical assisté, pas comme « ERP complet ».

#### Lens « Product » — « ça marche »

- **Force** : les écrans existent, les statuts sont pensés, les PDF et les permissions sont là. La démonstration est crédible.
- **Faiblesse** : les parcours stock, dépense, crédit client et achat peuvent produire des chiffres faux sans alerte. Le produit n'est pas encore « sûr » en exploitation.
- **Score : 5/10 — FUND IF avec conditions**. Conditions : stock fiable, dépenses atomiques, crédit client appliqué, achats bloqués sur écart, caisse par mode de paiement.

**Vote consolidé (modules complémentaires) : 2 FUND IF, 1 PASS — moyenne 5,7/10.**
Le vote global de la section 8 reste cohérent : la valeur est réelle, mais la confiance d'exploitation doit être gagnée avant la vente large.

### 14.14 Priorités issues de ce diagnostic

| Priorité | Correction | Modules | Effet attendu |
|---|---|---|---|
| P0 | Rendre POS atomique et supprimer les commits internes du stock | POS, Stock | Caisse et stock cohérents |
| P0 | Refuser le stock négatif et convertir les unités | Stock, Catalogue, POS | Quantités et valorisation fiables |
| P0 | Rendre la dépense atomique et positive | Dépenses | Trésorerie et charges justes |
| P0 | Vérifier le client du paiement vs la facture | Paiements | Balance client fiable |
| P0 | Bloquer la comptabilisation d'une facture fournisseur non conforme | Achats | Pas de paiement sans réception/prix validé |
| P1 | Empêcher les BL multiples et suivre `quantity_delivered` | Livraison, Vente | Reste à livrer fiable |
| P1 | Appliquer le plafond de crédit et les conditions de paiement | Contact, Vente, Facturation | Encours maîtrisé |
| P1 | Vérifier `status`/`enable_sales`/catégorie avant vente | Catalogue | Pas de vente de produit désactivé |
| P1 | Refuser la clôture d'un relevé non rapproché | Trésorerie | Rapprochement bancaire probant |
| P2 | Ajouter activités, opportunités et pipeline CRM | Contact | Passage d'annuaire à CRM |
| P2 | Ajouter retours fournisseur et avoirs structurés | Achats | Boucle achat complète |
| P2 | Ajouter import de relevé et virement interne | Trésorerie | Moins de ressaisie |


### 14.15 Preuves, limites et vérifications

- **Preuves principales** : `pos_service.py`, `pos_session_service.py`, `stock_service.py`, `delivery_service.py`, `payment_service.py`, `expense_service.py`, `treasury_service.py`, `supplier_invoice_service.py`, `reception_service.py`, `product_service.py`, `product_agency_service.py`, `crm_service.py`.
- **Vérifications exécutées** : `python test_payroll.py` → **103 contrôles OK** ; `python -m pytest -q` → **196 tests passés** (les tests existants ne couvrent pas les constats ci-dessus) ; `ruff` → OK ; `npm run type-check` et `npm run build` → OK.
- **Limites** : diagnostic statique, sans campagne de tests de charge ni test de panne injectée sur ces neuf modules. Les constats de concurrence (double BL, réception, doublon produit) sont déduits du code et doivent être confirmés par un test concurrent.
- **Ce que ce diagnostic ne tranche pas** : les seuils de crédit par client, la politique de stock négatif (refus strict ou tolérance), le choix de valorisation (coût moyen/FIFO), le circuit d'approbation des dépenses et le niveau de détail attendu du CRM.

---

*Fin de l'extension du diagnostic — 15/12/2026.*

