# 06 — IPD : plan d'implémentation

Convention : chaque phase est **livrable et testable seule**, sans rupture pour
les utilisateurs existants (R-11).

## Phase 0 — Cadrage (fait)

- [x] Lecture du socle (tenant, auth, modèles, frontend).
- [x] Dossier `docs/multitenant/*`.
- [ ] Validation des décisions D-01, D-02, D-03, D-05, D-07.

**Sortie** : accord écrit sur le périmètre des tables isolées.

## Phase 1 — Socle backend *(implémenté dans cette itération)*

| # | Tâche | Fichiers |
|---|---|---|
| 1.1 | Contexte d'établissement (ContextVar + helpers) | `app/core/tenant.py` |
| 1.2 | `AgencyMixin` + filtre ORM + estampillage `before_flush` | `app/core/database.py` |
| 1.3 | Enrichissement `Agency` (siège, logo, slogan, mentions légales) | `app/core/models/company.py` |
| 1.4 | `UserAgency` + `User.can_admin_all_agencies` | `app/core/models/agency_membership.py`, `models/user.py` |
| 1.5 | Colonne `agency_id` sur le périmètre facturation / trésorerie / comptabilité | modèles des modules concernés |
| 1.6 | Migration Alembic (colonnes + table + backfill) | `alembic/versions/…` |
| 1.7 | Schémas Pydantic (agence, jetons enrichis) | `app/core/schemas/agency.py`, `schemas/auth.py` |
| 1.8 | Services (résolution d'établissement, CRUD agences) | `services/auth_service.py`, `services/agency_service.py` |
| 1.9 | Dépendances (contexte + allowlist `pending_agency`) | `dependencies/auth.py` |
| 1.10 | Endpoints auth + routeur `agencies` | `api/auth.py`, `api/agencies.py`, `api/__init__.py` |
| 1.11 | Suite de tests dédiée + harnais pytest | `backend/test_tenant_agency.py`, `tests/test_tenant_agency.py` |

**DoD** : `alembic upgrade head` passe sur une copie de base ; la suite dédiée
affiche son marqueur de succès ; `pytest` reste vert ; login mono-établissement
inchangé.

## Phase 1 bis — Décisions d'arbitrage *(implémenté)*

| # | Décision | Mise en œuvre |
|---|---|---|
| 1.b1 | **D-02 RBAC** | permissions `agency:admin_all` / `agency:view_all`, rôles `group_admin` / `group_auditor` ; `users.can_admin_all_agencies` supprimé |
| 1.b2 | **D-09 Auditeur** | rôle `group_auditor` en lecture seule sur tous les établissements |
| 1.b3 | **D-10 Invalidation** | `users.token_version` + claim `tv` obligatoire (accès et refresh) |
| 1.b4 | **D-03 Code court** | `agencies.short_code` (3 caractères, unique par entreprise, obligatoire à la création) |
| 1.b5 | Migration | `2026-12-02_1100_agency_rbac_20261202` (schéma + backfill des codes courts) |
| 1.b6 | Rôles sur base existante | `sync_system_permissions()` crée désormais aussi les rôles système manquants |

**DoD atteint** : 51 vérifications end-to-end (dont RBAC groupe, auditeur
lecture seule, jeton périmé refusé, code court obligatoire/unique) ; migration
rejouée sur une copie de la base de développement.

## Phase 2 — Frontend du parcours *(implémenté dans cette itération)*

| # | Tâche | Fichiers |
|---|---|---|
| 2.1 | Types `Agency`, jetons enrichis | `frontend/src/lib/types.ts` |
| 2.2 | Hooks `useLogin` (aiguillage), `useAgencies`, `useSelectAgency`, `useCurrentAgency` | `frontend/src/hooks/useAuth.ts` |
| 2.3 | Écran `/select-agency` | `frontend/src/app/(auth)/select-agency/page.tsx` |
| 2.4 | Badge établissement + entrée « Changer d'établissement » | `components/layout/header.tsx` |
| 2.5 | Garde de route (jeton `pending_agency`) | `lib/agency-selection.ts` (+ test) |

**DoD** : parcours P-01, P-02, P-04 conformes ; `npm test`, `npm run type-check`
et `npm run lint` verts.

## Phase 2 bis — Périmètre opérationnel *(implémenté)*

Extension de l'axe `agency_id` (D-05) aux documents d'exploitation.

| # | Tâche | État |
|---|---|---|
| 2b.1 | `AgencyMixin` sur ventes, achats, livraison, mouvements de stock | ✅ |
| 2b.2 | Entrepôts et niveaux de stock **laissés au socle** (dépôt physique commun) | ✅ |
| 2b.3 | Migration `2026-12-02_1200_agency_ops_20261202` (18 tables + backfill au siège) | ✅ |
| 2b.4 | Tests : session de caisse isolée, entrepôt partagé visible des deux sites | ✅ |

## Phase 3 — Surcharge locale du socle *(implémenté, copy-on-write D-06)*

| # | Tâche | État | Mise en œuvre |
|---|---|---|---|
| 3.1 | `agency_id` + `override_of_id` sur `partners` et `products` | ✅ | `AgencyMixin` + colonne auto-référencée, migration `2026-12-02_1300_agency_socle_20261202` (sans backfill : le socle reste partagé) |
| 3.2 | Service générique de copie | ✅ | `app/core/services/copy_on_write.py` (`ensure_local_copy`, `restore_group_version`, `hide_overridden`) |
| 3.3 | Endpoints de personnalisation | ✅ | `PUT` d'une ligne socle → surcharge automatique ; `POST/DELETE /crm/partners/{id}/override`, idem `/catalogue/products/{id}/override` |
| 3.4 | Création au niveau socle | ✅ | `__agency_socle__` : l'estampillage automatique ignore tiers et catalogue (un nouveau tiers est partagé par défaut) |
| 3.5 | Garde-fou de suppression | ✅ | Supprimer une ligne socle depuis un site → `409 socle_readonly` |
| 3.6 | Listes et fiches résolues | ✅ | La version groupe est masquée au profit de la surcharge locale |
| 3.7 | Tests CA-04 / CA-05 | ✅ | §9 de `test_tenant_agency.py` (nom local, version groupe intacte, rétablissement) |

**Limite assumée de cette itération** : les tables filles (contacts, adresses,
propriétés, variantes) restent au socle — la surcharge porte sur les champs
propres du tiers/produit. Leur duplication locale est planifiée en phase 5.

**UI restante** : badge « hérité / personnalisé » et bouton « Rétablir la
version groupe » dans les écrans Tiers et Catalogue (les endpoints existent).

## Phase 4 — Administration des établissements *(implémenté dans cette itération)*

| # | Tâche | État | Fichiers |
|---|---|---|---|
| 4.1 | Page `/dashboard/settings/establishments` (liste + création + édition) | ✅ | `app/dashboard/settings/establishments/page.tsx`, `components/settings/establishments-tab.tsx` |
| 4.2 | Affectation des utilisateurs + case « administre tous les établissements » | ✅ | idem + `PUT /core/agencies/{id}/admins` |
| 4.3 | Entrée de navigation conditionnée aux droits (`agency:view`) | ✅ | `lib/settings-config.ts`, `components/settings/settings-nav.tsx` |
| 4.4 | Logique pure testée (validation, payload, diff d'affectations) | ✅ | `lib/agency-admin.ts` + `lib/agency-admin.test.ts` |
| 4.5 | Couverture API (mise à jour, détail, délégation, refus) | ✅ | `backend/test_tenant_agency.py` §7 |

**DoD atteint** : un administrateur groupe crée un établissement, modifie son
identité et affecte un utilisateur sans intervention technique ; la délégation
« admin groupe » reste réservée au superadministrateur (vérifié : `403`).

**Défaut corrigé pendant cette phase** : `PUT /core/agencies/{id}/admins`
répondait `UserReadWithRoles`, ce qui déclenchait un chargement paresseux de
`user.agency` hors session (`MissingGreenlet`). La réponse est désormais
`UserRead` — la fiche renvoyée n'a pas besoin des rôles.

## Phase 5 — Consolidation & exploitation

| # | Tâche |
|---|---|
| 5.1 | Séquences de numérotation par établissement (D-03) |
| 5.2 | Paramètres par établissement (`settings.agency_id`, D-07) |
| 5.3 | Rapports consolidés groupe (option `include_all_agencies`) |
| 5.4 | Journal d'audit des accès/affectations |
| 5.5 | Documentation utilisateur + guide d'exploitation |

## Ordre de merge & risques

| Risque | Parade |
|---|---|
| Régression sur les documents existants | backfill + colonnes nullable + tests |
| Filtre trop large (lignes historiques invisibles) | politique `IS NULL` = socle partagé |
| Oubli d'estampillage dans un nouveau service | listener central, test de non-régression |
| Sélection obligatoire bloquant les scripts | allowlist + contexte explicite pour Celery |
| Confusion « entreprise / établissement » | vocabulaire imposé (README) |

**Estimation** : phase 1 ≈ 2 j, phase 2 ≈ 1 j, phase 3 ≈ 3 j, phase 4 ≈ 2 j,
phase 5 ≈ 2 j (base : développeur unique connaissant le code).
