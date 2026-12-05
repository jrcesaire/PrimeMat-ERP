# Backoffice d'administration — plan d'implémentation

**Produit** : PrimeMat ERP / GEA (ERP matériaux de construction)
**Dépôt** : `D:\Travail\Projets\JR\ERP Matériaux de construction`
**Version** : 1.1 — statut : **arbitré, phase 1 livrée** (cf. §12 et §15)
**Date** : 2026-12-04
**Périmètre** : nouvelle interface d'administration isolée (utilisateurs, rôles,
établissements, catalogue par établissement), plus son mode d'exploitation :
frontend séparé en local, sous-domaine public (`admin.<domaine>.<tld>`) en ligne.

> Ce document est un **plan d'exécution**, pas une documentation de référence
> complète. Il s'appuie sur l'existant et sur les référentiels déjà validés du
> dépôt (`docs/multitenant/*`), qu'il ne réécrit pas.

---

## Sommaire

| § | Contenu |
|---|---|
| 1 | Synthèse et décisions structurantes |
| 2 | État des lieux vérifié dans le code (existant / écarts) |
| 3 | Périmètre fonctionnel et matrice de droits |
| 4 | Architecture cible (local + production) |
| 5 | Modèle de données (ajouts et migrations) |
| 6 | Contrats d'API (nouveaux et corrections) |
| 7 | Conception de l'interface (design system, écrans, qualité) |
| 8 | Phases de réalisation, tâches et définitions de « terminé » |
| 9 | Stratégie de tests et intégration continue |
| 10 | Déploiement (local, VPS, sous-domaine) |
| 11 | Risques et parades |
| 12 | **Questions d'arbitrage** (Q-01 → Q-15) |
| 13 | Critères de sortie et de mise en production |
| 14 | Traçabilité besoin → tâche → test |
| 15 | Journal du document |

---

## 1. Synthèse et décisions structurantes

### 1.1 Le problème

L'administration de l'application est aujourd'hui **noyée dans l'espace de
travail** (`/dashboard/settings/*`) : les écrans « Utilisateurs »,
« Établissements » et une partie des « Modules » y cohabitent avec la
facturation, le stock et les ventes. Trois conséquences :

1. **Surface d'exposition** — un poste de caisse charge du code d'administration.
2. **Droits ambigus** — les mêmes permissions (`user:*`, `agency:*`) ouvrent des
   écrans dans l'ERP métier ; rien n'identifie clairement « je suis dans la
   console d'administration ».
3. **Trous fonctionnels** — l'affectation de rôles, la révocation de session,
   la suppression d'un établissement et l'activation d'un produit par
   établissement n'ont pas d'API (cf. §2).

### 1.2 Ce que le backoffice doit être

Une **application web séparée** (`admin-frontend/`), servie :

- en local sur `http://localhost:3100` (l'ERP reste sur `:3000`) ;
- en ligne sur `https://admin.<domaine>.<tld>` (l'ERP reste sur `https://<domaine>.<tld>`).

Elle consomme **la même API** (`/api/v1`) et **les mêmes comptes** que l'ERP :
aucun second annuaire d'identités. L'accès est gardé côté serveur par une
permission d'entrée dédiée (`admin:view`), pas par le seul fait d'avoir une URL.

### 1.3 Décisions structurantes proposées (à valider en §12)

| # | Décision proposée | Justification |
|---|---|---|
| S-1 | **Application Next.js distincte** plutôt qu'une section de l'ERP | isolation du bundle, du domaine, des cookies et du budget de performance ; la sidebar de l'ERP n'est pas réutilisable telle quelle (elle est masquée hors accueil) |
| S-2 | **Même API, mêmes comptes**, aucune table d'identité parallèle | le RBAC existe (`roles`, `permissions`, `users_roles`) et la révocation est déjà modélisée (`users.token_version`) |
| S-3 | **Permission d'entrée `admin:view`** + permissions métier existantes | le backoffice n'invente pas un second modèle de droits ; il compose ceux qui existent |
| S-4 | **Un nginx dédié au sous-domaine** exposé sur un port local séparé (`127.0.0.1:8091`) | reproduit la méthode déjà validée sur le VPS (`DEPLOIEMENT_VPS.md` §1) et isole réellement les deux vhosts |
| S-5 | **Table `product_agencies`** dédiée à l'activation produit × établissement | ne pollue pas `products` (socle partagé) ; défaut = tout activé, seules les exceptions sont stockées |
| S-6 | **Aucun écran ne supprime physiquement une pièce métier** : révocation / désactivation / archivage | un ERP ne perd pas l'historique comptable (contrainte OHADA) |

---

## 2. État des lieux vérifié dans le code

> Tout ce qui suit a été lu dans le dépôt le 2026-12-04. Les références
> `fichier:ligne` permettent de contester chaque point.

### 2.1 Socle réutilisable (aucun développement nécessaire)

| Brique | Emplacement | Apport pour le backoffice |
|---|---|---|
| RBAC (rôles ↔ permissions) | `core/models/role.py`, `core/dependencies/permissions.py` | `require_permission(ressource, action)` ; superutilisateur = `*` |
| Comptes | `core/models/user.py`, `core/api/users.py` | CRUD, `is_active`, `is_superuser`, `token_version` |
| Rôles | `core/api/roles.py` | CRUD + catalogue de permissions |
| Établissements | `core/api/agencies.py`, `core/services/agency_service.py` | CRUD, membres, rôles de portée groupe |
| Affectations N-N | `core/models/agency_membership.py` | `user_agencies` + `is_default` |
| Isolation `agency_id` | `core/database.py` (`AgencyMixin`, listener `do_orm_execute`) | filtre serveur automatique, estampillage `before_flush` |
| Révocation | `users.token_version` + claim `tv` (`core/security.py`, `core/dependencies/auth.py:127`) | mécanisme complet… mais jamais déclenché (§2.2 #5) |
| Journal d'audit | `core/models/audit_log.py` (+ écran `/dashboard/accounting/audit`, permission `audit_log:view`) | modèle `action/entity/old/new/ip/user_agent` immuable |
| Modules | `core/models/module_info.py`, `core/services/module_service.py` | activation/désactivation par module |
| Catalogue | `modules/catalogue/models/product.py` | `agency_id`, `override_of_id`, `enable_sales`, `enable_pos`, `is_shared` |
| Design system | `frontend/tailwind.config.js`, `frontend/src/components/ui/*` (26 composants) | jetons HSL clair/sombre, `entity-table`, `stat-card`, `page-header`… |
| Marque | `brand/*.svg` | symbole « M de tôle », couleurs `#6852D6` / `#25263D` / `#AA7330` |

### 2.2 Écarts vérifiés (ce qui bloque le périmètre demandé)

| # | Écart | Preuve | Impact | Tâche |
|---|---|---|---|---|
| 1 | `PUT /core/roles/{id}` **n'écrit jamais** `permission_ids` | `core/api/roles.py:99-102` exclut explicitement le champ de la boucle d'affectation | impossible de composer les accès d'un rôle → cœur du besoin « créer des rôles » | T-3.2 |
| 2 | `GET /core/roles/permissions` est **masqué** par `GET /core/roles/{role_id}` | route `/{role_id}` déclarée `:72`, `/permissions` déclarée `:127` ; `role_id: int` ⇒ `422` | l'écran ne peut pas charger le catalogue de permissions | T-3.1 |
| 3 | Aucun endpoint dédié à l'affectation de rôles | `services/user_service.py:122` (`assign_roles`) n'est atteignable que par `PUT /users/{id}` | affectation non atomique, effet de bord non maîtrisé | T-3.3 |
| 4 | `agency_ids` accepté puis **ignoré** | `schemas/user.py` (`UserCreate.agency_ids`, `UserUpdate.agency_ids`) ; `services/user_service.py:38-47` ne le lit pas, `:91-93` ignore un attribut inexistant | l'affectation multi-établissements passe aujourd'hui uniquement par `/core/agencies/{id}/users` | T-3.4 |
| 5 | `token_version` **jamais incrémenté** | lecture/comparaison seulement (`core/security.py:43-113`, `dependencies/auth.py:127`) ; aucune écriture dans le dépôt | « révoquer l'accès » ne coupe pas les sessions ouvertes | T-3.5 |
| 6 | Aucune suppression / archivage d'établissement | `core/api/agencies.py` : `GET`, `POST`, `GET/{id}`, `PUT/{id}` seulement | pas de cycle de vie complet d'un établissement | T-4.3 |
| 7 | `/core/users` sans recherche, filtre ni tri serveur | `core/api/users.py:30-49` (`skip/limit`, total recalculé par `len(all())`) | inutilisable au-delà de quelques dizaines de comptes | T-3.6 |
| 8 | `Product.is_shared` jamais consommé | seule déclaration `modules/catalogue/models/product.py:225` | l'activation produit × établissement n'existe pas | T-5.1 → T-5.4 |
| 9 | Aucun filtre de disponibilité produit par établissement | `modules/catalogue/services` | le besoin « activer/désactiver un produit pour un établissement » n'a pas de support | T-5.2 |
| 10 | Désactivation d'un compte sans coupure de session | `services/user_service.py:109-117` (`deactivate` ne touche pas `token_version`) | un compte « désactivé » garde un jeton valide jusqu'à expiration | T-3.5 |
| 11 | Aucune invitation ni réinitialisation de mot de passe administrateur | absent de `core/api/users.py` et `core/api/auth.py` (6 routes, toutes de session) | tout mot de passe est saisi par l'administrateur | Q-14 |
| 12 | Aucune permission d'entrée « backoffice » | `SYSTEM_PERMISSIONS` (`services/seed_service.py:55-100`) : pas de ressource `admin` | rien ne distingue l'accès à la console de l'accès aux écrans métier | T-1.3 |
| 13 | L'administration est **dans** l'ERP | `frontend/src/app/dashboard/settings/{users,establishments}`, rendu par `components/settings/settings-screen.tsx` (~50 Ko) | duplication inévitable si l'ERP conserve ces écrans | Q-07 |

### 2.3 Contraintes héritées à respecter

| Contrainte | Origine | Conséquence pour ce plan |
|---|---|---|
| Isolation par `company_id` puis `agency_id` | `docs/multitenant/02-TRD.md` | aucun écran ne reconstruit un filtre côté client |
| Jeton porteur de `agency_id` + `pending_agency` + `tv` | `docs/multitenant/02-TRD.md` §6 | le backoffice doit gérer l'état « choix d'établissement en attente » |
| Rôles système non modifiables/non supprimables | `core/api/roles.py:96-97`, `:119-120` | pour éditer, il faut dupliquer (Q-09) |
| Code court d'établissement obligatoire (3 car.) | `schemas/company.py:117-123` | le formulaire de création doit l'exiger |
| CORS explicite, `*` refusé en production | `core/config.py:42-230` | ajouter l'origine `admin.*` à `CORS_ORIGINS` |
| CI : ruff + pytest / lint + tsc + jest | `.github/workflows/ci.yml` | les deux frontends doivent rester verts |

---

## 3. Périmètre fonctionnel et matrice de droits

### 3.1 Les cinq domaines du backoffice

#### D1 — Console et accueil (`admin:view`)

| ID | Exigence |
|---|---|
| FR-01 | Un utilisateur sans `admin:view` (et non superutilisateur) ne voit jamais l'interface : `403` sur l'API, redirection vers `/login` sur le frontend. |
| FR-02 | L'accueil affiche 5 indicateurs **livrés en phase 1** : comptes actifs, comptes suspendus, comptes sans rôle, établissements actifs, révocations sur 7 jours (avec comparaison sur les 7 jours précédents). L'indicateur « produits désactivés » arrive en phase 6, avec la table `product_agencies` : il n'est pas annoncé avant d'exister. |
| FR-03 | Chaque indicateur porte une **base de comparaison** (période précédente ou cible) et une action à un clic vers la liste filtrée correspondante (« Goal beside the number »). |
| FR-04 | Une zone « À traiter » liste au maximum 3 anomalies actionnables : comptes sans rôle, établissements sans utilisateur, produits désactivés sur au moins un site. |
| FR-05 | L'identité de la console est distincte de l'ERP (nom, logo, pied de page) — cf. §7.2. |

#### D2 — Utilisateurs

| ID | Exigence |
|---|---|
| FR-06 | Lister avec recherche (nom, e-mail), filtres (établissement, rôle, statut) et pagination serveur. |
| FR-07 | Créer un compte : identité, mot de passe, entreprise, établissement principal, établissements additionnels, rôles. |
| FR-08 | Modifier un compte ; unicité de l'e-mail vérifiée côté serveur (`409`). |
| FR-09 | Suspendre / réactiver un compte. |
| FR-10 | **Révoquer l'accès** : `is_active = false` **et** `token_version + 1` ⇒ toutes les sessions tombent immédiatement. |
| FR-11 | Régénérer le mot de passe (saisie par l'administrateur) et révoquer les sessions dans la même opération. |
| FR-12 | Affecter / retirer des rôles (remplacement atomique), avec contrôle d'éligibilité (un non-superadmin ne peut pas attribuer `admin` ni `is_superuser`). |
| FR-13 | Affecter / retirer des établissements, dont un `is_default` (présélection à la connexion). |
| FR-14 | Suppression physique **impossible** dès qu'un compte possède des pièces ou un journal d'audit : seule la suspension est proposée (Q-06). |
| FR-15 | Aucune opération ne permet de se retirer ses propres droits, ni de suspendre le dernier superutilisateur (garde-fou serveur). |

#### D3 — Rôles et permissions

| ID | Exigence |
|---|---|
| FR-16 | Lister les rôles avec, pour chacun, le nombre de permissions et le nombre de comptes porteurs. |
| FR-17 | Créer un rôle : nom, code, description, portée (`is_global`), matrice de permissions par ressource. |
| FR-18 | Modifier un rôle **personnalisé** : la matrice est réellement enregistrée (corrige l'écart #1). |
| FR-19 | Dupliquer un rôle (y compris système) pour en faire un rôle personnalisé — seule voie d'adaptation d'un rôle système (Q-09). |
| FR-20 | Supprimer un rôle personnalisé ; refus `409` s'il est porté par au moins un compte. |
| FR-21 | La matrice est présentée **par module métier** (Catalogue, Ventes, Achats, Stock, Comptabilité, Paie, Administration…), pas comme une liste plate de 60 lignes. |
| FR-22 | Prévisualisation « ce que ce rôle ouvre » : écrans de l'ERP accessibles, dérivés des permissions. |

#### D4 — Établissements

| ID | Exigence |
|---|---|
| FR-23 | Lister : nom, code court, ville, siège, actif, nombre d'utilisateurs, nombre de produits désactivés. |
| FR-24 | Créer : nom, code, **code court 3 caractères obligatoire**, adresse, contacts, logo, mentions légales. |
| FR-25 | Modifier l'identité, dont `is_headquarters` (unicité du siège par entreprise). |
| FR-26 | Activer / désactiver (un établissement inactif disparaît de l'écran de sélection). |
| FR-27 | Archiver (suppression logique) — refusé si des pièces comptables y sont rattachées (Q-05). |
| FR-28 | Gérer les membres : ajout/retrait, et promotion « administrateur groupe » / « auditeur groupe » réservée au superutilisateur (règle déjà en place, `PUT /core/agencies/{id}/roles`). |

#### D5 — Catalogue par établissement

| ID | Exigence |
|---|---|
| FR-29 | Afficher le catalogue avec, pour l'établissement filtré, l'état « actif » ou « désactivé ». |
| FR-30 | Basculer un produit pour **un** établissement sans toucher aux autres. |
| FR-31 | Actions de masse : désactiver / réactiver une sélection, ou toute une catégorie, pour un établissement. |
| FR-32 | **Défaut = tout accessible** : aucune ligne en base ⇒ produit actif partout ; seules les désactivations sont stockées (Q-10). |
| FR-33 | Un produit désactivé pour l'établissement actif disparaît des listes de vente/PoS **de cet établissement** et reste visible dans l'administration avec son état. |
| FR-34 | L'écran distingue une désactivation **locale** d'un produit inactif au niveau socle (statut global). |

### 3.2 Matrice de droits

| Action | Superutilisateur | Admin groupe (`agency:admin_all`) | Admin établissement | Auditeur groupe (`agency:view_all`) |
|---|:--:|:--:|:--:|:--:|
| Ouvrir la console (`admin:view`) | ✔ | ✔ | ✔ (son site) | ✔ |
| Voir tous les établissements | ✔ | ✔ | ✖ (le sien) | ✔ (lecture) |
| Créer / modifier un compte | ✔ | ✔ (son entreprise) | ✖ | ✖ |
| Suspendre / révoquer | ✔ | ✔ sauf `admin`/superutilisateur | ✖ | ✖ |
| Attribuer le rôle `admin` ou `is_superuser` | ✔ | ✖ | ✖ | ✖ |
| Créer / modifier un rôle personnalisé | ✔ | ✔ | ✖ | ✖ |
| Dupliquer un rôle système | ✔ | ✔ | ✖ | ✖ |
| Créer / modifier un établissement | ✔ | ✔ | son site (identité seulement) | ✖ |
| Archiver un établissement | ✔ | ✔ | ✖ | ✖ |
| Nommer un admin groupe | ✔ | ✖ | ✖ | ✖ |
| Basculer un produit pour un site | ✔ | ✔ | son site | ✖ |
| Lire le journal d'audit d'administration | ✔ | ✔ | son site | ✔ |

### 3.3 Hors périmètre (cette itération)

- Second annuaire d'identités, SSO externe (OIDC/SAML), MFA applicative (évaluée en Q-03).
- Facturation / abonnement des entreprises (SaaS).
- Édition des paramètres métier de l'ERP (séquences, TVA, communications, comptabilité) : ils restent dans l'ERP.
- Refonte des modules Paie / Comptabilité.
- Application mobile.
- Édition des rôles **système** sur place (verrou conservé, cf. Q-09).

---

## 4. Architecture cible

### 4.1 Principe d'isolation

Trois périmètres, jamais mélangés :

| Périmètre | Rôle | Exposition |
|---|---|---|
| `backend/` (FastAPI) | **une seule API**, une seule base — source de vérité des droits | interne (nginx) |
| `frontend/` (Next.js) | ERP métier : caisse, ventes, stock, comptabilité | `erp.<domaine>` |
| `admin-frontend/` (**nouveau**) | console d'administration | `localhost:3100` / `admin.<domaine>` |

L'isolation est **architecturale** (application et vhost séparés) **et**
**applicative** (aucune route d'administration n'est appelable sans
`admin:view`, quel que soit le frontend appelant). Un frontend séparé n'est pas
une mesure de sécurité à lui seul : c'est une mesure d'hygiène (bundle, cache,
domaine, CSP, journaux) doublée d'un contrôle serveur.

### 4.2 Développement local

```
┌──────────────────────────┐   ┌──────────────────────────┐
│ ERP métier               │   │ Console d'administration │
│ localhost:3000           │   │ localhost:3100           │
│ frontend/                │   │ admin-frontend/          │
└───────────┬──────────────┘   └───────────┬──────────────┘
            │  axios + JWT                 │  axios + JWT
            └──────────────┬───────────────┘
                           ▼
                ┌──────────────────────┐
                │ API FastAPI          │
                │ localhost:8000/api/v1│
                └──────────┬───────────┘
                           ▼
             ┌──────────────────────────┐
             │ PostgreSQL / SQLite dev  │
             └──────────────────────────┘
```

- `.env.local` (admin) : `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`.
- `CORS_ORIGINS` du backend : `http://localhost:3000,http://127.0.0.1:3000,http://localhost:3100,http://127.0.0.1:3100`.
- Nouveau script racine `Lancer-Admin.bat` (calqué sur `Lancer-ERP.bat`) qui démarre
  l'API si besoin puis `npm run dev` dans `admin-frontend/`.
- `README.md` : section « Deux frontends » (rappel des ports).

### 4.3 Production (VPS HestiaCP)

```
Internet
   │
   ├── https://erp.<domaine>        (Hestia nginx, TLS LE)
   │      └── proxy → 127.0.0.1:8090  → erp-nginx → frontend:3000 + backend:8000
   │
   └── https://admin.<domaine>      (Hestia nginx, TLS LE, second vhost)
          └── proxy → 127.0.0.1:8091  → admin-nginx → admin-frontend:3000
                                                     └── /api/ → backend:8000
```

| Élément | Détail |
|---|---|
| Services ajoutés | `admin-frontend` (build `./admin-frontend`) + `admin-nginx` (port local `8091`) |
| Réseau | même `erp-net` : l'admin-nginx joint `backend:8000` sans exposition publique |
| TLS | Let's Encrypt via Hestia sur le second vhost (`admin.<domaine>`) — même méthode que `erp.<domaine>` |
| En-têtes | `X-Robots-Tag: noindex, nofollow, noarchive` sur tout le vhost, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` |
| Journalisation | `access.log` séparé par vhost (traçabilité propre à l'administration) |
| `CORS_ORIGINS` | `https://erp.<domaine>,https://admin.<domaine>` — jamais `*` |

> **Alternative écartée** : réutiliser le nginx existant avec deux blocs
> `server_name`. Moins de conteneurs, mais les deux vhosts partagent la même
> configuration et le même journal ; l'isolation demandée serait cosmétique.

### 4.4 Arborescence du nouveau projet

```
admin-frontend/
├── package.json              # mêmes versions que frontend/ (Next 15, React 19, RQ 5, zod)
├── next.config.mjs           # aucune redirection métier, strict mode
├── tailwind.config.js        # mêmes jetons que l'ERP + 2 couleurs propres (console)
├── tsconfig.json
├── jest.config.js
├── .env.local / .env.example
├── public/
│   ├── admin-logo.svg        # verrou « PrimeMat · Console » (§7.2)
│   └── admin-symbol.svg
└── src/
    ├── app/
    │   ├── layout.tsx        # <html lang="fr">, ThemeProvider, Providers
    │   ├── globals.css       # jetons repris de l'ERP (copie assumée)
    │   ├── page.tsx          # redirige vers /console (accueil)
    │   ├── (auth)/login/page.tsx
    │   ├── (auth)/select-agency/page.tsx
    │   └── console/
    │       ├── layout.tsx    # coquille : barre latérale + en-tête + fil d'Ariane
    │       ├── page.tsx      # D1 accueil / KPI
    │       ├── utilisateurs/ page.tsx, [id]/page.tsx
    │       ├── roles/        page.tsx, [id]/page.tsx, new/page.tsx
    │       ├── etablissements/ page.tsx, [id]/page.tsx
    │       ├── catalogue/    page.tsx
    │       └── audit/        page.tsx
    ├── components/
    │   ├── ui/               # copie ciblée des composants nécessaires
    │   ├── layout/           # sidebar console, header, switch d'établissement
    │   ├── console/          # kpi-tile, attention-row, activity-feed
    │   ├── users/ roles/ agencies/ catalogue/
    ├── hooks/                # useAuth, useAdminOverview, useUsersAdmin, useRolesAdmin…
    └── lib/
        ├── api/client.ts     # copie de frontend/src/lib/api/client.ts (intercepteurs JWT)
        ├── auth/auth.ts      # stockage des jetons (localStorage, clés propres)
        ├── permissions.ts    # matrice module→permissions, libellés, regroupement
        ├── format.ts         # Intl.NumberFormat / DateTimeFormat (jamais de format en dur)
        └── *-form.ts         # logique pure testée (comme lib/product-form.ts côté ERP)
```

**Décision de simplicité** : pas de monorepo ni de package partagé (`packages/ui`).
Le dépôt n'utilise pas de workspaces ; convertir les deux frontends en workspaces
toucherait `package-lock.json`, la CI et les Dockerfiles. On **copie** les
~10 composants réellement nécessaires et les 2 fichiers `lib/api` + `lib/auth`,
avec un en-tête de fichier indiquant l'origine (`// copie de frontend/src/...`).
Un facteur de duplication assumé et borné vaut mieux qu'un refactor transverse
non demandé.

### 4.5 Session, jetons et garde d'accès

| Point | Décision |
|---|---|
| Origine | L'admin est une **origine distincte** ⇒ `localStorage` séparé : un utilisateur connecté à l'ERP doit se reconnecter sur la console (comportement voulu, Q-13) |
| Clés | `admin.accessToken`, `admin.refreshToken` (préfixées pour éviter tout partage accidentel) |
| Rafraîchissement | même mécanisme que l'ERP (`POST /core/auth/refresh`), file d'attente incluse |
| Établissement en attente | `requires_agency_selection` ⇒ `/select-agency` (réutilise le parcours déjà spécifié, `docs/multitenant/03-AFD.md` E-02) |
| Garde d'entrée | `useRequireAdmin()` : sans `admin:view` et sans `is_superuser` ⇒ déconnexion + `/login` |
| Double contrôle | le frontend masque, **le serveur refuse** (`require_permission("admin","view")`) |
| Inactivité | verrou après 20 min sans requête (écran de reprise par mot de passe) — proposé, cf. Q-04 |
| Déconnexion | `POST /core/auth/logout` puis purge des deux clés ; jamais de redirection vers l'ERP |

### 4.6 Stack du nouveau frontend

Identique à l'existant pour ne pas introduire de second écosystème :
Next.js 15.1 (App Router), React 19, TypeScript, TanStack Query 5, Axios, Zod 3 +
React Hook Form, Tailwind 3.4, `lucide-react`, `recharts` (uniquement pour les
sparklines de l'accueil), Jest (logique pure). Aucune nouvelle dépendance
externe n'est ajoutée sans nécessité démontrée.

---

## 5. Modèle de données

### 5.1 Nouvelle table `product_agencies`

Activation d'un produit par établissement. **Le défaut est l'activation** : on
ne stocke que les exceptions, ce qui rend la fonctionnalité gratuite sur une
base existante (aucun backfill) et sans risque d'oubli.

| Colonne | Type | Rôle |
|---|---|---|
| `id` | int PK | — |
| `company_id` | int FK `companies` CASCADE, index | isolation tenant (héritée de `TenantMixin`) |
| `agency_id` | int FK `agencies` CASCADE, index | établissement concerné |
| `product_id` | int FK `products` CASCADE, index | produit concerné |
| `is_active` | bool NOT NULL default `true` | `false` = **désactivé** pour cet établissement |
| `created_at`, `updated_at` | datetime | audit |

Contraintes :

- `UNIQUE (agency_id, product_id)` — une seule ligne par couple ;
- index `(company_id, agency_id)` pour l'écran de liste ;
- **pas** de `AgencyMixin` : cette table est explicitement interrogée par
  `agency_id` (elle décrit un couple), elle ne doit pas être filtrée par le
  listener global.

Règles :

| Règle | Formulation |
|---|---|
| R-40 | Absence de ligne ⇒ produit **actif** pour l'établissement. |
| R-41 | `is_active = false` ⇒ produit **invisible** dans les listes de vente, PoS, devis et commandes de cet établissement. |
| R-42 | Désactiver est **local** : les autres établissements ne changent pas. |
| R-43 | Le statut global du produit (`status`, `is_shared`) reste au socle et prime : un produit brouillon n'est jamais vendable, même activé. |
| R-44 | Un produit nouvellement créé n'a aucune ligne ⇒ actif partout, conformément au besoin exprimé. |

**Point technique important.** Ce filtre **ne passe pas** par le listener ORM
`do_orm_execute` : il faudrait y ajouter une jointure par requête, ce qui
alourdirait *toutes* les requêtes pour un cas minoritaire. Il est appliqué
explicitement dans les services de catalogue/ventes qui listent des produits
vendables, sous la forme d'un `NOT EXISTS` sur `product_agencies`
(`agency_id = :ctx AND product_id = p.id AND is_active = false`). Un test
d'isolation (T-9.3) garantit qu'aucun chemin de vente n'oublie le filtre.

### 5.2 Ajouts sur `agencies`

| Colonne | Type | Rôle |
|---|---|---|
| `is_archived` | bool NOT NULL default `false` | archivage logique (Q-05) |
| `archived_at` | datetime NULL | date d'archivage, affichée dans la liste |

Un établissement archivé : invisible à la sélection, conservé pour l'historique
des pièces, restaurable par un superutilisateur.

### 5.3 Ajouts sur `users`

Aucune colonne nouvelle n'est nécessaire pour révoquer : `token_version` existe
déjà (écart #5, il suffit de l'incrémenter). Deux colonnes proposées :

| Colonne | Type | Rôle |
|---|---|---|
| `last_login_at` | datetime NULL | colonne « dernière connexion » de la liste des comptes (aujourd'hui absente) |
| `must_change_password` | bool default `false` | mot de passe initial régénéré par l'administrateur ⇒ changement forcé à la prochaine connexion (Q-14) |

### 5.4 Permissions et rôles

Ajouts à `SYSTEM_PERMISSIONS` (`core/services/seed_service.py`) :

| Ressource | Actions | Usage |
|---|---|---|
| `admin` | `view` | **entrée de la console** (nouvelle) |
| `branding` | `view`, `edit` | identité de la console (logo, libellé) — optionnel, cf. Q-11 |

Les actions produit × établissement réutilisent `product:view` / `product:edit`
plutôt que d'inventer une ressource : un administrateur qui gère le catalogue
gère aussi sa disponibilité locale (Q-09).

Nouveau rôle système proposé : **`platform_admin`** — `admin:view` +
`user:*` + `role:*` + `agency:*` + `product:*` + `audit_log:view`, **sans**
`is_superuser` (donc soumis aux filtres d'entreprise). Il couvre le cas « un
administrateur de la console qui n'est pas le superutilisateur du déploiement ».

### 5.5 Migrations

| Migration | Contenu | Réversible |
|---|---|---|
| `2026-12-05_1000_admin_console_20261205` | `agencies.is_archived`, `agencies.archived_at`, `users.last_login_at`, `users.must_change_password`, permissions `admin:view`, `branding:*`, rôle `platform_admin` | `downgrade` : colonnes supprimées, permissions/rôles laissés (add-only, comme `sync_system_permissions`) |
| `2026-12-05_1100_product_agencies_20261205` | table `product_agencies` + contraintes + index | `downgrade` : `DROP TABLE` |

Contraintes de migration déjà connues du dépôt :

- colonnes **nullable** ou avec `server_default` ⇒ pas de réécriture de table ;
- sur **SQLite** (poste de dev), `ALTER TABLE` n'ajoute pas de clé étrangère :
  la migration crée la table complète avec FK (création, pas altération), donc
  le problème ne se pose pas ici ;
- `init_db()` (tests) construit depuis les modèles : aucune donnée de test à
  maintenir ;
- **aucun backfill** n'est requis (défaut = tout activé, tout actif).

---

## 6. Contrats d'API

### 6.1 Corrections à l'existant (indispensables)

| # | Endpoint | Problème | Correction |
|---|---|---|---|
| C-1 | `GET /core/roles/permissions` | capturé par `/{role_id}` (`role_id: int`) ⇒ `422` | déclarer la route **avant** `/{role_id}` (ou déplacer le catalogue sous `/core/permissions`) |
| C-2 | `PUT /core/roles/{id}` | `permission_ids` ignoré | remplacer les `RolePermission` en transaction quand le champ est fourni ; conserver le refus `400` sur `is_system` |
| C-3 | `GET /core/users` | pas de recherche/filtre/tri ; `total` = `len(all())` | paramètres `q`, `agency_id`, `role_id`, `is_active`, `sort`, `limit` ; `total` par `SELECT COUNT(*)` |
| C-4 | `DELETE /core/users/{id}` | suppression physique, y compris avec historique | `409 user_has_history` si pièces/audit ; sinon suppression autorisée |
| C-5 | `PUT /core/users/{id}` | désactivation sans coupure de session | incrémenter `token_version` si `is_active` passe à `false` ou si `password` change |

### 6.2 Nouveaux endpoints

| ID | Méthode et route | Permission | Usage |
|---|---|---|---|
| A-1 | `GET /core/admin/overview` | `admin:view` | KPI de l'accueil + anomalies (`users_without_role`, `agencies_without_user`, `products_disabled_anywhere`) + comparaison période précédente |
| A-2 | `GET /core/admin/activity?limit=20` | `admin:view` | dernières actions d'administration (lecture `audit_log`) |
| A-3 | `PUT /core/users/{id}/roles` | `user:edit` | affectation atomique `{role_ids: []}` ; `403` si cible `admin`/superutilisateur et appelant non superutilisateur |
| A-4 | `PUT /core/users/{id}/agencies` | `user:edit` | affectation atomique `{agency_ids: [], default_agency_id}` ; écrit `user_agencies` + `users.agency_id` |
| A-5 | `POST /core/users/{id}/revoke` | `user:edit` | `is_active = false` + `token_version += 1` ⇒ réponse `{revoked_at, token_version}` |
| A-6 | `POST /core/users/{id}/reactivate` | `user:edit` | `is_active = true` (ne touche pas `token_version`) |
| A-7 | `POST /core/users/{id}/reset-password` | `user:edit` | `{password}` ⇒ rehash + `token_version += 1` + `must_change_password = true` |
| A-8 | `POST /core/roles/{id}/duplicate` | `role:create` | `{name, code}` ⇒ copie des permissions, `is_system = false` |
| A-9 | `GET /core/roles/{id}/usage` | `role:view` | nombre de comptes porteurs (blocage de suppression) |
| A-10 | `DELETE /core/agencies/{id}` | `agency:admin_all` | archivage logique ; `409 agency_has_documents` si pièces rattachées |
| A-11 | `POST /core/agencies/{id}/restore` | superutilisateur | désarchivage |
| A-12 | `GET /core/agencies/{id}/product-availability?q=&status=&limit=` | `product:view` | liste paginée produit × état pour l'établissement |
| A-13 | `PUT /core/agencies/{id}/product-availability` | `product:edit` | mise à jour par lot : `{items: [{product_id, is_active}]}` — idempotent |
| A-14 | `POST /core/agencies/{id}/product-availability/bulk` | `product:edit` | `{category_id?, product_ids?, is_active}` ⇒ application de masse |

### 6.3 Règles communes

| Règle | Détail |
|---|---|
| Permission d'entrée | toute route `/core/admin/*` exige `admin:view` **en plus** de sa permission métier |
| Portée | les services existants (`AgencyService`) bornent déjà l'entreprise et l'établissement ; les nouveaux services réutilisent cette logique, jamais un filtre client |
| Idempotence | A-5, A-6, A-13 sont idempotents (rejouables sans effet de bord) |
| Erreurs | format déjà utilisé : `detail = {code, message}` (`agency_not_found`, `agency_code_exists`, `agency_admin_required`) — on ajoute `user_has_history`, `role_in_use`, `agency_has_documents`, `admin_forbidden` |
| Audit | chaque écriture d'administration produit une entrée `audit_log` : `action` = `user.revoke`, `user.role_change`, `user.agency_change`, `agency.archive`, `product.availability_change`, `role.duplicate`… avec `old_values` / `new_values` |
| Pagination | `{items, total, skip, limit, has_more}` — le schéma `PaginatedResponse` existe déjà (`schemas/common.py`) |
| Interdits | aucune route ne renvoie `password_hash` (déjà garanti par `UserRead`) ; aucun jeton d'un autre utilisateur n'est jamais exposé |

---

## 7. Conception de l'interface

### 7.1 La question de chaque écran

Une console d'administration ne répond pas à « comment va l'entreprise ? » mais à
**« les accès sont-ils justes, et qu'est-ce qui est mal réglé ? »**. Cette phrase
commande toutes les décisions qui suivent : elle interdit les graphiques
décoratifs, les tuiles vides et les phrases d'ambiance.

| Écran | Question à 3 secondes | Chiffres clés | Action immédiate |
|---|---|---|---|
| Accueil | « Est-ce que quelque chose est mal réglé ? » | comptes actifs, comptes sans rôle, sites actifs, produits désactivés | ouvrir la liste filtrée correspondante |
| Utilisateurs | « Qui a accès, et à quoi ? » | total, actifs, suspendus, sans rôle | révoquer, réattribuer un rôle |
| Rôles | « Qu'ouvre ce rôle ? » | nb de permissions, nb de porteurs | dupliquer, ajuster la matrice |
| Établissements | « Quels sites tournent ? » | actifs, archivés, sans utilisateur | archiver, affecter |
| Catalogue × site | « Que peut vendre ce site ? » | produits actifs, désactivés, catégories | basculer, appliquer en masse |

### 7.2 Identité de la console (distincte de l'ERP)

Le backoffice doit être **reconnaissable en une seconde** : on ne doit jamais
hésiter entre « je suis dans la caisse » et « je suis en train de changer les
droits de quelqu'un ».

| Élément | ERP métier | Console d'administration |
|---|---|---|
| Accent | violet `#6852D6` | **vert** `#21876B` (couleur secondaire déjà présente dans la charte, non utilisée par le logo) |
| Encre | `#25263D` | idem (continuité de marque) |
| Verrou | `primemat-logo-horizontal.svg` | **`admin-logo.svg`** : symbole M à deux ondes + « PrimeMat » + filet vertical + « Console » |
| Icône / favicon | `primemat-symbol.svg` | même symbole, **squircle vert**, ondes en blanc |
| Voile de page | `bg-canvas` | idem, mais liseré supérieur de 2 px vert (signature discrète, un seul élément coloré) |

Règles de construction du verrou (skill logo-design) : géométrie reprise du
symbole existant (aucune retouche du M), « PrimeMat » en Montserrat Bold
converti en contours, « Console » en Montserrat Medium à la même hauteur d'x,
interlettrage **normal** (pas de capitales espacées : c'est un des marqueurs
« slop » listés en §7.8). Zone de respiration = hauteur du symbole / 3, taille
minimale 140 px de large, `admin-symbol.svg` seul en dessous de 24 px de haut.
Livraison : SVG sans police, sans raster, sans filtre, plus une version mono
encre pour l'impression.

### 7.3 Direction artistique

**Chrome calme, une seule richesse.** La couleur et le soin vont dans **une**
matrice de permissions lisible et dans les chiffres ; jamais dans les fonds, les
boutons ou les bordures.

| Aspect | Décision |
|---|---|
| Typographie | titres de page et valeurs de KPI en **Source Serif 4** (registre officiel, chiffres tabulaires) ; interface et tableaux en **Open Sans** (déjà chargée par l'ERP, continuité visuelle). Aucune police « par défaut » ajoutée sans raison |
| Couleur | une échelle de neutres teintée verte, un accent vert unique, rouge **réservé** à l'irréversible (révocation, archivage), ambre pour l'attention (compte sans rôle). Jamais de dégradé, de halo ni d'ombre colorée |
| Densité | base 13 px (jeton `body` de l'ERP), en-têtes de tableau 10 px (`micro`), valeurs de KPI 28–32 px, pas de 4 px partout |
| Rayons | `card` 10 px / `control` 7 px / `chip` 5 px — jetons existants, aucune valeur improvisée |
| Mouvement | `transform` et `opacity` uniquement, une seule courbe, `prefers-reduced-motion` respecté, **aucune** animation en boucle |
| Fond | `bg-canvas` uni + bordures 1 px (`--line`). Pas de grain, pas de « mesh gradient », pas de blob |
| Mode sombre | jetons `globals.css` repris : tout écran doit être vérifié dans les deux thèmes |

### 7.4 Disposition

- Coquille : barre latérale **fixe 232 px** (5 entrées + pied « Se déconnecter »),
  en-tête 56 px avec fil d'Ariane, sélecteur d'établissement et menu de compte.
- Accueil : bandeau de KPI (2 colonnes sur mobile, 3 sur tablette, 5 à partir de
  `lg`), puis « À traiter » (2 à 3 cartes maximum), puis activité récente. **Tout
  tient au-dessus de la ligne de flottaison en 1440 × 900.**
- Listes : pleine largeur (jamais une colonne de 900 px flottant dans du blanc) ;
  barre d'outils en pilules (recherche, filtres, tri) au-dessus du tableau.
- Formulaires et fiches : colonne centrée, **max 1180 px**.
- Règle « pas de trous » : deux cartes d'une même rangée portent une quantité de
  contenu comparable (≤ 8 lignes) ; une carte à moitié vide est fusionnée avec
  sa voisine, jamais étirée.

### 7.5 Écrans

| Écran | Zones | Actions | États obligatoires |
|---|---|---|---|
| `/login` | carte unique, 380 px, verrou console, champs e-mail / mot de passe / code entreprise (replié) | connexion, lien « retour à l'ERP » | envoi, erreur d'identifiants, compte suspendu, mot de passe expiré |
| `/select-agency` | cartes d'établissement (nom, code court, ville, badge Siège) | sélection, déconnexion | chargement, liste vide, erreur |
| `/console` | KPI ×5, « À traiter », activité récente | filtres de période, saut vers une liste | chargement (squelettes), aucune donnée, erreur partielle |
| `/console/utilisateurs` | barre d'outils, tableau (nom, e-mail, établissement, rôles, statut, dernière connexion) | filtrer, ouvrir, créer, révoquer (menu contextuel) | vide, aucun résultat de recherche, erreur |
| `/console/utilisateurs/[id]` | en-tête d'identité, onglets *Rôles* / *Établissements* / *Sessions*, panneau de révocation | enregistrer, révoquer, régénérer le mot de passe | brouillon modifié (garde de navigation), succès, conflit, interdit |
| `/console/roles` | tableau (nom, code, système, porteurs, permissions) | créer, dupliquer, supprimer | rôle système (lecture seule), rôle porté (suppression bloquée) |
| `/console/roles/[id]` | matrice **module × action** (la pièce maîtresse), résumé « X permissions sur Y » | cocher/décocher par ligne, tout cocher par module, enregistrer | prévisualisation, non enregistré, refus système |
| `/console/etablissements` | tableau (nom, code court, ville, siège, actif, comptes, produits off) | créer, modifier, désactiver, archiver | siège unique, code court déjà pris, archivage bloqué |
| `/console/etablissements/[id]` | identité, membres, disponibilité produit (raccourci) | affecter/retirer un membre, promouvoir (superutilisateur) | délégation refusée |
| `/console/catalogue` | sélecteur d'établissement + tableau produit (référence, nom, catégorie, état local) | basculer, sélection multiple, action de masse par catégorie | aucun produit, aucun résultat, désactivation partielle |
| `/console/audit` | tableau chronologique (date, acteur, action, cible, IP) | filtrer par action / acteur / période | vide, erreur |

### 7.6 États et microcopie

Chaque panneau est conçu dans **six** états : chargement, rafraîchissement
(données précédentes affichées en sourdine), erreur, vide, données très
nombreuses, données très rares.

| Situation | Message (français, voix active, sans point final sur les libellés courts) |
|---|---|
| Chargement | « Chargement des comptes… » (toujours suivi de `…`) |
| Vide initial | « Aucun compte. Créez le premier accès. » + bouton « Créer un compte » |
| Aucun résultat | « Aucun compte ne correspond à « … ». Effacez les filtres. » |
| Erreur réseau | « Serveur injoignable · Réessayer » |
| Interdit | « Votre profil n'a pas le droit de modifier ce compte. » |
| Révocation | « Révoquer l'accès de Awa Koné ? Ses sessions seront coupées immédiatement. » (confirmation explicite, jamais de suppression silencieuse) |
| Archivage | « Archiver l'établissement Yopougon ? Il n'apparaîtra plus à la connexion ; l'historique est conservé. » |
| Rôle porté | « Ce rôle est porté par 4 comptes. Retirez-le avant de le supprimer. » |
| Succès | toast `aria-live="polite"`, 1 ligne, sans emoji |

### 7.7 Conformité (web interface guidelines) — exigences de recette

| Thème | Règle appliquée |
|---|---|
| Clavier | tout est atteignable ; `:focus-visible` visible sur **tous** les contrôles ; jamais `outline: none` sans remplacement |
| Sémantique | `<button>` pour agir, `<Link>` pour naviguer ; tableau HTML réel (`<table>` avec `<th scope>`) ; un seul `<h1>` par page |
| Libellés | chaque champ a un `<label>` lié ; chaque bouton-icône a `aria-label` ; icônes décoratives `aria-hidden` |
| Formulaires | `autocomplete` renseigné (`email`, `current-password`, `new-password`), `type` correct, `spellCheck={false}` sur l'e-mail, erreur en ligne + focus sur le premier champ en erreur, `beforeunload` si brouillon |
| Chiffres | `font-variant-numeric: tabular-nums` sur les colonnes, `Intl.NumberFormat` / `Intl.DateTimeFormat`, jamais de format en dur |
| URL | filtres, onglet actif et pagination dans les paramètres d'URL (partage et retour arrière fiables) |
| Danger | action irréversible ⇒ modale de confirmation nommant la cible |
| Contenu long | `truncate` / `line-clamp` + `min-w-0` sur les enfants flex ; jamais de débordement horizontal |
| Mouvement | `prefers-reduced-motion` respecté ; aucune transition sur `all` |
| Thème | `color-scheme` correct, `<meta name="theme-color">` aligné sur le fond |

### 7.8 Charte anti-« slop » (interdictions explicites)

Ces marqueurs disqualifient une livraison, même si le reste est correct :

- dégradés de couleur, texte en dégradé, halos, ombres colorées, « blobs » ;
- emoji dans l'interface (y compris « Nouveau ✨ ») et points qui clignotent ;
- libellés en capitales espacées, italique décoratif, interlettrage négatif sur du petit texte ;
- plus d'un jeu d'icônes, plus d'une taille d'icône, plus d'un trait ;
- chiffres non alignés, formats de date ou de nombre divergents d'un écran à l'autre ;
- une carte qui n'a pas de contenu propre (remplissage), une rangée à moitié vide ;
- animations en boucle ou rebondissantes ;
- une phrase d'explication sous un chiffre (l'explication va en infobulle) ;
- **test de substitution** : si l'on remplace « PrimeMat » par un autre nom et que
  l'écran reste crédible tel quel, la direction est trop tiède — on resserre la
  copie, la matrice et le verrou.

---

## 8. Phases de réalisation

Chaque phase est **livrable et testable seule**. Aucune phase ne casse l'ERP
existant : les corrections de l'API sont rétro-compatibles (paramètres
optionnels, réponses additives).

### Phase 0 — Cadrage (0,5 j) — *bloquante*

| # | Tâche | Livrable |
|---|---|---|
| T-0.1 | Répondre aux questions Q-01 → Q-15 | §12 renseigné, statut « arbitré » |
| T-0.2 | Figer le nom de domaine et la cible d'hébergement | ligne ajoutée au `DEPLOIEMENT_VPS.md` |

**Sortie** : accord écrit sur le périmètre, le domaine, la politique d'accès.

### Phase 1 — Fondations backend (1,5 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-1.1 | Permissions `admin:view` + `branding:*`, rôle `platform_admin` | `core/services/seed_service.py` |
| T-1.2 | Migration colonnes (`is_archived`, `last_login_at`, `must_change_password`) + permissions | `alembic/versions/2026-12-05_1000_admin_console_20261205.py` |
| T-1.3 | Dépendance d'entrée `require_admin_console` | `core/dependencies/permissions.py` |
| T-1.4 | Routeur `/core/admin` (overview + activity) | `core/api/admin.py`, `core/api/__init__.py` |
| T-1.5 | Service de journalisation d'administration (écriture `audit_log`) | `core/services/audit_service.py` (étendu) |
| T-1.6 | `last_login_at` renseigné à la connexion | `core/services/auth_service.py` |

**DoD atteint** : `ruff check app` vert ; `pytest` 179/180 (l'unique échec,
`test_account_charts_registry_covers_both_templates`, est **antérieur** à cette
livraison et porte sur les natures de trésorerie) ; suite dédiée
`test_admin_console.py` : **36/36** vérifications ; migration appliquée,
annulée et réappliquée sur une copie de la base de développement.

| Fichier | Nature |
|---|---|
| `core/services/seed_service.py` | `admin:view`, `branding:*`, rôle `platform_admin` |
| `alembic/versions/2026-12-05_1000_admin_console_20261205.py` | `agencies.is_archived` / `archived_at`, `users.last_login_at` / `must_change_password` |
| `core/dependencies/permissions.py` | `require_admin_console` (garde d'entrée) |
| `core/schemas/admin.py` | `AdminOverview`, `AdminActivityItem`, anomalies |
| `core/services/admin_overview_service.py` | agrégats en une requête par bloc, périmètre explicite |
| `core/api/admin.py` | `GET /core/admin/overview`, `GET /core/admin/activity` |
| `core/models/company.py`, `core/models/user.py` | colonnes ajoutées |
| `core/services/auth_service.py`, `core/api/auth.py` | `last_login_at` à la connexion |
| `test_admin_console.py`, `tests/test_admin_console.py` | suite autonome + harnais pytest |

### Phase 2 — Squelette du frontend séparé (1,5 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-2.1 | Création du projet Next 15 (config, TS, Tailwind, Jest) | `admin-frontend/*` |
| T-2.2 | Copie des jetons (`globals.css`, `tailwind.config.js`) + polices | idem |
| T-2.3 | `lib/api/client.ts`, `lib/auth/auth.ts` (clés `admin.*`) | idem |
| T-2.4 | Coquille `/console` (barre latérale, en-tête, fil d'Ariane) | `app/console/layout.tsx`, `components/layout/*` |
| T-2.5 | `/login` + `/select-agency` + garde `useRequireAdmin` | `app/(auth)/*`, `hooks/useAuth.ts` |
| T-2.6 | Verrou `admin-logo.svg` + `admin-symbol.svg` + favicon | `public/` |
| T-2.7 | `Lancer-Admin.bat`, `docker-compose` (profil local), `CORS_ORIGINS` | racine, `backend/.env.example` |
| T-2.8 | Job CI `admin-frontend` (lint, tsc, jest) | `.github/workflows/ci.yml` |

**DoD atteint** : `npm run dev` sert la console sur `:3100` ; `npm run type-check`,
`npm run lint`, `npm test` (49 tests) et **`npm run build`** verts ; l'ERP sur
`:3000` inchangé (type-check et Jest verts). Vérification d'exécution réelle :
`next start` sur `:3101` → `GET /login` `200` avec `X-Robots-Tag: noindex` et
`X-Frame-Options: DENY`, `GET /console` `200`.

| Fichier / dossier | Nature |
|---|---|
| `admin-frontend/` (config, 13 routes générées) | projet Next 15 autonome |
| `src/app/globals.css`, `tailwind.config.js` | jetons de l'ERP, **teinte primaire verte** (signature de la console) |
| `src/lib/api/client.ts`, `lib/auth/auth.ts` | client JWT, clés `admin.*`, `403 admin_console_forbidden` ⇒ session vidée |
| `src/lib/{format,idle,nav}.ts` + 3 suites Jest | logique pure testée (49 assertions) |
| `src/hooks/{useAuth,useAdmin}.ts` | connexion, choix d'établissement, garde `useRequireAdmin`, KPI |
| `src/components/layout/*` | verrou de marque, barre latérale, en-tête, **verrou d'inactivité 20 min** |
| `src/components/console/*` | tuile de KPI, « À traiter », journal, écran d'attente |
| `src/app/(auth)/*`, `src/app/console/*` | connexion, choix d'établissement, accueil, 5 sections |
| `public/admin-symbol.svg`, `src/app/icon.svg` | symbole de marque réutilisé, icône verte |
| `Lancer-Admin.bat`, `docker-compose.yml`, `nginx/admin.conf` | exploitation locale et vhost dédié `127.0.0.1:8091` |
| `.github/workflows/ci.yml` | job `admin-frontend` (lint, types, jest) |
| `frontend/src/lib/settings-config.ts` | **Q-05** : entrées *Utilisateurs* / *Établissements* conditionnées à `admin:view` |
| `backend/app/core/schemas/user.py` | `must_change_password` exposé par `UserRead` |

**Hors phase, livré en plus** : l'écran `/console/audit` affiche déjà le journal
réel (l'endpoint existait depuis la phase 1) — les filtres restent en phase 7.

### Phase 3 — Domaine utilisateurs (3 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-3.1 | `GET /core/users` : `q`, `agency_id`, `role_id`, `is_active`, `sort`, `COUNT(*)` | `core/api/users.py` |
| T-3.2 | `PUT /users/{id}/roles` (atomique, garde d'éligibilité) | `core/api/users.py`, `core/services/user_service.py` |
| T-3.3 | `PUT /users/{id}/agencies` (écrit `user_agencies` + `agency_id`) | idem |
| T-3.4 | `POST /users/{id}/revoke` + `reactivate` (**incrémente `token_version`**) | idem |
| T-3.5 | `POST /users/{id}/reset-password` (+ `must_change_password`) | idem, `core/security.py` |
| T-3.6 | `DELETE /users/{id}` : refus `409` si historique | idem |
| T-3.7 | Liste + recherche + filtres (URL) | `app/console/utilisateurs/page.tsx`, `hooks/useUsersAdmin.ts` |
| T-3.8 | Fiche compte : onglets Rôles / Établissements / Sessions | `app/console/utilisateurs/[id]/page.tsx` |
| T-3.9 | Formulaire de création + validation Zod | `components/users/user-form.tsx`, `lib/user-form.ts` (+ test) |

**DoD atteint** : suite dédiée `test_admin_users.py` **61/61** ; révocation vérifiée
de bout en bout (le jeton en cours renvoie `401`) ; liste filtrée en une requête
d'agrégation ; `pytest` complet vert ; `ruff` vert ; console : `type-check`,
`lint`, **70 tests** Jest et `build` (14 routes) verts.

| Fichier | Nature |
|---|---|
| `core/schemas/user.py` | `password` facultatif, `last_login_at`, `RoleBrief`, `UserAdminRead/Detail/Created`, charges utiles de rôles et d'établissements |
| `core/security.py` | `generate_password` (alphabet sans caractères ambigus) |
| `core/services/admin_user_service.py` | garde-fous, révocation avec `token_version`, affectations atomiques, suppression conditionnée, audit de chaque écriture |
| `core/api/users.py` | liste filtrée, `PUT /identity`, `PUT /roles`, `PUT /agencies`, `POST /revoke|reactivate|reset-password`, `DELETE` conditionné |
| `core/services/user_service.py` | **C-5** : un mot de passe changé ou une désactivation coupe les sessions |
| `core/schemas/company.py` | `AgencyRead.is_archived` (sélecteurs de la console) |
| `backend/test_admin_users.py` + `tests/test_admin_users.py` | suite autonome + harnais pytest |
| `admin-frontend/src/lib/users.ts` (+ test) | filtres d'URL, pagination, libellés — logique pure testée |
| `admin-frontend/src/hooks/useUsersAdmin.ts` | requêtes + mutations, invalidation liste/fiche/**indicateurs** |
| `admin-frontend/src/components/users/*` | tableau, filtres, sélecteurs de rôles et d'établissements, panneau d'accès, mot de passe généré |
| `admin-frontend/src/app/console/utilisateurs/*` | liste (URL), création, fiche à quatre onglets |

**Défaut trouvé par les tests et corrigé** : `expire_on_commit=False` (choix du
dépôt) laissait la session renvoyer les **anciennes** relations après une
écriture — un compte venait de recevoir deux rôles et l'API n'en renvoyait qu'un.
Correction : `populate_existing=True` au chargement (`AdminUserService.load`).
Sans le test « attribution de deux rôles », l'écran aurait affiché un état faux
après chaque enregistrement.

### Phase 4 — Domaine rôles (2,5 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-4.1 | C-1 : route `/permissions` avant `/{role_id}` | `core/api/roles.py` |
| T-4.2 | C-2 : `PUT /roles/{id}` écrit réellement `permission_ids` | idem |
| T-4.3 | `POST /roles/{id}/duplicate`, `GET /roles/{id}/usage` | idem |
| T-4.4 | Refus `409` de suppression d'un rôle porté | idem |
| T-4.5 | `lib/permissions.ts` : module → ressources → actions + libellés français (logique pure testée) | `admin-frontend/src/lib/permissions.ts` (+ test) |
| T-4.6 | Liste des rôles + badges système / porteurs | `app/console/roles/page.tsx` |
| T-4.7 | **Matrice module × action** + enregistrement | `app/console/roles/[id]/page.tsx`, `components/roles/permission-matrix.tsx` |
| T-4.8 | Prévisualisation « ce que ce rôle ouvre » | `components/roles/role-preview.tsx` |

**DoD atteint** : suite dédiée `test_admin_roles.py` **45/45** ; `pytest` complet
**181 passed** (seul l'échec préexistant de `test_account_charts`) ; `ruff` vert ;
console : `type-check`, `lint` (0 avertissement), **93 tests** Jest et `build`
(16 routes) verts.

| Fichier | Nature |
|---|---|
| `core/schemas/role.py` | `PermissionBrief`, `RoleSummary` (compteurs), `RoleDetail` (permissions réelles), `RoleDuplicate` |
| `core/services/role_service.py` | catalogue, liste avec compteurs agrégés, création/duplication/suppression gardées, remplacement transactionnel des permissions, audit |
| `core/api/roles.py` | **C-1** (catalogue déclaré avant `/{role_id}`), **C-2** (`permission_ids` appliqué), `POST /{id}/duplicate`, `409` rôle porté |
| `backend/test_admin_roles.py` + `tests/test_admin_roles.py` | suite autonome + harnais pytest |
| `admin-frontend/src/lib/permissions.ts` (+ test) | matrice module × action, libellés français, prévisualisation — 23 tests |
| `admin-frontend/src/hooks/useRolesAdmin.ts` | liste, catalogue, fiche, création, mise à jour, duplication, suppression |
| `admin-frontend/src/components/roles/*` | **matrice** (cases à trois états, colonne collante), prévisualisation « ce qui est ouvert / fermé » |
| `admin-frontend/src/app/console/roles/*` | liste (compteurs, duplication), création, fiche (système en lecture seule) |

**Deux écarts assumés par rapport au plan** :

- `GET /{id}/usage` n'a pas été ajouté : le nombre de porteurs figure déjà dans
  `RoleSummary.user_count`, servi par la liste et la fiche. Un endpoint de plus
  aurait dupliqué la même requête ;
- `POST /roles/permissions` est conservé mais corrigé : il utilisait
  `company_id = 1` en dur et acceptait les doublons. Il renvoie désormais `409`
  et écrit l'entreprise de l'appelant.

**Défaut trouvé par les tests** : `RoleDetail` recevait `permissions` deux fois
(une fois par `model_dump()`, une fois explicitement) → `TypeError` à chaque
lecture de fiche. Corrigé par `exclude={"permissions"}`.

### Phase 5 — Domaine établissements (2 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-5.1 | `DELETE /core/agencies/{id}` (archivage) + `409 agency_has_documents` | `core/api/agencies.py`, `core/services/agency_service.py` |
| T-5.2 | `POST /core/agencies/{id}/restore` (superutilisateur) | idem |
| T-5.3 | Exclusion des établissements archivés : sélection au login + listes | `core/services/auth_service.py`, `agency_service.py` |
| T-5.4 | Liste (compteurs comptes / produits désactivés) | `app/console/etablissements/page.tsx` |
| T-5.5 | Fiche : identité, membres, délégation groupe | `app/console/etablissements/[id]/page.tsx` |
| T-5.6 | Formulaire de création (code court obligatoire, validation `^[A-Za-z0-9]{3}$`) | `components/agencies/agency-form.tsx`, `lib/agencies.ts` (+ test) |

**DoD atteint** : création d'un site, affectation de comptes, archivage (il
disparaît de `/core/auth/agencies` mais reste dans la console), restauration, et
`409 agency_has_documents` sur un site porteur de pièces. Suite dédiée
`test_admin_agencies.py` **39/39** ; `pytest` des cinq suites admin/tenant
**5 passed** ; `ruff` vert ; console : `type-check`, `lint` (0 avertissement),
**109 tests** Jest et `build` (18 routes) verts. Vérifié aussi en direct sur
l'API réelle : `DELETE` du siège ⇒ `409 agency_archive_forbidden`, cycle
archivage → restauration sur un site secondaire, `user_count` servi par la liste.

| Fichier | Nature |
|---|---|
| `core/schemas/company.py` | `AgencyRead.archived_at`, `AgencyAdminRead` (`user_count`) |
| `core/services/agency_service.py` | `user_counts` (union + `count(distinct)`, une requête), `blocking_document`, `archive` (trois refus), `restore`, audit |
| `core/services/auth_service.py` | `allowed_agencies` exclut les archivés ; `resolve_agency_id` refuse aussi au superutilisateur |
| `core/api/agencies.py` | `DELETE /{id}`, `POST /{id}/restore`, liste/fiche `create`/`update` enrichies du compteur, `409 agency_archive_forbidden` |
| `backend/test_admin_agencies.py` + `tests/test_admin_agencies.py` | suite autonome (39 vérifications) + harnais pytest |
| `admin-frontend/src/lib/agencies.ts` (+ test) | validation du code court, refus d'archivage expliqués, tri (12 tests) |
| `admin-frontend/src/hooks/useAgenciesAdmin.ts` | liste, fiche, membres, comptes assignables, création, mise à jour, archivage, restauration, délégation |
| `admin-frontend/src/components/agencies/*` | formulaire (création + édition), tableau avec confirmation d'archivage, panneau des membres |
| `admin-frontend/src/app/console/etablissements/*` | liste, création, fiche (identité + membres + archivage) |

**Décisions prises pendant la phase** :

- **Détection des pièces par introspection**, pas par une liste écrite à la main :
  toute table portant `agency_id` est un document potentiel. Une liste figée
  serait fausse au premier module ajouté. Sont **exclues** les tables qui ne sont
  pas des pièces : `users`, `user_agencies` (des affectations se réaffectent),
  `partners`, `products` (surcharges locales du socle), `sequences` (un compteur),
  `settings` (des préférences). Une table absente du schéma est ignorée avec un
  avertissement plutôt que de faire échouer l'archivage.
- **`restore` est ouvert à `agency:admin_all`**, pas au seul superutilisateur
  comme l'annonçait le plan : restaurer est la symétrie exacte d'archiver, et
  c'est le même périmètre d'entreprise. Le superutilisateur reste le seul à
  pouvoir **déléguer** les rôles de portée groupe.
- **Le compteur « produits désactivés » est reporté en phase 6** : la table
  `product_agencies` n'existe pas encore (Q-07). Afficher zéro aurait été un
  mensonge ; la colonne n'apparaît pas tant que la donnée n'existe pas.

**Deux défauts trouvés en exécutant, pas en relisant** :

1. `resolve_agency_id` laissait un **superutilisateur entrer dans un site
   archivé** : le raccourci « superadmin ⇒ pas de vérification » court-circuitait
   la règle. La sélection est désormais refusée pour tout le monde ;
2. la console locale ne pouvait pas se connecter : les origines CORS par défaut
   ne contenaient que `:3000`, d'où un « Network Error » sur `:3100`. Les
   origines `localhost:3100` / `127.0.0.1:3100` ont rejoint les valeurs par
   défaut de développement (la production reste même-origine derrière nginx).


### Phase 6 — Catalogue par établissement (3 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-6.1 | Modèle `ProductAgency` + contraintes | `modules/catalogue/models/product_agency.py` |
| T-6.2 | Migration table | `alembic/versions/2026-12-05_1200_product_agencies_20261205.py` |
| T-6.3 | Service de disponibilité (lecture paginée, mise à jour unitaire et en masse) | `modules/catalogue/services/product_agency_service.py` |
| T-6.4 | Endpoints A-12 → A-14 | `modules/catalogue/api/product_availability.py` |
| T-6.5 | **Filtre `NOT EXISTS`** dans les listes vendables (catalogue, devis, commandes, PoS) | `catalogue/api/products.py`, `sales/services/{quote,order}_service.py` |
| T-6.6 | Écran catalogue × établissement (sélecteur, tableau, bascules, sélection) | `app/console/catalogue/page.tsx`, `components/catalogue/availability-table.tsx` |
| T-6.7 | Action de masse par catégorie avec confirmation et compte-rendu | `components/catalogue/bulk-bar.tsx` |

**DoD atteint** : 3 produits retirés pour Yopougon n'apparaissent plus dans le
catalogue du site (donc ni dans la grille du PoS ni dans les sélecteurs de vente),
restent proposés à Cocody, **aucune ligne n'est créée** pour les produits jamais
touchés (3 lignes pour 3 désactivations, vérifié en base), et une ligne de devis
forgée est refusée. Suite dédiée `test_product_agency.py` **42/42** ; `pytest`
complet **183 passed** (seul l'échec préexistant de `test_account_charts`) ;
`ruff` vert ; console : `type-check`, `lint` (0 avertissement), **120 tests**
Jest et `build` (18 routes) verts.

| Fichier | Nature |
|---|---|
| `modules/catalogue/models/product_agency.py` | table d'**exceptions** (`agency_id`, `product_id`, `is_active`), unique par couple, sans `AgencyMixin` |
| `core/tenant.py` | `ProductAgency` ajouté à `AGENCY_EXCLUDED_MODELS` : la table décrit un couple, elle ne doit pas être bornée par le contexte du jeton |
| `modules/catalogue/services/product_agency_service.py` | `not_disabled_by_agency` (NOT EXISTS), lecture paginée avec disponibilité effective, `apply` idempotent, `apply_bulk` (catégorie + descendance), compteurs, `assert_available` |
| `modules/catalogue/api/product_availability.py` | `GET/PUT /catalogue/agencies/{id}/products`, `POST …/bulk`, `GET /catalogue/agencies/availability` (compteurs) |
| `modules/catalogue/api/products.py` | filtre de visibilité dans la liste et le scan (`disabled: true` explicite) |
| `sales/services/{quote,order}_service.py` | garde de vente (`assert_available`) |
| `backend/test_product_agency.py` + `tests/test_product_agency.py` | suite autonome (42 vérifications) + harnais pytest |
| `admin-frontend/src/lib/availability.ts` (+ test) | `sellability()` à quatre états, libellés, messages de masse (13 tests) |
| `admin-frontend/src/hooks/useAvailability.ts` | page, résumé, catégories, bascule, masse |
| `admin-frontend/src/components/catalogue/*` | tableau (sélection, état réel, bascule), barre d'actions de masse avec confirmation |
| `admin-frontend/src/app/console/catalogue/page.tsx` | sélecteur de site, recherche, filtre, pagination, compteurs |

**Décisions prises pendant la phase** :

- **Chemins `/catalogue/agencies/...`** au lieu des `/core/agencies/...` du plan
  (A-12 → A-14) : le module catalogue dépend du Core, l'inverse n'est pas vrai.
  Mettre la disponibilité dans le Core aurait inversé la dépendance. Permissions
  inchangées (`product:view`, `product:edit`).
- **Réactiver supprime la ligne** : la table ne contient que des exceptions
  (R-40). Sans cela, elle doublerait le catalogue au fil des allers-retours.
- **Le scan dit pourquoi il échoue** : un produit retiré est « introuvable »
  (R-41) mais la réponse porte `disabled: true`, sinon le vendeur croit à une
  erreur de code-barres.
- **Le compteur « produits désactivés » est servi par le module catalogue**
  (`GET /catalogue/agencies/availability`) et affiché dans la liste des
  établissements. L'indicateur d'accueil correspondant (FR-02) et son intégration
  à « À traiter » (FR-04, plafonné à 3) sont regroupés avec la refonte des
  indicateurs en phase 7 : les chiffres existent déjà côté serveur, il reste à
  les placer sans casser la grille à six tuiles.

**Point technique vérifié** : le filtre de vente est un `NOT EXISTS` **explicite**
dans les services de catalogue et de ventes, pas une jointure ajoutée par le
listener ORM — ajouter cette jointure à *toutes* les requêtes pour un cas
minoritaire aurait alourdi l'ensemble. Le test d'isolation couvre les quatre
chemins : liste du catalogue, recherche, scan, ligne de devis/commande.


### Phase 7 — Accueil, indicateurs et journal (1,5 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Fichiers |
|---|---|---|
| T-7.1 | Service d'agrégation (compteurs + anomalies + comparaison période) | `core/services/admin_overview_service.py` |
| T-7.2 | Écran d'accueil (KPI, « À traiter », activité) | `app/console/page.tsx`, `components/console/*` |
| T-7.3 | Écran `/console/audit` (filtres, pagination) | `app/console/audit/page.tsx` |

**DoD atteint** : les huit indicateurs sont calculés par le serveur (aucune
addition côté navigateur), chacun porte sa base de comparaison (« sur N » ou
écart daté) et mène à sa liste filtrée ; aucun chiffre n'est affiché deux fois
avec deux valeurs (l'indicateur produits et le compteur de la liste des
établissements sortent du **même** `overview_counts`). Suite dédiée
`test_admin_audit.py` **32/32** ; `pytest` complet **184 passed** (seul l'échec
préexistant de `test_account_charts`) ; `ruff` vert ; console : `type-check`,
`lint` (0 avertissement), **133 tests** Jest et `build` (18 routes) verts.

| Fichier | Nature |
|---|---|
| `core/schemas/admin.py` | `AdminProducts`, `AdminAuditItem`, `AdminAuditPage`, `AdminAuditAction` ; `AdminOverview.products` |
| `core/services/admin_overview_service.py` | `overview(products=…)`, `_attention(…, products)` ordonné et plafonné à 3, `audit()` filtrable et paginé, `audit_actions()` |
| `core/api/admin.py` | composition de l'indicateur catalogue (le Core ne lit pas `product_agencies`), `GET /admin/audit`, `GET /admin/audit/actions` |
| `modules/catalogue/services/product_agency_service.py` | `overview_counts()`, **journalisation** des écritures (`product_availability.update` / `.bulk`) |
| `core/services/agency_service.py` | journalisation de `agency.create` / `update` / `members_add` / `members_remove` / `group_role` |
| `admin-frontend/src/lib/audit.ts` (+ test) | libellés d'actions, période (fin inclusive → borne exclusive), paramètres de filtre (13 tests) |
| `admin-frontend/src/hooks/useAdmin.ts` | `useAudit`, `useAuditActions` |
| `admin-frontend/src/app/console/audit/page.tsx` | filtres action / auteur / entité / période, tableau, pagination, total du filtre |
| `admin-frontend/src/app/console/page.tsx` | huit tuiles (4 × 2), dont « Établissements archivés » et « Produits retirés » |

**Décisions prises pendant la phase** :

- **L'indicateur catalogue est composé par l'API.** `core/api/admin.py`
  interroge le module catalogue puis passe la valeur au service Core, qui la met
  en forme et l'intègre à « À traiter ». Le Core n'importe donc pas une table qui
  ne lui appartient pas, et `products` reste `null` si le module est absent.
- **Huit tuiles plutôt que sept.** La grille passe de 6 (2×3) à 8 (2×4) : un
  septième indicateur seul sur sa ligne aurait cassé le rythme. L'occasion
  d'ajouter « Établissements archivés », qui manquait.
- **Le filtre des actions vient des données.** `/admin/audit/actions` renvoie les
  actions réellement présentes avec leur volume ; une liste écrite à la main
  proposerait des actions disparues et en oublierait de nouvelles.

**Défaut trouvé en écrivant les tests** : le journal ne traçait que les écritures
de comptes et de rôles. Créer ou modifier un établissement, affecter un compte à
un site ou déléguer un rôle groupe ne laissaient **aucune** trace — alors que ce
sont précisément les actions que la console doit rendre vérifiables. Cinq actions
ajoutées (`agency.create`, `agency.update`, `agency.members_add`,
`agency.members_remove`, `agency.group_role`), avec l'adresse IP quand la requête
est disponible.


### Phase 8 — Durcissement et qualité de conception (2 j) — ✅ **livrée (2026-12-04)**

| # | Tâche | Résultat |
|---|---|---|
| T-8.1 | Passe d'accessibilité | Lighthouse **96/100** (le seul audit non mesuré est `color-contrast`, remplacé par des mesures directes) ; contrastes portés au niveau **AA** ; barre latérale repliée munie d'`aria-label` |
| T-8.2 | QA 375 / 1024 / 1440 + mode sombre | **Débordements horizontaux supprimés** (3 causes distinctes) ; **thème sombre** ajouté et mesuré |
| T-8.3 | Passe « totaux connus » | **9/9** indicateurs identiques entre l'API et des comptes SQL indépendants |
| T-8.4 | Passe anti-slop | 0 dégradé, 0 emoji, 0 libellé en capitales espacées ; 1 jeton inexistant corrigé ; ombres conformes au jeton `pop` |
| T-8.5 | En-têtes, `noindex`, journal séparé | CSP + 3 en-têtes ajoutés, `admin.access.log` / `admin.error.log` séparés |
| T-8.6 | Documentation | `README.md`, `docs/admin-backoffice/README.md` à jour |
| T-8.7 | **Avis `next@15.1.3`** | **15.5.29** sur **les deux** frontends ; build et Jest vérifiés des deux côtés |

**Ce que la QA a réellement trouvé** — trois défauts qu'aucun test unitaire ne
pouvait voir :

1. **Débordement horizontal à 375 px.** Trois causes cumulées : la barre latérale
   gardait ses 232 px sur un écran de 375 (il ne restait que 143 px au contenu) ;
   une grille `lg:grid-cols-2` sans colonne de base laissait ses pistes se
   dimensionner en `min-content` ; et la légende `sr-only` d'un tableau large
   étendait la zone défilable du document — même rognée, parce que son bloc
   conteneur n'était pas établi. Corrigé par : barre repliée à **56 px** sous
   `lg` (icônes + `aria-label` + infobulles), `grid-cols-1` explicite, `relative`
   sur les six conteneurs de tableau, `break-words` sur le fil d'activité.
   Mesure : `scrollWidth - clientWidth` = **0** sur l'accueil, le catalogue et le
   journal à 375 px.
2. **Le vert de charte échouait au contraste AA.** Mesuré à 4,42:1 en texte sur
   blanc (seuil 4,5), et le texte secondaire tombait à 4,54 et 3,51. Les jetons
   ont été ajustés — vert à 31 % de luminosité, `--muted` 49 → 43 %, `--faint`
   56 → 47 % — en conservant la hiérarchie. Après : **5,59 / 4,89 / 4,90**.
3. **Un bouton n'avait aucun style.** Le lien « Nouvel établissement » utilisait
   `bg-brand`, `text-brand-ink` et `hover:bg-brand-strong` — trois classes qui
   **n'existent pas** dans le thème Tailwind : le bouton s'affichait comme un
   simple texte. Remplacé par `bg-primary` / `text-surface` / `bg-primary-hover`
   (le texte suit le thème : blanc sur vert foncé, sombre sur vert clair).

**Thème sombre** (T-8.2) : ajouté tel que l'annonçait le plan — piloté par
`prefers-color-scheme`, sans bascule applicative. Contrastes mesurés en mode
sombre : texte **16,1:1**, secondaire **8,3:1**, primaire **5,8:1**. Le vert y est
éclairci (46 % de luminosité) et le texte posé sur un aplat primaire passe au
sombre.

**Contrôle « totaux connus »** (T-8.3) : les neuf indicateurs de l'accueil ont été
comparés à des `COUNT()` SQL indépendants sur la base de développement —
comptes, comptes actifs, sans rôle, jamais connectés, établissements
(total/actifs/archivés), produits retirés et taille du catalogue. **Aucun écart**,
ce qui valide à la fois les agrégats et l'affichage.

**Mise à jour de sécurité** (T-8.7) : `next@15.1.3` → **15.5.29** (dernière 15.x) sur
`frontend/` **et** `admin-frontend/`, avec `eslint-config-next` aligné. Vérifié :
build des deux applications, **288** tests Jest côté ERP, **133** côté console,
`type-check` et `lint` verts.

Deux points à consigner :

- **Restitution du worker de build.** Avec 15.5, `experimental.webpackBuildWorker:
  true` fait échouer `next build` sur un poste Windows (`spawn UNKNOWN` pendant la
  génération des pages). Le worker est désactivé **dans les deux frontends** ; le
  build est identique, seulement un peu plus lent, et la CI Linux n'était pas
  concernée. Ne pas lancer `next build` pendant que `next dev` tourne (le dossier
  `.next` partagé provoque l'arrêt du worker de génération).
- **Avis résiduel assumé.** `npm audit` signale encore une vulnérabilité haute dans
  le `postcss` **embarqué par Next** : elle n'est corrigée qu'en Next 16, qui est
  une montée majeure. Elle est **de build**, non exposée au trafic (aucun
  `postcss` n'est chargé à l'exécution), et l'application ne compile aucun CSS
  fourni par un utilisateur. La montée en 16 se planifie séparément, avec les deux
  frontends ensemble.


### Phase 9 — Déploiement du sous-domaine (1,5 j) — ✅ **déployé en production (2026-12-05)**

> **Déployé sur le VPS** (`62.171.139.163`) : code, migrations, images et vhosts.
> La console est en ligne sur **https://admin.62.171.139.163.nip.io** — TLS
> valide, HTTPS forcé, HSTS, **11 contrôles verts**. Le sous-domaine demandé
> (`admin.vmi3772999.contaboserver.net`) est **créé et câblé**, mais sans
> certificat tant que l'enregistrement DNS `A` n'existe pas.

| # | Tâche | État |
|---|---|---|
| T-9.1 | `admin-frontend` + `admin-nginx` au `docker-compose.yml` | ✅ construits et démarrés |
| T-9.2 | `nginx/admin.conf` (port local `8091`) | ✅ corrigé (voir ci-dessous) |
| T-9.3 | Domaine `admin.<domaine>` + template proxy | ✅ 2 domaines Hestia, template `primemat-admin` → `8091` |
| T-9.4 | Certificat Let's Encrypt + renouvellement | ✅ sur le nip.io ; ⏳ sur le sous-domaine (DNS manquant) |
| T-9.5 | `CORS_ORIGINS` de production + vérifications | ✅ même origine ; `verify-admin-vhost.sh` 11/11 |
| T-9.6 | `DEPLOIEMENT_VPS.md` | ✅ §16 + §16.6 « ce que le premier déploiement a appris » |

**Le VPS était six phases en retard** : aucune route `/core/admin/*`, pas de
dossier `admin-frontend`, `alembic` sur `delivery_planning_20261202`. Déployer le
seul vhost aurait donné une console dont chaque écran répond `403` — d'où un
déploiement **complet** : sauvegarde (dump 145 Ko + `.env` + vhosts + compose),
envoi du code, construction des images, **deux migrations**, recréation des
conteneurs, vhosts, certificats. Les empreintes des `.env` sont identiques
avant/après : la configuration de production n'a pas été touchée.

**Trois défauts que seul le démarrage réel pouvait révéler** :

1. **`nginx/admin.conf` commençait par un docstring Python** (`"""`). Écrit en
   phase 2, jamais chargé : nginx refusait de démarrer (`unexpected """`) et le
   conteneur bouclait en `Restarting`. Converti en commentaires `#`.
2. **Le conteneur Next écoutait `3100`** : `npm run start` réutilisait le port de
   développement alors que le vhost proxifie vers `3000` — après réparation de
   nginx, on aurait eu un `502`. `start` passe à `-p 3000` (le `dev` reste 3100).
3. **`worker` et `beat` ont leurs propres images** (`erp-materiaux-worker`,
   `erp-materiaux-beat`) : `docker compose build backend admin-frontend` ne les
   reconstruit **pas**. Ils ont tourné sur l'ancien code Celery tant que leurs
   images n'étaient pas construites. **À retenir : `build` doit citer les quatre
   services backend.**

**Deux ajustements du livrable après confrontation au réel** :
`v-list-web-templates-proxy` ne liste rien sur cette installation (même le
template `erp` qui fonctionne) — la vérification porte désormais sur les fichiers
et sur l'affectation ; et `v-add-web-domain-ssl-force` / `-ssl-hsts` sont intégrés
au script, car le vhost répondait `200` en clair sur `:80` (un mot de passe
pouvait transiter sans chiffrement).

**Reste à faire** (côté exploitant) :

1. **DNS** : créer `A admin → 62.171.139.163` dans la zone de
   `vmi3772999.contaboserver.net`, puis relancer
   `ADMIN_HOST=admin.vmi3772999.contaboserver.net bash scripts/deploy-admin-vhost.sh`
   — le certificat sera émis et le HTTPS forcé.
2. **Liste d'IP** (`ADMIN_ALLOW_IPS`) : la console est aujourd'hui joignable
   depuis Internet, protégée par le mot de passe et `admin:view` seulement.
3. **Rotation des secrets** : le mot de passe root du VPS était en clair dans
   `VPS.txt`, **non ignoré par Git**, dans un dépôt public. Le fichier est
   désormais ignoré, mais le mot de passe doit être changé.
4. **Recette de connexion** : le seul compte en base est `admin@primemat.com` ;
   le mot de passe de `/root/erp-credentials.txt` concerne `admin@gea.ci` et
   renvoie `401` (périmé). Le parcours humain reste à valider avec le mot de
   passe courant.



### 8.1 Récapitulatif des charges

| Phase | Contenu | Charge | État |
|---|---|---|---|
| 0 | Cadrage et arbitrages | 0,5 j | ✅ |
| 1 | Fondations backend | 1,5 j | ✅ |
| 2 | Squelette frontend séparé | 1,5 j | ✅ |
| 3 | Utilisateurs | 3,0 j | ✅ |
| 4 | Rôles et permissions | 2,5 j | ✅ |
| 5 | Établissements | 2,0 j | — |
| 6 | Catalogue × établissement | 3,0 j | — |
| 7 | Accueil, KPI, audit | 1,5 j | — |
| 8 | Durcissement et QA | 2,0 j | — |
| 9 | Déploiement | 1,5 j | — |
| | **Total** | **19,5 j** | **9,0 j livrés** |

Hypothèse : un développeur connaissant déjà le dépôt (référence des estimations
du dossier `docs/multitenant/06-IPD.md`). Marge recommandée : +15 % ⇒ **≈ 22 j**.

---

## 9. Stratégie de tests

### 9.1 Backend

Deux suites nouvelles, dans le style déjà en place (fichier autonome +
`asyncio.run`, marqueur de succès en fin d'exécution) :

| Fichier | Contenu |
|---|---|
| `backend/tests/test_admin_console.py` | permissions d'entrée, révocation, rôles, établissements, KPI |
| `backend/tests/test_product_agency.py` | disponibilité produit × établissement et isolation des ventes |

| ID | Scénario | Attendu |
|---|---|---|
| T-9.1 | Compte sans `admin:view` appelle `/core/admin/overview` | `403` |
| T-9.2 | Révocation d'un compte puis appel avec l'ancien jeton | `401` (claim `tv` périmée) |
| T-9.3 | Produit désactivé pour A : liste PoS de A / liste PoS de B | absent / présent |
| T-9.4 | Rôle personnalisé : 3 permissions accordées, 1 refusée | `200` / `403` cohérents avec la matrice |
| T-9.5 | `PUT /roles/{id}` avec `permission_ids` | les `roles_permissions` sont remplacés |
| T-9.6 | `GET /roles/permissions` | `200` avec la liste complète (plus de `422`) |
| T-9.7 | Suppression d'un rôle porté par un compte | `409 role_in_use` |
| T-9.8 | Archivage d'un établissement porteur de factures | `409 agency_has_documents` |
| T-9.9 | Établissement archivé | absent de `/core/auth/agencies` |
| T-9.10 | Un non-superutilisateur attribue le rôle `admin` | `403` |
| T-9.11 | Un utilisateur tente de se retirer ses propres droits | `403` |
| T-9.12 | Affectation `agency_ids` en création | `user_agencies` effectivement écrit |
| T-9.13 | `GET /core/users?q=…&agency_id=…` | filtrage et `total` corrects |
| T-9.14 | Écriture d'administration | une ligne `audit_log` avec `old_values` / `new_values` |

### 9.2 Frontend

| Type | Contenu |
|---|---|
| Jest (logique pure) | `lib/permissions.test.ts` (regroupement module → ressources, calcul « tout coché »), `lib/user-form.test.ts` (validation, garde d'éligibilité), `lib/agency-form.test.ts` (code court, siège), `lib/availability.test.ts` (diff des bascules, calcul du lot) |
| Non couvert | pas de test de composant ni d'E2E dans cette itération (le dépôt n'en a pas) ; la recette visuelle est la passe T-8.2/T-8.3, avec un jeu de données de référence et des totaux attendus écrits à l'avance |
| CI | job `admin-frontend` : `npm ci`, `npm run lint`, `npm run type-check`, `npm test -- --ci` |

### 9.3 Non-régression

`pytest` complet + `npm test` de l'ERP doivent rester verts à chaque phase.
Toute correction d'API (C-1 → C-5) est livrée avec un test qui échouait avant.

---

## 10. Déploiement

### 10.1 Local (poste de développement)

```powershell
# API
cd 'D:\Travail\Projets\JR\ERP Matériaux de construction\backend'
python run_dev.py                       # :8000

# Console d'administration
cd '..\admin-frontend'
npm install
npm run dev                             # :3100
```

Vérifications : `http://localhost:3100/login` charge le verrou console ; une
connexion avec un compte `admin:view` mène à `/console` à l'issue du choix
d'établissement ; les appels partent bien vers `:8000` (onglet Réseau).

### 10.2 Production (VPS HestiaCP)

```bash
# 1. Récupérer le code (même méthode que DEPLOIEMENT_VPS.md §4)
# 2. Construire et démarrer les deux nouveaux services
cd /opt/primemat
docker compose build admin-frontend admin-nginx
docker compose up -d admin-frontend admin-nginx

# 3. Déclarer le sous-domaine dans Hestia
/usr/local/hestia/bin/v-add-web-domain "$USER" admin.<domaine>
#    puis template proxy → 127.0.0.1:8091 (même procédure que le template « erp »)
/usr/local/hestia/bin/v-add-letsencrypt-domain "$USER" admin.<domaine> ""
```

| Vérification | Attendu |
|---|---|
| Résolution | `curl -I https://admin.<domaine>` ⇒ `200` + `X-Robots-Tag: noindex` |
| Isolation API | `curl -I https://admin.<domaine>/api/v1/health` ⇒ OK (proxy vers `backend:8000`) |
| Non-fuite | `https://admin.<domaine>/api/v1/core/users` sans jeton ⇒ `401` |
| CORS | l'origine `https://admin.<domaine>` est acceptée, aucune autre |
| Journal | `access.log` du vhost admin distinct de celui de l'ERP |
| ERP intact | `https://erp.<domaine>` : parcours de connexion complet inchangé |

### 10.3 Variables d'environnement

| Fichier | Variable | Valeur |
|---|---|---|
| `admin-frontend/.env.local` | `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` |
| `admin-frontend/Dockerfile` (arg de build) | `NEXT_PUBLIC_API_URL` | `/api/v1` (même origine derrière nginx) |
| `backend/.env` (prod) | `CORS_ORIGINS` | `https://erp.<domaine>,https://admin.<domaine>` |
| `.env` racine | `ADMIN_DOMAIN` | `admin.<domaine>` |

---

## 11. Risques et parades

| Risque | Probabilité | Impact | Parade |
|---|---|---|---|
| Duplication de code entre les deux frontends qui divergent | élevée | moyen | périmètre de copie écrit (§4.4), en-tête d'origine dans chaque fichier copié, revue à chaque phase |
| Oubli du filtre de disponibilité sur un chemin de vente | moyenne | **élevé** (vente d'un produit interdit) | filtre centralisé dans un service unique + test T-9.3 + revue des points d'appel |
| Révocation qui ne coupe pas les sessions | moyenne | élevé | test T-9.2 systématique (jeton ancien ⇒ `401`) |
| Élévation de privilège via l'API d'administration | faible | **très élevé** | garde d'éligibilité serveur (T-9.10, T-9.11) ; jamais de contrôle côté client uniquement |
| Deux sources de vérité pour l'administration (ERP + console) | élevée | moyen | Q-07 tranche explicitement ; si l'ERP garde ses écrans, ils réutilisent les mêmes endpoints |
| Dérive du périmètre (« refonte de l'ERP ») | moyenne | moyen | phases livrables seules, hors-périmètre écrit (§3.3) |
| CORS mal configuré en production | moyenne | élevé (console inutilisable) | checklist §10.2 ; `*` refusé par le validateur existant |
| Double authentification pour l'utilisateur | certaine | faible | assumé : deux origines distinctes (Q-13) |
| Certificat du sous-domaine oublié | faible | élevé (page bloquée) | `v-add-letsencrypt-domain` en phase 9 + sonde de supervision |
| **Avis de sécurité sur `next@15.1.3`** (`npm install` signale CVE-2025-66478) | certaine | à évaluer | la version est celle de l'ERP : la console ne doit pas diverger seule. Décision à prendre ensemble (mise à jour simultanée des deux frontends) — inscrit en phase 8, T-8.7 |

---

## 12. Questions d'arbitrage

> **À répondre avant tout code** (phase 0). Chaque question indique les options,
> la recommandation de l'analyse, et ce qui se passe si l'on ne tranche pas.
> `P1` = bloque le démarrage · `P2` = bloque la phase concernée.

### 12.0 Décisions retenues (2026-12-04)

Toutes les questions sont **arbitrées**. Ce tableau fait foi.

| ID | Décision | Conséquence appliquée |
|---|---|---|
| Q-01 | **A** — mono-entreprise (GEA). Le multi-entreprise viendra plus tard | aucun sélecteur d'entreprise dans la console ; les services reçoivent un `company_id` explicite pour ne pas fermer la porte à un ajout ultérieur |
| Q-02 | **B** — superutilisateur + rôle `platform_admin` (`admin:view`) | `admin:view` et le rôle `platform_admin` créés dans le référentiel ; `group_admin` **ne l'obtient pas** automatiquement : pour ouvrir la console à un administrateur groupe, on lui attribue `platform_admin` |
| Q-03 | **C** — RBAC + liste d'IP autorisées | la console reste fermée par `admin:view` **et** par un filtre d'IP au niveau Hestia (phase 9, §10.2) |
| Q-04 | **B** — jeton 15 min + verrou d'inactivité 20 min | politique appliquée dans le frontend de la console (phase 2) ; le jeton d'accès de l'ERP n'est pas modifié |
| Q-05 | L'ERP reste le point d'entrée métier ; la console est un accès séparé | les entrées d'administration de l'ERP sont **conditionnées à `admin:view`** : un utilisateur sans cette permission ne les voit pas et ne peut pas se connecter à la console |
| Q-06 | **B** — suppression physique si aucun historique, sinon suspension | la tâche T-3.6 renvoie `409 user_has_history` dès qu'une pièce ou une entrée d'audit référence le compte |
| Q-07 | **A** — table d'exceptions `product_agencies` | aucune ligne ⇒ produit actif partout ; seules les désactivations sont stockées |
| Q-08 | **A** — archivage logique | `agencies.is_archived` / `archived_at` (livré en phase 1) ; refus `409` si des pièces sont rattachées |
| Q-09 | **A** — rôles système verrouillés, adaptation par duplication | `POST /core/roles/{id}/duplicate` (phase 4) |
| Q-10 | **A** — produit désactivé invisible partout pour ce site | filtre unique dans les listes vendables (phase 6) |
| Q-11 | **A** — identité verte + verrou `PrimeMat · Console` | §7.2 |
| Q-12 | **A** — actions journalisées et consultables dans la console | `audit_log` + écran `/console/audit` (phase 7) |
| Q-13 | **A** — sessions séparées | clés de stockage préfixées `admin.*` (phase 2) |
| Q-14 | **C** + changement imposé à la première connexion | `users.must_change_password` (livré en phase 1) ; le mot de passe généré est affiché **une seule fois** à la création, puis le changement est **contraint côté serveur** (v1.10) : tant que le drapeau est posé, toute route hors `change-password` / `me` / `logout` répond `403 password_change_required` |
| Q-15 | **A** — `admin.<domaine>`, vhost Hestia → `127.0.0.1:8091` | phase 9 |


### 12.1 P1 — décisions structurantes

| ID | Question | Options | Recommandation | Impact si non arbitré |
|---|---|---|---|---|
| **Q-01** | Le backoffice administre-t-il **une seule entreprise** (GEA) ou **plusieurs entreprises clientes** ? | (A) mono-entreprise : le sélecteur d'entreprise n'existe pas · (B) multi-entreprises : écran de choix d'entreprise, `is_superuser` transverse, KPI par entreprise | **(A) maintenant** : le modèle existant (`companies`) le permet, mais l'écran et les KPI changent tout. (B) est ajoutable ensuite sans refonte si les services prennent un `company_id` explicite | On conçoit des écrans sans savoir s'il faut un axe entreprise : reprise de la coquille, des KPI et de tous les services |
| **Q-02** | **Qui** peut ouvrir la console ? | (A) superutilisateur uniquement · (B) superutilisateur + rôle `platform_admin` (`admin:view`) · (C) + les `group_admin` (conseil d'entreprise) | **(B)**, avec `admin:view` accordée aussi à `group_admin` (déjà porteur de `agency:admin_all`, `user:*`) — (C) revient au même si l'on décide que `group_admin` reçoit la permission | La garde d'entrée `admin:view` est la première brique (Phase 1) : sans arbitrage, aucune phase ne démarre |
| **Q-03** | **Quelle défense devant le sous-domaine public ?** | (A) URL publique + RBAC seul · (B) RBAC + double authentification (TOTP) · (C) RBAC + liste d'IP autorisées (Hestia) · (D) VPN / accès interne uniquement | **(A) en phase 1, (C) activable par configuration** ; (B) si l'accès doit être possible depuis n'importe où (effort ≈ 2 j, non chiffré ici) | Une console d'administration exposée avec un simple mot de passe est le premier vecteur d'attaque ; l'arbitrage conditionne la Phase 8 (durcissement) |
| **Q-04** | **Politique de session** de la console | (A) comme l'ERP (jeton 30 min + refresh) · (B) plus court (15 min) + verrou d'inactivité 20 min avec reprise par mot de passe · (C) déconnexion à la fermeture de l'onglet | **(B)** : la console manipule des droits, pas des factures ; le coût est un écran de verrou | Sans décision, on livre la politique de l'ERP, plus permissive que nécessaire |
| **Q-05** | **Que devient l'administration déjà présente dans l'ERP** (`/dashboard/settings/utilisateurs`, `/etablissements`) ? | (A) on garde les deux (duplication d'écrans) · (B) l'ERP **redirige** vers `admin.<domaine>` · (C) l'ERP **masque** ces entrées (permission `admin:view` non accordée aux profils métier) et la console devient le seul chemin | **(C)**, avec redirection documentée dans `SETTINGS_APP_GROUP` pour les profils concernés | Deux interfaces qui appellent les mêmes endpoints avec des comportements divergents : incohérence garantie (cf. risque §11) |
| **Q-06** | **« Supprimer un utilisateur » signifie… ?** | (A) suspension seule (`is_active = false` + révocation) · (B) suppression physique si aucun historique, sinon suspension · (C) anonymisation (e-mail et nom remplacés) | **(B)** : on garde la trace des pièces, on nettoie les comptes créés par erreur | La suppression physique existe déjà (`DELETE /core/users`) et casse la traçabilité comptable (FK `SET NULL` sur `audit_log`) |

### 12.2 P2 — décisions de périmètre et de mise en œuvre

| ID | Question | Options | Recommandation | Bloque |
|---|---|---|---|---|
| **Q-07** | **Modèle d'activation produit × établissement** | (A) table `product_agencies` d'**exceptions** (défaut actif) · (B) table d'**inclusions** (défaut inactif, il faut tout cocher) · (C) un booléen `Product.is_shared` (déjà présent, jamais utilisé) | **(A)** : conforme au besoin exprimé (« par défaut tout est accessible »), aucun backfill, aucune ligne inutile | Phase 6 |
| **Q-08** | **Suppression d'un établissement** | (A) archivage logique (`is_archived`), restaurable · (B) suppression physique refusée dès qu'une pièce existe · (C) les deux | **(A)** + refus si pièces (`409`) | Phase 5 |
| **Q-09** | **Rôles système** (`admin`, `group_admin`, `manager`…) | (A) restent verrouillés, adaptation par **duplication** · (B) deviennent éditables | **(A)** : le verrou protège des rôles dont dépendent des endpoints ; la duplication donne la souplesse | Phase 4 |
| **Q-10** | **Portée exacte d'un produit désactivé** pour un site | (A) invisible partout (vente, PoS, devis, achat) · (B) invisible à la vente uniquement, encore commandable en achat · (C) visible mais bloqué à la validation | **(A)** : une seule règle à expliquer et à tester ; (B) crée un cas « visible en achat, absent en vente » difficile à tenir | Phase 6 |
| **Q-11** | **Identité visuelle de la console** | (A) accent **vert** + verrou `PrimeMat · Console` (distinct de l'ERP) · (B) identité strictement identique à l'ERP | **(A)** : la distinction visuelle est une mesure d'erreur humaine (on ne veut pas croire qu'on est en caisse) | Phase 2 |
| **Q-12** | **Journal d'audit dans la console** | (A) les actions d'administration sont journalisées **et** consultables dans la console · (B) journalisées seulement (consultation dans l'ERP) · (C) non journalisées | **(A)** : c'est la contrepartie de « révoquer l'accès » ; le modèle `audit_log` existe déjà | Phase 7 |
| **Q-13** | **Sessions ERP / console** | (A) séparées (deux origines, deux `localStorage`) · (B) partagées via un SSO maison (redirection avec jeton) | **(A)** : plus simple, plus sûr ; coût = une reconnexion. (B) ajoute un flux d'échange de jetons à sécuriser | Phase 2 |
| **Q-14** | **Comment le mot de passe arrive-t-il à l'utilisateur créé ?** | (A) l'administrateur le saisit, changement forcé à la première connexion (`must_change_password`) · (B) invitation par e-mail (lien à durée limitée) · (C) mot de passe généré et affiché une seule fois | **(A)** maintenant, (B) ensuite : le SMTP est déjà configuré (`settings/communications`) mais l'envoi transactionnel n'est pas un prérequis du backoffice | Phase 3 |
| **Q-15** | **Nom d'hôte exact** | (A) `admin.<domaine>` sur le port local `8091` (nouveau vhost Hestia) · (B) `admin.<IP>` sans domaine (certificat impossible) · (C) chemin `/admin` sur le domaine existant (pas un sous-domaine) | **(A)**. Sans domaine, (B) fonctionne **en HTTP uniquement** : acceptable en pré-production, jamais en exploitation | Phase 9 |

### 12.3 Ce que l'analyse ne peut pas trancher à votre place

1. **L'exploitant** : une seule personne (le superutilisateur du déploiement) ou
   plusieurs administrateurs ? Cela décide Q-02 et la présence de `platform_admin`.
2. **Le cadre réglementaire** : une charte impose-t-elle une journalisation ou une
   durée de conservation des journaux ?
3. **Le domaine réel** de production (Q-15) et l'existence effective d'un certificat
   sur le sous-domaine.

---

## 13. Critères de sortie

### 13.1 Recette fonctionnelle

| ID | Critère | Vérification |
|---|---|---|
| CA-01 | Un compte sans `admin:view` n'atteint jamais la console | T-9.1 + parcours manuel |
| CA-02 | Révoquer un accès coupe la session en cours | T-9.2 |
| CA-03 | Créer un rôle, l'attribuer, constater l'effet sur les droits | T-9.4 + parcours |
| CA-04 | Un rôle système ne peut pas être modifié sur place mais peut être dupliqué | test + parcours |
| CA-05 | Un établissement se crée, s'archive et se restaure | T-9.8, T-9.9 |
| CA-06 | Un produit désactivé pour l'établissement A reste vendable dans B | T-9.3 |
| CA-07 | Les 5 indicateurs d'accueil sont justes sur le jeu de données de référence | passe T-8.3 |
| CA-08 | Chaque écriture d'administration laisse une trace lisible | T-9.14 + écran d'audit |
| CA-09 | Aucune régression : `pytest` + `npm test` (ERP) + `npm test` (console) verts | CI |

### 13.2 Recette de conception

| ID | Critère |
|---|---|
| CD-01 | Les interdictions de §7.8 sont absentes (revue écran par écran) |
| CD-02 | Aucun écran ne place une phrase d'explication sous un chiffre |
| CD-03 | Chaque écran de liste a été vu dans ses 4 états (chargement, vide, erreur, données) |
| CD-04 | Passes 375 / 1024 / 1440 px et mode sombre conformes, sans débordement horizontal |
| CD-05 | Navigation entièrement utilisable au clavier, focus toujours visible |
| CD-06 | Les couleurs et tailles viennent exclusivement de `tailwind.config.js` (aucun hexadécimal dans un composant) |

### 13.3 Mise en production

1. Phases 1 → 8 recettées.
2. Sauvegarde de la base avant `alembic upgrade head` (dossier `backend/backups/`).
3. `docker compose up -d` sur toute la pile, `/health` vert.
4. Sous-domaine joignable en HTTPS, `noindex` confirmé, `robots.txt` bloquant.
5. Un administrateur réel exécute le parcours complet (connexion → création de
   compte → attribution de rôle → désactivation produit), accompagné.

---

## 14. Traçabilité besoin → tâche → test

| Besoin exprimé | Exigences | Tâches | Tests |
|---|---|---|---|
| Créer / modifier / supprimer un utilisateur | FR-07, FR-08, FR-14 | T-3.1, T-3.6, T-3.7, T-3.9 | T-9.13, CA-01 |
| Révoquer l'accès des utilisateurs | FR-10, FR-11 | T-3.4, T-3.5 | T-9.2, CA-02 |
| Créer / modifier / supprimer un établissement | FR-23 → FR-27 | T-5.1 → T-5.6 | T-9.8, T-9.9, CA-05 |
| Gérer les rôles des utilisateurs créés | FR-12 | T-3.2, T-3.8 | T-9.10, T-9.11 |
| Affecter des utilisateurs à des rôles | FR-12, FR-13 | T-3.2, T-3.3, T-3.8 | T-9.12 |
| Gérer le catalogue de produits | FR-29 → FR-34 | T-6.1 → T-6.7 | T-9.3, CA-06 |
| Affecter les produits aux établissements (activer/désactiver) | FR-30, FR-32 | T-6.3, T-6.4, T-6.6 | T-9.3 |
| Créer de nouveaux rôles (accès fonctionnalités et modules) | FR-17 → FR-22 | T-4.1 → T-4.8 | T-9.5, T-9.6, CA-03, CA-04 |
| Isoler des paramètres du champ d'action global | §4, FR-05 | T-2.1 → T-2.8, T-9.1 → T-9.6 | §10.2 |
| Backoffice = dashboard du superadmin | FR-01 → FR-05 | T-1.3, T-1.4, T-7.1, T-7.2 | T-9.1, CA-07 |
| Frontend séparé en local | §4.2 | T-2.1, T-2.7 | §10.1 |
| Sous-domaine `admin.[domaine]` en ligne | §4.3, §10.2 | T-9.1 → T-9.6 | §10.2 |

---

## 15. Journal de ce document

| Version | Date | Contenu |
|---|---|---|
| 1.0 | 2026-12-04 | Création : analyse du dépôt, périmètre, architecture, données, API, conception, phases, questions Q-01 → Q-15 |
| 1.1 | 2026-12-04 | **Arbitrages actés** (§12.0) et **phase 1 livrée** : référentiel `admin:view` / `platform_admin`, garde serveur, colonnes d'archivage et de suivi des comptes, endpoints `/core/admin/overview` et `/core/admin/activity`, suite dédiée 36/36 |
| 1.2 | 2026-12-04 | **Phase 2 livrée** : `admin-frontend/` (Next 15, `:3100`) — coquille verte, connexion, choix d'établissement, verrou d'inactivité, accueil à indicateurs réels, vhost `8091`, job CI ; **Q-05** appliqué à l'ERP |
| 1.3 | 2026-12-04 | **Phase 3 livrée** : listes filtrées côté serveur, création avec mot de passe généré (Q-14), affectation atomique des rôles (garde anti-élévation) et des établissements, révocation coupant les sessions, suppression conditionnée à l'absence d'historique (Q-06), audit de chaque écriture ; écrans liste / création / fiche à quatre onglets |
| 1.4 | 2026-12-04 | **Phase 4 livrée** : correctifs **C-1** (catalogue `/roles/permissions` enfin accessible) et **C-2** (`permission_ids` réellement enregistrés), permissions réelles dans la fiche d'un rôle, duplication des rôles système, refus de suppression d'un rôle porté, matrice module × action et prévisualisation « ce que ce rôle ouvre » ; suite dédiée 45/45 |
| 1.5 | 2026-12-04 | **Phase 5 livrée** : archivage logique d'un établissement avec trois refus (siège, dernier site actif, pièces détectées par introspection des tables portant `agency_id`), restauration, exclusion des sites archivés de la sélection **et** du choix à la connexion, compteur de comptes non-N+1, fiche avec membres et délégation groupe ; deux défauts corrigés (superutilisateur entrant dans un site archivé, origines CORS de développement) ; suite dédiée 39/39 |
| 1.6 | 2026-12-04 | **Phase 6 livrée** : table `product_agencies` (exceptions, défaut = tout vendable), service de disponibilité (lecture effective, bascule idempotente, masse par catégorie avec descendance), endpoints `GET/PUT/POST /catalogue/agencies/{id}/products`, filtre `NOT EXISTS` dans les listes vendables **et** garde de vente sur devis/commandes, écran « Catalogue par site », compteur de produits retirés dans la liste des établissements ; suite dédiée 42/42. **Scripts de lancement** : `Lancer-Tout.bat` / `Arreter-Tout.bat`, `start_admin_console.py`, ports `3100` suivis par l'arrêt et le diagnostic, console pointée sur l'API de la pile de développement (8001) |
| 1.7 | 2026-12-04 | **Phase 7 livrée** : indicateur « produits retirés » composé par l'API et intégré à « À traiter » (plafonné à 3, ordonné par actionnabilité), accueil à huit tuiles, journal filtrable (action issue des données, auteur, entité, période) et paginé avec le total du filtre ; **couverture d'audit étendue** aux écritures d'établissements, d'affectations et de délégation, ainsi qu'aux écritures de disponibilité ; suite dédiée 32/32 |
| 1.8 | 2026-12-04 | **Phase 8 livrée** : `next@15.5.29` sur les deux frontends (worker de build désactivé, avis `postcss` résiduel documenté), thème sombre piloté par le système, contrastes portés au niveau AA (vert primaire, `muted`, `faint`), débordements horizontaux supprimés à 375 px (barre latérale repliée, grilles, conteneurs de tableau), bouton « Nouvel établissement » réellement stylé (`bg-brand` inexistant), CSP et journaux séparés sur le vhost, contrôle « totaux connus » 9/9 |
| 1.9 | 2026-12-04 | **Phase 9 outillée** : templates Hestia `primemat-admin.{tpl,stpl}` (proxy `8091`, allowlist dans `location /`), `scripts/deploy-admin-vhost.sh` et `scripts/verify-admin-vhost.sh` (idempotents, `bash -n` verts, CRLF corrigés), runbook §16 (DNS, déploiement, 9 contrôles, dépannage) ; exécution restant à faire sur le VPS |
| 1.10 | 2026-12-04 | **Q-14 rendu effectif** — le changement de mot de passe à la première connexion n'était qu'un drapeau affiché : rien ne l'imposait, et aucun endpoint ne permettait de le satisfaire. Livré : `POST /core/auth/change-password` (mot de passe actuel exigé, `token_version += 1`, jeton réémis), **garde serveur** dans `get_current_user` (`403 password_change_required` hors `change-password`/`me`/`logout`, prioritaire sur `agency_required`), `must_change_password` réellement renvoyé par `/core/auth/me` (le schéma le déclarait, l'endpoint l'omettait), écrans `/change-password` dans **les deux** frontends (console + ERP) et redirection depuis le garde de la console, l'accueil de l'ERP et l'intercepteur d'API de l'ERP. Défaut trouvé en exécutant : un compte **multi-établissements** dont le mot de passe est réinitialisé bouclait entre `agency_required` et `password_change_required` — `change-password` est désormais admis sur un jeton « en attente de choix ». Suite dédiée 25/25, `test_admin_users` 63/63 |
| 1.11 | 2026-12-04 | **Polices embarquées** — « la famille de la console est toujours Open Sans » venait de `next/font/google` : les `.woff2` étaient téléchargés **pendant le build**, donc le rendu dépendait du réseau du poste ou de l'image Docker (une coupure faisait échouer la construction ou changeait la police sans prévenir). Les fichiers sont désormais versionnés dans `src/app/fonts` des deux applications — Open Sans variable 300→800, Source Serif 4 variable 200→900 (valeurs de KPI, titres de modale), Poppins 5 graisses (connexion de l'ERP) — et chargés par `next/font/local` : 4 blocs `@font-face` côté console, 8 côté ERP, **aucune référence à `fonts.gstatic.com`**, métriques de repli calculées (`size-adjust`, `ascent-override`) donc aucun saut de mise en page. Vérifié en exécution : le serveur de production sert `/_next/static/media/*.woff2` avec une empreinte **identique** aux fichiers du dépôt et `document.fonts` charge `openSans` + `sourceSerif` (console) / `poppins` 300→700 (ERP). |
| 1.12 | 2026-12-04 | **Redéployé sur le VPS** (62.171.139.163) : sauvegarde (dump 148 Ko + `.env` + compose), archive de code sans secrets ni dépendances, **cinq images reconstruites** (`backend worker beat frontend admin-frontend`), migrations vérifiées (`product_agencies_20261205` = head, aucune nouvelle), conteneurs recréés, `/health` vert. Contrôles : `POST /core/auth/change-password` sans jeton → **401** (route déployée et protégée), `/change-password` → **200** sur les deux interfaces, polices servies par les conteneurs avec une empreinte identique au dépôt, `verify-admin-vhost.sh` **11/11**. **Piège trouvé en déployant** : les conteneurs nginx résolvent l'IP de leur upstream au démarrage ; les frontends recréés ayant échangé leurs adresses, `admin.…` servait l'ERP et l'ERP la console — sans la moindre erreur dans les journaux. Corrigé en recréant `nginx` et `admin-nginx` dans le même appel ; documenté en §16.6 du runbook avec l'ordre de déploiement corrigé. |
| 1.13 | 2026-12-04 | **Contrainte appliquée là où sont les utilisateurs : l'ERP.** La plupart des comptes créés depuis la console ne servent pas la console mais l'ERP ; or l'ERP n'avait **aucun garde d'authentification dans ses layouts** — seul l'écran d'accueil vérifiait quelque chose. Un compte au mot de passe provisoire arrivant par un lien direct (`/dashboard/…`, favori, retour arrière) voyait donc l'interface avant qu'un appel d'API ne le renvoie. Livré : **garde global** `PasswordChangeGate` monté dans les providers (un seul point de passage, tous les écrans, `router.replace` pour ne pas laisser la page fermée dans l'historique), logique pure `lib/auth/password.ts` (`shouldForcePasswordChange`, exemptions `/change-password` et `/login` uniquement, sans exemption par préfixe), écran déplacé dans le groupe `(auth)` pour hériter de la police et du fond de la connexion, message adapté (« votre mot de passe a été créé par un administrateur »). **Preuve en production** : 15/15 sur l'API (`/me` annonce le drapeau, `/core/agencies`, `/core/users`, `/core/roles`, `/core/admin/overview` → `403 password_change_required`, mauvais mot de passe actuel → `400`, changement → jeton réémis, ancien jeton `401`, drapeau retombé, refus restant imputable au seul RBAC) et parcours navigateur vérifié sur l'ERP déployé (`/dashboard` → `/change-password`, formulaire rempli, retour à l'accueil, `/me` à `false`, puis `/dashboard` de nouveau accessible). 301 tests ERP verts. Compte de vérification et traces d'audit supprimés après contrôle. |

**Prochaine étape** : recette humaine sur la version déployée — créer un compte
dans la console, se connecter avec le mot de passe généré, constater l'écran de
changement **imposé** (403 sur tout le reste), puis l'accès normal. Restent
ouverts : activation de la liste d'IP (`ADMIN_ALLOW_IPS=… bash
scripts/deploy-admin-vhost.sh`, puis test négatif `403` depuis une IP hors
liste), création du DNS `admin.<domaine>`, rotation du mot de passe root du VPS,
arbitrage Q-02.
