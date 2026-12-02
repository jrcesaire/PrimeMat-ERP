# 04 — DBD : modèle de données

## 1. `agencies` (établissement) — table existante, enrichie

| Colonne | Type | Rôle |
|---|---|---|
| `id` | int PK | — |
| `company_id` | int FK `companies` CASCADE, index | entreprise propriétaire |
| `name` | varchar(200) NOT NULL | nom de l'établissement |
| `code` | varchar(20) index | code court (AG-01) |
| `address` | JSON | adresse postale (ville, pays…) |
| `phone`, `email` | varchar | contacts |
| `is_active` | bool | proposé au choix |
| **`is_headquarters`** | bool NOT NULL default false | reçoit le backfill des données existantes |
| **`short_code`** | varchar(3) index, unique par entreprise | code de numérotation (D-03), préfixe des documents |
| **`logo`** | text | identité visuelle propre (data URL) |
| **`slogan`** | varchar(255) | mention documents |
| **`ncc`, `rccm`, `share_capital`** | varchar | mentions légales locales |
| `created_at`, `updated_at` | datetime | audit |

Contraintes : `UNIQUE (company_id, code)` (tolérant aux `code` NULL) ;
index partiel recommandé sur `(company_id, is_headquarters)`.

## 2. `user_agencies` — **nouvelle table d'affectation**

| Colonne | Type | Rôle |
|---|---|---|
| `user_id` | int FK `users` CASCADE, PK | — |
| `agency_id` | int FK `agencies` CASCADE, PK | — |
| `is_default` | bool default false | présélection à la connexion |
| `created_at` | datetime | audit |

Règles : un seul `is_default` par utilisateur (garanti applicativement) ;
l'affectation ne duplique pas les rôles (RBAC au niveau entreprise).

## 3. `users` — colonne ajoutée

| Colonne | Type | Rôle |
|---|---|---|
| **`token_version`** | int NOT NULL default 1 | version des jetons (D-10) : claim `tv`, un incrément révoque toutes les sessions |

> Le booléen `can_admin_all_agencies` initialement prévu a été **supprimé** :
> le droit est porté par la permission `agency:admin_all` (rôle `group_admin`),
> conformément à la décision **D-02**.

`users.agency_id` (existant) devient l'**établissement principal** historique :
il alimente `user_agencies` lors du backfill, puis reste synchronisé.

## 4. Tables portant `agency_id` (périmètre isolé)

| Module | Tables | Phase |
|---|---|---|
| Facturation | `invoices`, `invoice_lines`, `credit_notes` | 1 |
| Paiements | `payments` | 1 |
| Trésorerie | `treasury_accounts`, `bank_statements`, `bank_statement_lines`, `expenses` | 1 |
| Comptabilité | `journal_entries`, `journal_entry_lines`, `fixed_assets`, `depreciations`, `vat_returns`, `vat_lines` | 1 |
| Ventes | `quotes`, `quote_lines`, `sales_orders`, `sales_order_lines`, `pos_sessions`, `pos_fund_movements` | 2 |
| Achats | `purchase_requests`, `purchase_request_lines`, `purchase_orders`, `purchase_order_lines`, `purchase_receptions`, `purchase_reception_lines`, `supplier_invoices`, `supplier_invoice_lines` | 2 |
| Livraison | `delivery_notes`, `delivery_lines` | 2 |
| Stock | `stock_movements`, `stock_reservations` | 2 |
| Socle surchargeable | `partners`, `products` (+ `override_of_id`) | 3 |

**Hors isolation (socle) :** `warehouses` et `stock_levels` — un dépôt physique
est partagé par les sites ; dupliquer le niveau de stock décrirait un stock
inexistant. La traçabilité par site passe par les mouvements.

Colonne : `agency_id int NULL REFERENCES agencies(id) ON DELETE SET NULL`,
indexée. **NULL = socle hérité** (visible de tous les établissements).

> Sur SQLite (postes de développement), `ALTER TABLE` ne sait pas ajouter de
> contrainte : la migration crée la colonne et l'index **sans clé étrangère**
> sur ce dialecte, et avec la clé étrangère sur PostgreSQL. La colonne, l'index
> et le comportement applicatif sont identiques.

Phase 2 (même mécanique) : ventes (`quotes`, `sales_orders`, `pos_sessions`),
achats (`purchase_orders`, `supplier_invoices`), livraison, stock
(`warehouses`, `stock_movements`…).

## 5. Matrice d'isolation par domaine

| Domaine | Niveau | Comportement attendu |
|---|---|---|
| Identité de l'établissement (nom, logo, adresse, NCC) | Établissement | lecture/écriture locale |
| Informations générales de l'entreprise | Socle | lecture partagée, surcharge locale (phase 3) |
| SOCLE surchargeable | Socle (copy-on-write) | partagés ; éditer depuis un site crée une surcharge locale (phase 3) |
| Ventes (devis, commandes, PoS) | Établissement | isolé |
| Achats (demandes, commandes, réceptions, factures fournisseur) | Établissement | isolé |
| Livraison | Établissement | isolé |
| Mouvements et réservations de stock | Établissement | isolés |
| Entrepôts et niveaux de stock | Socle | partagés (dépôt physique commun) |
| Comptabilité (journaux, écritures, balance) | Établissement | isolé |
| Plan comptable (`accounts`, `journals`) | Socle | partagé, duplicable par établissement (phase 3) |
| Trésorerie (comptes, relevés, rapprochement) | Établissement | isolé |
| Facturation (factures, avoirs, numérotation) | Établissement | isolé |
| Paiements | Établissement | isolé |
| Dépenses | Établissement | isolé |
| Immobilisations / TVA | Établissement | isolé |
| Rôles & permissions | Entreprise | inchangé |
| Modules installés | Entreprise | inchangé |
| Paramètres (`settings`) | Entreprise (phase 1) → établissement (phase 3, D-07) | inchangé pour l'instant |

## 6. Backfill (migration)

```sql
-- 1. siège par entreprise
UPDATE agencies SET is_headquarters = TRUE
 WHERE id = (SELECT MIN(a2.id) FROM agencies a2 WHERE a2.company_id = agencies.company_id);

-- 2. affectations depuis users.agency_id, sinon siège
INSERT INTO user_agencies (user_id, agency_id, is_default)
SELECT u.id, COALESCE(u.agency_id, a.id), TRUE
  FROM users u JOIN agencies a ON a.company_id = u.company_id AND a.is_headquarters;

-- 3. rattachement des pièces existantes au siège
UPDATE invoices SET agency_id = a.id FROM agencies a
 WHERE a.company_id = invoices.company_id AND a.is_headquarters
   AND invoices.agency_id IS NULL;   -- idem pour chaque table listée
```

Le backfill est **idempotent** (`WHERE agency_id IS NULL`) et exécuté dans la
même migration que l'ajout des colonnes → aucune fenêtre de données orphelines.

## 7. Séquences de numérotation (D-03)

`sequences` porte aujourd'hui `company_id` seul. Pour une numérotation par
établissement : ajouter `agency_id NULL` et faire porter l'unicité sur
`(company_id, agency_id, model)` — les lignes existantes restent au niveau
entreprise (`agency_id NULL`), donc sans rupture. Non implémenté en phase 1.

## 8. Volumétrie & index

| Table | Index recommandé |
|---|---|
| `invoices` | `(company_id, agency_id, issue_date)` |
| `journal_entries` | `(company_id, agency_id, entry_date)` |
| `payments` | `(company_id, agency_id, payment_date)` |
| `bank_statement_lines` | `(company_id, agency_id, statement_id)` |
| `stock_movements` (phase 2) | `(company_id, agency_id, created_at)` |
