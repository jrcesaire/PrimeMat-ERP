# 05 — BSD : conception des services backend

## 1. Endpoints

### Auth (`/api/v1/core/auth`) — extension

| Méthode | Route | Rôle | Réponse |
|---|---|---|---|
| POST | `/login` | connexion | `Token` + `agency_id`, `requires_agency_selection`, `agencies[]` |
| GET | `/agencies` | établissements autorisés | `AgencyRead[]` |
| POST | `/select-agency` | choix / changement | nouveau `Token` (claim `agency_id`) |
| GET | `/me` | profil | `UserReadWithRoles` + `agency`, `agencies`, `can_admin_all_agencies`, `requires_agency_selection` |
| POST | `/refresh` | rafraîchissement | conserve `agency_id` + `pending_agency` |

### Établissements (`/api/v1/core/agencies`) — nouveau routeur

| Méthode | Route | Droit | Description |
|---|---|---|---|
| GET | `/` | `agency:view` | liste filtrée (admin groupe : toute l'entreprise ; sinon les siennes) |
| POST | `/` | `agency:create` **+** admin groupe | création |
| GET | `/{id}` | `agency:view` + portée | détail |
| PUT | `/{id}` | `agency:edit` + portée | mise à jour partielle |
| GET | `/{id}/users` | `user:view` + portée | utilisateurs affectés (`AgencyMemberRead` : + `group_admin`, `group_auditor`) |
| POST | `/{id}/users` | `user:edit` + portée | affecte `{user_ids: []}` |
| DELETE | `/{id}/users/{user_id}` | `user:edit` + portée | retire l'affectation |
| PUT | `/{id}/roles` | superadmin | `{user_id, group_admin?, group_auditor?}` — rôles de portée groupe (D-02/D-09) |

Codes d'erreur :

| HTTP | `detail.code` | Sens |
|---|---|---|
| 403 | `agency_required` | choix d'établissement non effectué |
| 403 | `agency_forbidden` | établissement hors périmètre |
| 403 | `agency_admin_required` | création/administration non autorisée |
| 404 | `agency_not_found` | identifiant inconnu |
| 409 | `agency_code_exists` | code déjà utilisé dans l'entreprise |

## 2. Contrat JWT (rappel TRD §6)

```
{ sub, company_id, agency_id, pending_agency, scopes, type, iss, iat, exp }
```

`pending_agency = true` ⇔ `agency_id = null` **et** plusieurs établissements
disponibles : le jeton n'autorise que l'allowlist `/auth/*`.

## 3. Chaîne de dépendances FastAPI

```
get_current_user
 ├── decode_access_token
 ├── SELECT user (rôles eager)
 ├── revalidation : user_agencies / is_superuser / can_admin_all_agencies
 ├── set_current_company(...)   # None si superuser
 └── set_current_agency(...)    # None si superuser, sinon claim revalidée
get_current_active_user → is_active
require_permission(r, a) → RBAC inchangé
```

Résolution de l'établissement (`AuthService.resolve_agency_id`) :

```
si user.is_superuser              → claim si fournie et valide, sinon None
sinon si claim absente            → agency_id principal (user.agency_id) ou unique affectation
sinon si claim ∈ affectations     → claim
sinon si can_admin_all_agencies
       et claim ∈ agences(company) → claim
sinon                             → 403 agency_forbidden
```

## 4. Services

| Service | Méthodes | Responsabilité |
|---|---|---|
| `AuthService` | `authenticate`, `get_tokens(agency_id, pending)`, `refresh_access_token`, `allowed_agencies`, `resolve_agency_id` | jetons + périmètre |
| `AgencyService` (nouveau) | `list_for_user`, `create`, `update`, `assign_users`, `remove_user`, `set_group_admin` | CRUD + affectations |
| `setting_service` | inchangé (phase 1) | — |

## 5. Filtre & estampillage (`app/core/database.py`)

```python
# lecture
@event.listens_for(AsyncSession.sync_session_class, "do_orm_execute")
def _apply_tenant_filter(state):
    if get_current_agency() is not None:
        for mapper in state.all_mappers:
            t = mapper.class_.__table__
            if "agency_id" in t.columns:
                clauses.append(or_(t.c.agency_id.is_(None), t.c.agency_id == aid))

# écriture
@event.listens_for(AsyncSession.sync_session_class, "before_flush")
def _stamp_agency(session, ctx, instances):
    if (aid := get_current_agency()) is None:
        return
    for obj in session.new:
        if "agency_id" in obj.__table__.columns and obj.agency_id is None:
            obj.agency_id = aid
```

## 6. Audit

Événements à journaliser (`audit_log`) :

| Événement | Charge utile |
|---|---|
| `agency.created` | `agency_id`, acteur |
| `agency.updated` | champs modifiés |
| `agency.user.assigned` / `.removed` | `agency_id`, `user_id`, acteur |
| `auth.agency.selected` | `user_id`, `agency_id` (traçabilité des accès) |

## 7. Tâches asynchrones

Les workers Celery n'ont pas de requête HTTP : ils doivent fixer
explicitement le contexte (`set_current_company`, `set_current_agency`) à partir
des paramètres de la tâche, sinon ils s'exécutent sans filtrage (comportement
actuel, préservé).

## 8. Compatibilité ascendante

- Colonnes ajoutées **nullable** ; payloads inchangés (champs additifs).
- Toute réponse `Token` gagne 3 champs : les clients existants les ignorent.
- Aucune affectation ⇒ `agency_id = null` ⇒ filtres inactifs ⇒ comportement
  identique à aujourd'hui.
