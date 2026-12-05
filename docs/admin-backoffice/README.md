# Console d'administration PrimeMat — exploitation

**Application** : `admin-frontend/` (Next.js 15, port 3100 en local)
**Accès production** : `https://admin.<domaine>` (vhost Hestia → `127.0.0.1:8091`)
**Périmètre et arbitrages** : [`PLAN-IMPLEMENTATION-BACKOFFICE-ADMIN.md`](PLAN-IMPLEMENTATION-BACKOFFICE-ADMIN.md)

## 1. Ce que la console est — et n'est pas

| | |
|---|---|
| **Est** | une application séparée qui administre les **accès** : comptes, rôles, établissements, disponibilité du catalogue |
| **Est** | fermée côté serveur par `admin:view` (`GET /core/admin/*` → `403` sans elle) |
| **N'est pas** | un second ERP : aucune vente, aucune facture, aucune comptabilité |
| **N'est pas** | un second annuaire : les comptes sont ceux de l'ERP, la base est la même |

Conséquence pratique : se connecter à la console demande **une connexion
supplémentaire** (origines distinctes, jetons distincts). C'est voulu (Q-13).

## 2. Qui peut entrer

| Profil | Entrée |
|---|---|
| Superutilisateur (`users.is_superuser`) | toujours |
| Rôle système `platform_admin` | détient `admin:view` |
| Tout autre rôle | **non** — `admin:view` n'est pas accordée par défaut, pas même à `group_admin` (Q-02) |

Pour ouvrir la console à un administrateur de groupe, on lui attribue le rôle
`platform_admin` (ou l'on ajoute `admin:view` à un rôle personnalisé).

## 3. Démarrage local

```powershell
# Tout d'un coup : API + ERP (3000) + console (3100)
.\Lancer-Tout.bat

# ... ou la console seule, si l'API tourne déjà
cd backend ; python run_dev.py     # API seule sur http://localhost:8000
.\Lancer-Admin.bat                 # http://localhost:3100

# Tout arrêter (frontends 3000/3100 + backends 8001/8002)
.\Arreter-Tout.bat
```

Variables : `admin-frontend/.env.local` → `NEXT_PUBLIC_API_URL`. Elle doit
désigner **l'API réellement lancée** :

| Lancement | URL à mettre dans `.env.local` |
|---|---|
| `Lancer-Tout.bat` / `Lancer-ERP.bat` (pile complète) | `http://localhost:8001/api/v1` |
| `python run_dev.py` (backend seul) | `http://localhost:8000/api/v1` |

Côté API, l'origine `http://localhost:3100` doit figurer dans `CORS_ORIGINS`.
Les quatre origines de développement (`:3000` et `:3100`, en `localhost` et
`127.0.0.1`) sont les valeurs par défaut de `core/config.py` ; si vous définissez
`CORS_ORIGINS` dans `backend/.env`, réinsérez-les, sinon la connexion échoue en
« Network Error ».

## 4. Contrôles avant livraison

```powershell
cd admin-frontend
npm run type-check     # types
npm run lint           # eslint
npm test               # logique pure (133 tests)
npm run build          # build de production
```

Côté API, les suites dédiées à la console se rejouent avec
`python -m pytest -k "admin or product_agency"`.

## 5. Session et verrouillage (Q-04)

- jetons stockés sous `admin.accessToken` / `admin.refreshToken` — jamais partagés
  avec l'ERP ;
- rafraîchissement transparent ; un `401` définitif ramène à `/login` ;
- un `403 admin_console_forbidden` vide la session : ce n'est pas une erreur
  d'écran, c'est un retrait de droit ;
- **verrou d'inactivité après 20 minutes**, avec préavis d'une minute et reprise
  par mot de passe (`src/lib/idle.ts`, testé).

## 6. Codes d'erreur à connaître

| Code | Sens | Conduite |
|---|---|---|
| `admin_console_forbidden` | profil sans `admin:view` | session vidée, retour au formulaire |
| `agency_required` | choix d'établissement en attente | passage par `/select-agency` |
| `agency_forbidden` | affectation retirée entre-temps | re-choisir un établissement |

## 7. Journalisation

Chaque écriture d'administration produit une entrée `audit_log`
(`user.revoke`, `role.duplicate`, `agency.archive`, `agency.members_add`,
`product_availability.bulk`…). L'écran `/console/audit` les filtre par action,
auteur, entité et période, et pagine sur le total du filtre.

La liste des actions proposées dans le filtre vient des **données**
(`GET /core/admin/audit/actions`) : elle ne peut pas proposer une action qui
n'existe plus, ni en oublier une nouvelle.

## 8. Thème, accessibilité et en-têtes

- **Thème sombre** : suit `prefers-color-scheme`, sans bascule applicative. Les
  jetons sont dans `src/app/globals.css` ; le vert primaire y est éclairci
  (33 % → 46 % de luminosité) pour rester lisible sur fond sombre.
- **Contrastes** : le texte courant, le texte secondaire et le vert primaire sont
  au niveau **AA** (≥ 4,5:1) dans les deux thèmes. Toute évolution des jetons doit
  être vérifiée — une teinte « un peu plus douce » fait vite tomber le rapport
  sous le seuil.
- **Barre latérale repliée** sous 1024 px : icônes seulement, chaque lien
  conservant son `aria-label` et son infobulle. Aucune information ne doit
  dépendre uniquement de la couleur ou d'une icône sans nom.
- **En-têtes** : posés deux fois — par `next.config.mjs` (`headers()`, valable en
  développement) et par `nginx/admin.conf` (CSP, `noindex`, `frame-ancestors
  'none'`, journaux séparés). Modifier l'un sans l'autre laisse un trou.

## 9. Pièges de l'environnement de développement

| Symptôme | Cause | Conduite |
|---|---|---|
| `spawn UNKNOWN` pendant `next build` | worker de build Next 15.5 sous Windows | déjà neutralisé (`webpackBuildWorker: false`) |
| Build qui s'arrête avec `code: 134` | `next build` lancé pendant que `next dev` tient `.next` | arrêter le serveur de développement d'abord |
| « Network Error » à la connexion | origine absente de `CORS_ORIGINS` | voir §3 |

## 10. Mise en production

Procédure complète : `DEPLOIEMENT_VPS.md` **§16**. En résumé, sur le VPS :

```bash
cd /opt/primemat
docker compose up -d admin-frontend admin-nginx
sudo ADMIN_HOST=admin.<domaine> bash scripts/deploy-admin-vhost.sh
sudo ADMIN_HOST=admin.<domaine> ADMIN_IP=<ip> bash scripts/verify-admin-vhost.sh
```

Deux points à ne pas rater :

- **le nom doit résoudre** avant Let's Encrypt (enregistrement `A` dans la zone
  du domaine par défaut, ou repli `admin.<ip>.nip.io` qui n'exige aucun DNS) ;
- `CORS_ORIGINS` reste **vide** en production : la console et l'API partagent la
  même origine à travers le vhost.


