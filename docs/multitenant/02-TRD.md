# 02 — TRD : architecture technique

## 1. Stack en place (à respecter)

Backend FastAPI + SQLAlchemy 2 async + Alembic + Pydantic v2, PostgreSQL
(SQLite en dev), Celery/Redis. Frontend Next.js App Router + TypeScript,
TanStack Query, Axios (`src/lib/api/client.ts`). Auth maison JWT (`PyJWT`).

## 2. Axes d'isolation

```
Company (tenant 1 — existant)      → WHERE company_id = :ctx
   └── Agency / Établissement (tenant 2 — nouveau)
                                     → WHERE (agency_id IS NULL OR agency_id = :ctx)
```

- `agency_id IS NULL` = **socle hérité** (donnée d'entreprise, partagée).
- `superadmin` ⇒ contexte `company=None` (aucun filtre d'entreprise) ; s'il a
  choisi un établissement, le filtre `agency_id` s'applique quand même : il
  consulte alors les données de ce site, pas celles de tous les sites.
- L'identité (`users`, `agencies`, `user_agencies`, `companies`) est **exclue**
  du filtre `agency_id` : elle reste bornée par l'entreprise.
- Le contexte est remis à zéro à l'entrée et à la sortie de **chaque requête**
  (middleware `tenant_context_isolation`) pour éviter toute fuite entre deux
  requêtes servies par la même tâche asyncio.
- Le filtre est appliqué **côté serveur uniquement**, au niveau ORM, donc
  identique pour l'API REST, les tâches Celery et les scripts internes.

## 3. Alternatives écartées

| Option | Pourquoi non |
|---|---|
| Une base PostgreSQL par établissement | 40+ tables, migrations ×N, sauvegardes ×N ; ingérable pour un groupe de 3-10 succursales. |
| Un schéma PostgreSQL par établissement | Alembic multi-schémas + `search_path` par requête ; incompatible avec les jointures inter-établissements du socle partagé. |
| Une `Company` par établissement | casserait les données héritées (tiers/catalogue partagés) et le RBAC unique ; nécessiterait une table de groupe et une refonte de tous les filtres. |
| **Discriminant `agency_id` + filtre ORM (retenu)** | une seule base, un seul jeu de migrations, isolation vérifiable par test, compatible socle hérité. |

## 4. Contexte d'exécution

`app/core/tenant.py` :

```python
_current_company_id: ContextVar[int | None]
_current_agency_id: ContextVar[int | None]      # nouveau
set_current_company(cid); set_current_agency(aid)
get_current_company();    get_current_agency()
```

Deux invariants :

1. **Source de vérité = base + jeton**, jamais un en-tête HTTP libre.
2. **Filtre fermé par défaut** : sans contexte, aucun filtre (compatibilité
   ascendante et tâches système) ; avec contexte, filtre strict.

## 5. Filtre ORM (`app/core/database.py`)

Extension du listener existant `do_orm_execute` :

```python
agency_id = get_current_agency()
for mapper in orm_exec_state.all_mappers:
    table = mapper.class_.__table__
    if "agency_id" in table.columns:
        clauses.append(or_(table.c.agency_id.is_(None),
                           table.c.agency_id == agency_id))
```

- Opt-out explicite : `.execution_options(include_all_agencies=True)`.
- Les chargements de colonnes/relations (`is_column_load`,
  `is_relationship_load`) ne sont pas refiltrés.
- Modèles **exclus** de l'axe établissement (`AGENCY_EXCLUDED_MODELS`) :
  `User`, `UserAgency`, `Agency`, `Company` — l'identité est bornée par
  l'entreprise, pas par le site.
- **Estampillage** : listener `before_flush` qui renseigne `agency_id` sur tout
  objet `new` des modèles portant la colonne, si le contexte est défini. Le
  client ne peut donc pas « oublier » le champ ni le falsifier.
- **Cycle de vie du contexte** : un middleware HTTP appelle
  `reset_tenant_context()` avant et après chaque requête. Sans cela, un
  contexte pouvait survivre d'une requête à la suivante (même tâche asyncio) et
  filtrer les données du mauvais établissement — défaut détecté par la suite
  `test_tenant_agency`.

## 6. Contrat JWT

| Claim | Sens |
|---|---|
| `sub` | identifiant utilisateur |
| `company_id` | entreprise (existant) |
| `agency_id` | établissement actif (`null` = choix en attente) |
| `pending_agency` | `true` ⇒ le jeton n'autorise que le choix d'établissement |
| `tv` | version de jeton (D-10) : comparée à `users.token_version`, obligatoire |
| `scopes`, `exp`, `iat`, `iss`, `type` | inchangés |

Règles :

- `pending_agency=true` ⇒ toute route hors *allowlist*
  (`/auth/agencies`, `/auth/select-agency`, `/auth/me`, `/auth/logout`,
  `/auth/refresh`) répond `403 agency_required` (EF-07).
- Le refresh token porte aussi `agency_id` + `pending_agency` : le
  rafraîchissement ne peut pas élargir la portée.
- L'affectation est **revalidée en base à chaque requête** (l'utilisateur peut
  perdre un établissement entre deux rafraîchissements).

## 7. Sécurité

| Menace | Parade |
|---|---|
| Falsification d'établissement côté client | claim signée JWT + revalidation d'affectation en base |
| Jeton antérieur au déploiement (sans `tv`) | refusé (`401`) — invalidation forcée D-10 |
| Accès aux données sans sélection | `403 agency_required` (allowlist) |
| Fuite par jointure implicite | filtre ORM sur **tous** les mappers de la requête |
| Oubli d'estampillage dans un service | listener `before_flush` |
| Élévation de privilège (`can_admin_all_agencies`) | champ non exposé en écriture hors `PUT /core/agencies/{id}/admins` réservé superadmin |
| Régression mono-établissement | aucune affectation ⇒ comportement historique (R-11) |

## 8. Performance

- Colonne `agency_id` indexée sur **chaque** table isolée (`ix_<table>_agency_id`).
- Index composites recommandés : `(company_id, agency_id, <clé de tri>)` sur les
  tables à fort volume (`invoices`, `journal_entries`, `payments`,
  `stock_movements`).
- Le filtre ajoute une seule prédicat OR sur colonne indexée ⇒ aucun coût notable.

## 9. Compatibilité & déploiement

- Colonnes **nullable** : migration sans verrou long, déploiement en une passe.
- Backfill : `agency_id` des lignes existantes = établissement siège
  (`agencies.is_headquarters`, sinon premier `agencies.id` de l'entreprise).
- Rollback : `downgrade` supprime les colonnes et la table `user_agencies`.
- `init_db()` (tests) crée les tables depuis les modèles : aucun script requis.

## 10. Décisions techniques restantes

Voir `08-DECISIONS-AND-OPEN-QUESTIONS.md` : D-01 (portée du choix
inter-entreprises), D-03 (séquences par établissement), D-05 (périmètre exact
des tables isolées), D-06 (booléen vs permission).
