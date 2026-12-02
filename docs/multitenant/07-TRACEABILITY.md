# 07 — Matrice de traçabilité

## Besoins → règles → exigences → tests

| Besoin | Règle | Exigence | Test / vérification | Phase |
|---|---|---|---|---|
| OB-1 isolation par établissement | R-05, R-09 | EF-07, EF-08 | `test_tenant_agency.py` : `facture A invisible en B` | 1 |
| OB-1 isolation par établissement | R-09 | EF-04 | `me` renvoie `agency_id` cohérent | 1 |
| OB-2 choix à la connexion | R-02 | EF-01, EF-02 | `login` → `requires_agency_selection` + liste | 1 / 2 |
| OB-2 choix à la connexion | R-03, R-04 | EF-03 | `select-agency` → jeton porteur, ancien non élargi | 1 |
| OB-2 choix à la connexion | R-02 | EF-09 | changement d'établissement depuis le header | 2 |
| OB-3 socle commun | R-06 | EF-08 | tiers/produits visibles depuis A et B | 3 |
| OB-4 personnalisation sans contamination | R-07 | EF-08 | surcharge A n'affecte pas B | 3 |
| OB-5 non-régression | R-11 | — | `pytest`, `npm test`, `type-check` | 1 / 2 |
| Administration des établissements | R-08 | EF-05, EF-06, EF-12 | `POST /core/agencies` (403 sans droit), affectations, `PUT /admins` (403 non-superadmin) | 1 / 4 |
| Choix interrompu | R-03 | EF-07 | jeton `pending_agency` → `403 agency_required` | 1 |
| Estampillage serveur | R-12 | EF-11 | création sans `agency_id` ⇒ ligne rattachée | 1 |
| Numérotation par établissement | R-10 | — | séquences distinctes | 5 |

## Critères d'acceptation → preuve

| CA | Preuve attendue |
|---|---|
| CA-01 | `test_tenant_agency.py::login_admin_groupe` → `requires_agency_selection is True`, 2 agences |
| CA-02 | `test_tenant_agency.py::login_mono_affectation` → `requires_agency_selection is False`, `agency_id` non nul |
| CA-03 | `test_tenant_agency.py::isolation_factures` → liste vide pour B |
| CA-04 | phase 3 (socle partagé) |
| CA-05 | phase 3 (copy-on-write) |
| CA-06 | `test_tenant_agency.py::pending_blocked` → 403 |
| CA-07 | `python -m pytest` + `npm test` |

## Fichiers de code concernés (phase 1 & 2)

| Couche | Fichier | Nature |
|---|---|---|
| Contexte | `backend/app/core/tenant.py` | modifié |
| ORM | `backend/app/core/database.py` | modifié |
| Modèles | `company.py`, `user.py`, `agency_membership.py`, modules `accounting/invoicing/payments/finance` | modifié / créé |
| Schémas | `core/schemas/agency.py`, `auth.py`, `user.py`, `company.py` | créé / modifié |
| Services | `auth_service.py`, `agency_service.py` | modifié / créé |
| Dépendances | `dependencies/auth.py` | modifié |
| API | `core/api/auth.py`, `core/api/agencies.py`, `core/api/__init__.py` | modifié / créé |
| Migration | `alembic/versions/2026-12-02_…_agency_tenant.py` | créé |
| Tests | `backend/test_tenant_agency.py`, `backend/tests/test_tenant_agency.py` | créé |
| Frontend | `hooks/useAuth.ts`, `lib/types.ts`, `lib/agency-selection.ts`, `app/(auth)/select-agency/page.tsx`, `components/layout/header.tsx` | modifié / créé |
| Doc | `docs/multitenant/*`, `README.md` | créé / modifié |
