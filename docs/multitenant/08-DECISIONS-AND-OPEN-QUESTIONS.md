# 08 — Décisions d'arbitrage (validées)

Toutes les décisions sont **arbitrées** (2026-12-02). Ce fichier fait foi : les
référentiels PRD/TRD/AFD/DBD/BSD/IPD ont été alignés en conséquence.

| ID | Sujet | Décision retenue | Conséquence |
|---|---|---|---|
| **D-01** | Portée du superadmin | **A** — le rôle *Superadmin* gère tous les établissements ; le rôle *Administrateur* ne gère que l'établissement concerné | Le superadmin voit toutes les entreprises ; un administrateur est borné à son établissement actif (RBAC + périmètre) |
| **D-02** | Représentation du droit « tous les établissements » | **B — RBAC** : permission `agency:admin_all`, portée par un rôle système `group_admin` | `users.can_admin_all_agencies` **supprimé** ; le droit se donne en attribuant le rôle (traçable, révocable, auditable) |
| **D-03** | Numérotation | **A** — séquences **indépendantes par établissement**, préfixées par le **code établissement (3 caractères)**, saisi à la création | `agencies.short_code` ; `sequences.agency_id` : un compteur par site, nomenclature commune recopiée au premier document (`DEV-YOP-000123`) — **livrée** |
| **D-04** | Consolidation | **Activatable** : le superadmin voit les rapports agrégés, peut isoler un ou plusieurs établissements sur son tableau de bord, avec une tuile « CA agrégé » et des cases à cocher par établissement | `resolve_report_scope` + `AnalyticsService(agency_ids=…)` ; `/reporting/kpis|sales-trend|…` acceptent `include_all_agencies` / `agency_ids` ; `/reporting/agencies[-summary]` et tuile « CA agrégé » du tableau de bord — **livrée** |
| **D-05** | Isolation progressive | **A** — le périmètre s'étend par domaine, sans big-bang | Phase 1 = facturation/trésorerie/comptabilité (fait), phase 2 = ventes/achats/stock/livraison, phase 3 = socle surchargeable |
| **D-06** | Écriture sur le socle | **A — copy-on-write** : éditer un tiers/produit hérité crée une surcharge locale | Phase 3 **livrée** : pastille « Groupe / Personnalisé » (listes Clients et Catalogue, fiches) et action « Rétablir la version groupe » |
| **D-07** | Paramètres | **A — configuration hiérarchique** : global → entreprise → établissement, la valeur la plus spécifique gagne | `settings.agency_id` + résolution dans `SettingService.resolve` ; unicité `(company, agency, key)` ; API `GET /settings/{key}` expose `scope` et `DELETE /settings/{key}/override` — **livrée** |
| **D-08** | Paie | **B — centralisée** : la paie reste au niveau entreprise | Aucun `agency_id` sur `payroll_*` ; les bulletins ne sont pas filtrés par site |
| **D-09** | Contrôle croisé | **B — rôle « Auditeur groupe »** en lecture seule sur tous les établissements | Permission `agency:view_all` + rôle système `group_auditor` (droits de consultation uniquement) |
| **D-10** | Jetons antérieurs | **B — invalidation forcée** | `users.token_version` ; claim `tv` obligatoire dans les jetons ; un jeton sans `tv` ou avec une version périmée est refusé (`401`) |
| **D-11** | Administrer le groupe avant d'avoir choisi un site | **A — accès depuis l'écran de sélection** : le jeton « en attente de choix » autorise les routes d'*administration du groupe*, pas les routes métier | `PENDING_AGENCY_ALLOWED_PREFIXES` = `/core/agencies`, `/core/users` (déjà gardées par `agency:*` / `user:*`) ; panneau « Paramètres du groupe » modal sur `/select-agency`, affiché aux porteurs de `agency:view` / `agency:create` |

## Rôles système résultants

| Rôle (`code`) | Permissions clés | Portée |
|---|---|---|
| `admin` | toutes | établissement actif |
| `group_admin` | `agency:admin_all`, `agency:view_all`, `agency:create`, `agency:edit`, `user:view/create/edit` | tous les établissements de l'entreprise |
| `group_auditor` | `agency:view_all` + consultations (`invoice:view`, `payment:view`, `expense:view`, `treasury:view`, `journal_entry:view`, `account:view`, `report:view`…) | tous les établissements, **lecture seule** |

## Tâches restantes issues de ces décisions

**Aucune** : les onze décisions (D-01 à D-11) sont livrées — axe d'isolation,
RBAC groupe, jetons, numérotation par établissement, socle surchargeable,
paramètres hiérarchiques et consolidation des rapports.

| Décision | Livraison |
|---|---|
| D-01 à D-02, D-09 à D-10 | Phase 1-1 bis : `AgencyMixin`, `agency_id`/`pending_agency`/`tv`, rôles groupe |
| D-03 | `sequences.agency_id` + préfixe `short_code` (`DEV-YOP-000123`) |
| D-04 | `include_all_agencies` / `agency_ids` sur les rapports, tuile « CA agrégé » |
| D-05 | 18 tables opérationnelles isolées (ventes, achats, livraison, stock) |
| D-06 | Copy-on-write tiers/catalogue + pastilles et rétablissement |
| D-07 | `settings.agency_id` + cascade global → entreprise → établissement |
| D-08 | Paie centralisée (aucun `agency_id`) |
| D-11 | Paramètres du groupe accessibles depuis l'écran de sélection |

## Hypothèses de travail confirmées

1. Un établissement appartient toujourse à **une seule** entreprise.
2. Un administrateur (rôle `admin`) administre l'établissement qu'il a sélectionné.
3. Les données historiques non rattachées sont affectées au **siège**.
4. Les tâches Celery n'ont pas de contexte d'établissement (comportement explicite).
