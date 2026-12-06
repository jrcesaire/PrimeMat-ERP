# Check-up de préparation — déploiement aaPanel

> Serveur de production cible : **aaPanel 8.0.8** (Ubuntu 24.04.5 LTS).
> Remplace le déploiement HestiaCP décrit dans `DEPLOIEMENT_VPS.md` §16.
> Les identifiants d'accès ne figurent **jamais** dans ce fichier (dépôt public) :
> ils sont dans `VPS.txt`, ignoré par Git.

## 1. Matrice de préparation

| # | Élément requis | État | Détail |
|---|---|---|---|
| 1 | Système | ✅ | Ubuntu 24.04.5, noyau 6.8, horloge synchronisée (Europe/Berlin) |
| 2 | CPU / RAM | ✅ | 4 vCPU, 7,8 Go — **6,7 Go disponibles** |
| 3 | Disque | ✅ | 96 Go, **89 Go libres** (8 % utilisé) |
| 4 | Docker | ✅ | 29.10.1, `overlayfs`, aucun conteneur/image (installation vierge) |
| 5 | Docker Compose | ✅ | v5.8.1 |
| 6 | buildx | ✅ | v0.39.1 |
| 7 | Outils de build | ✅ | git 2.43, node 26.14, python 3.12, make 4.3, curl 8.5 |
| 8 | Registre Docker | ✅ | `registry-1.docker.io` joignable (401 = normal) |
| 9 | Dépôt GitHub | ✅ | public, `ls-remote HEAD` = `07d5755` (dernier push) |
| 10 | Serveur web | ✅ | nginx 1.30.8 tient `80`/`443` (+ QUIC) ; Apache sur `888`, sans conflit |
| 11 | Pare-feu | ✅ | ufw actif, `deny incoming`, 80/443 ouverts |
| 12 | Ports de la pile | ✅ | 3000, 3100, 8000, 8001, 8002, **8090**, **8091** tous libres |
| 13 | DNS `erp.` | ✅ | → IP du VPS |
| 14 | DNS console | ⚠️ | `erpadmin.` → IP du VPS ; **`adminerp.` = NXDOMAIN** |
| 15 | Certificats TLS | ✅ | `erp.` et `erpadmin.` émis, valides jusqu'au **05/03/2027** |
| 16 | Renouvellement TLS | ✅ | tâche aaPanel planifiée (`/www/server/cron/…`) |
| 17 | Redis | ✅ | hôte sur `127.0.0.1:6379` uniquement — le conteneur `redis` vit dans `erp-net`, aucune collision |
| 18 | Code sur le serveur | ❌ | `/opt` ne contient que `containerd` : rien n'est déployé |
| 19 | Secrets de production | ❌ | ni `.env` racine, ni `backend/.env` |
| 20 | Swap | ❌ | **0 Mo** — 7,8 Go seulement pour 5 builds |

## 2. Écarts bloquants

1. **Aucun code** : `git clone` puis `.env` à créer de zéro.
2. **Vhosts = sites PHP vides** : les deux domaines servent la page aaPanel
   « Site is created successfully! », avec `root /www/wwwroot/…` et
   `include enable-php-84.conf`. Il faut les convertir en **reverse proxy**.
3. **Nom de la console** : `adminerp.` n'existe pas en DNS, `erpadmin.` oui
   (DNS + certificat prêts). Décision requise — voir §6.
4. **Pas de swap** : `docker compose build` lance 5 constructions ; sans swap,
   un pic mémoire tue le build (`Exit 137`).
5. **Secrets absents** : `SECRET_KEY`, `POSTGRES_PASSWORD`,
   `FIRST_ADMIN_EMAIL/PASSWORD`, `FIRST_COMPANY_CODE`.

## 3. Pièges techniques vérifiés

| Piège | Pourquoi | Parade |
|---|---|---|
| `location /` ne suffit pas | Les vhosts aaPanel contiennent `location ~ .*\.(js\|css)$` et `~ .*\.(gif\|jpg…)$` en **regex**, qui l'emportent sur un préfixe simple : la page sortirait mais **le JS/CSS renverrait 404** | Utiliser **`location ^~ /`** (le `^~` neutralise l'évaluation des regex) |
| Vhosts croisés | nginx résout l'amont au chargement : après recréation d'un frontend, l'ancienne IP est recyclée par l'autre application | Recréer `nginx` et `admin-nginx` **dans le même appel** que les frontends |
| Migration | `alembic` doit tourner avant que l'API ne serve | Conteneur jetable `docker compose run --rm backend … </dev/null` |
| `env_file` manquant | `docker compose` refuse de démarrer si `backend/.env` est absent | Créer le fichier **avant** `up` |
| Exposition des ports internes | 8090/8091 ne doivent pas être publics | Déjà liés à `127.0.0.1` dans `docker-compose.yml` ; ufw n'ouvre que 80/443 |
| `ssh … 'bash -s'` + `docker exec -T` | le conteneur consomme le script sur stdin | `</dev/null` systématique |

## 4. Architecture cible

```
Internet :443
   │
   ├── erp.<domaine>        → nginx aaPanel ──proxy──> 127.0.0.1:8090 (conteneur nginx ERP)
   └── <console>.<domaine>  → nginx aaPanel ──proxy──> 127.0.0.1:8091 (conteneur admin-nginx)
                                                          │
                                    erp-net (bridge) ─────┤
                                    frontend:3000 · admin-frontend:3000
                                    backend:8000 (expose) · worker · beat
                                    db:5432 · redis:6379
```

TLS, redirections HTTP→HTTPS et journaux restent chez aaPanel ; l'ERP et la
console sont servis en **même origine** (`NEXT_PUBLIC_API_URL=/api/v1`), donc
`CORS_ORIGINS` reste **vide**.

## 5. Plan de déploiement (après arbitrages)

| Étape | Action | Durée |
|---|---|---|
| 1 | Ajouter 4 Go de swap | 1 min |
| 2 | `git clone` dans `/opt/primemat` | 1 min |
| 3 | Créer `.env` racine + `backend/.env` (secrets générés) | 2 min |
| 4 | `docker compose build` (5 images) | 12–20 min |
| 5 | `alembic upgrade head` (conteneur jetable) puis `up -d` | 3 min |
| 6 | Vhosts aaPanel → reverse proxy `^~ /` vers 8090 / 8091 | 5 min |
| 7 | Vérification : 200, TLS, en-têtes, API, comptes, console | 5 min |

## 6. Questions d'arbitrage

| ID | Question | Options |
|---|---|---|
| A | Domaine de la console | **A1** `erpadmin.` (DNS + certificat déjà prêts) · **A2** `adminerp.` (créer l'enregistrement A + réémettre le certificat) |
| B | Swap | **B1** ajouter 4 Go (recommandé) · **B2** s'en passer |
| C | Compte admin initial | **C1** nouveau couple e-mail/mot de passe que vous fournissez · **C2** mot de passe généré, affiché au terme du déploiement |
| D | Données | **D1** base vierge (bootstrap seul) · **D2** migrer depuis l'ancien serveur Hestia |
| E | Liste d'IP sur la console | **E1** dès le déploiement · **E2** après la recette |

## 7. Durcissement après mise en service

- Fermer `20/21` (FTP) et `888` s'ils ne servent pas ; restreindre `10100`
  (panneau) à votre IP.
- MariaDB écoute sur `0.0.0.0:3306` : bloqué par ufw, mais à lier à `127.0.0.1`.
- Vérifier que le renouvellement TLS aaPanel s'exécute (échéance 03/2027).
- Confirmer `CORS_ORIGINS` vide et `DEBUG=false` / `ENVIRONMENT=production`.
---

# Déploiement effectué — 5 décembre 2026

| | |
|---|---|
| Commit déployé | **`693827b`** (`fix(core): CORS_ORIGINS vide ne bloque plus le demarrage`) |
| ERP | **https://erp.groupeentrepriseaka.com** |
| Console | **https://erpadmin.groupeentrepriseaka.com** |
| Code sur le serveur | `/opt/primemat` (clone `--depth 1`, mise à jour par `git fetch --depth 1` + `reset --hard FETCH_HEAD`) |
| Pile | 9 conteneurs, `docker compose` — db/redis/backend/worker/beat/frontend/admin-frontend/nginx/admin-nginx |
| Base | PostgreSQL 16 en volume Docker, **98 tables**, `alembic_version = product_agencies_20261205` |
| Données initiales | entreprise *Groupe Entreprise AKA* (`GEA`), siège *Agence principale* (`AG-01`), 9 rôles, 150 permissions, 1 411 comptes comptables, 45 catégories, 15 unités |

## Vérifications passées

| Contrôle | Résultat |
|---|---|
| HTTP → HTTPS | **301** sur les deux domaines |
| Pages | ERP `200 / GEA ERP` · console `200 / PrimeMat · Console` |
| Assets JS/CSS | **3/3 en 200** sur les deux domaines (piège `^~` neutralisé) |
| API protégée sans jeton | **401** sur les deux origines |
| Connexion + indicateurs | `overview` : comptes=1, sites=1, rôles=9, à traiter=0 |
| `robots.txt` console | `Disallow: /` |
| En-têtes console | CSP, `X-Frame-Options: DENY`, `nosniff`, `noindex`, HSTS, `Referrer-Policy` |

## Runbook reproductible

```bash
# 1. Code
git clone --depth 1 https://github.com/jrcesaire/PrimeMat-ERP /opt/primemat
cd /opt/primemat

# 2. Secrets (jamais versionnés)
printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -base64 24 | tr -d '/+=')" > .env
# backend/.env : DEBUG=false, ENVIRONMENT=production, SECRET_KEY,
#                CORS_ORIGINS= (vide), REDIS_URL, LOCAL_STORAGE_PATH,
#                BOOTSTRAP_ON_STARTUP=true + FIRST_ADMIN_* / FIRST_COMPANY_*
chmod 600 .env backend/.env

# 3. Construction et démarrage
docker compose build          # 5 images, ~3 min sur 4 vCPU
docker compose up -d

# 4. Premier compte — INDISPENSABLE en production
docker exec erp-backend python -c "
import app.main   # charge tous les modeles SQLAlchemy
import asyncio
from app.core.services.seed_service import run_bootstrap_if_needed
print(asyncio.run(run_bootstrap_if_needed()))"

# 5. Droits du volume (beat ecrit celerybeat-schedule en UID 1000)
chown -R 1000:1000 backend/resources && docker compose restart beat

# 6. Reverse proxy aaPanel (voir §10 pour le contenu)
#    /www/server/panel/vhost/nginx/extension/<domaine>/primemat-proxy.conf
nginx -t && nginx -s reload
```

## Trois défauts réels trouvés pendant ce déploiement

1. **`CORS_ORIGINS=` vide empêchait l'API de démarrer.** `pydantic-settings`
   décode en JSON tout champ complexe **avant** d'appeler les validateurs :
   la valeur vide, pourtant prescrite par `.env.example` en production, levait
   `JSONDecodeError: Expecting value: line 1 column 1`. Conséquence : boucle de
   redémarrage, migrations jamais exécutées, 0 table. Corrigé par
   `Annotated[list[str], NoDecode]` (commit `693827b`), comme `default_modules`
   juste en dessous le faisait déjà.
2. **Le bootstrap ne tourne pas en production.** `app/main.py` place
   `run_bootstrap_if_needed()` dans un bloc `if settings.debug:`. En production
   aucun compte n'est créé et `FIRST_ADMIN_*` n'a aucun effet au démarrage : il
   faut appeler la fonction explicitement (étape 4 du runbook). La route
   `/setup/admin` évoquée en commentaire n'existe pas dans le code.
3. **Upstream nginx périmé après recréation d'un conteneur.** nginx résout le
   nom de l'amont au chargement : recréer `backend` seul laisse `nginx` et
   `admin-nginx` pointer l'ancienne IP → **502**. Recréer les deux proxys dans
   le même appel : `docker compose up -d --no-deps --force-recreate nginx admin-nginx`.

## Reste à faire

- **Q-03 / E2** : liste d'IP sur la console (reportée après recette utilisateur).
- Vérifier l'exécution du renouvellement TLS aaPanel (échéance **05/03/2027**).
- Durcissement : fermer 20/21 (FTP) et 888, restreindre 10100, lier MariaDB à `127.0.0.1`.
- `ACCESS_TOKEN_EXPIRE_MINUTES=15` (arbitrage Q-04) est global à l'API : le
  passer à une autre valeur si l'ERP doit garder des sessions plus longues.
- Deux en-têtes sont émis en double (`X-Frame-Options`, `X-Content-Type-Options`)
  par le vhost aaPanel et par le conteneur — sans conséquence, à nettoyer si
  l'on veut un en-tête unique.

---

# Environnement de développement — aaPanel, 6 décembre 2026

Serveur **réinstallé** (aaPanel, Ubuntu 24.04.5) : aucun reste de l'ancien
déploiement Hestia. Accès dans `VPS Dev.txt` (ignoré par Git).

| | |
|---|---|
| Commit déployé | `123dd23` (dernier push, correctif `CORS_ORIGINS` inclus) |
| ERP | **https://erp-dev.groupeentrepriseaka.com** |
| Console | **https://erpadmin-dev.groupeentrepriseaka.com** |
| Code | `/opt/primemat` |
| Base | PostgreSQL en volume Docker — base **vierge**, bootstrap automatique |
| Contenu initial | *Groupe Entreprise AKA DEV* (`GEA`), siège `AG-01`, 9 rôles, 150 permissions |

## Historique : le port 8443 comme solution d'attente

`admin-dev.groupeentrepriseaka.com` était en NXDOMAIN au moment du déploiement,
alors que `erp-dev` pointait déjà et disposait d'un certificat Let's Encrypt.
Plutôt que d'installer une chaîne ACME parallèle pour un environnement de dev,
la console a d'abord été servie sur `https://erp-dev.groupeentrepriseaka.com:8443` :
un certificat s'applique à un **nom**, pas à un port, donc la réutilisation était
immédiate et valide — et deux origines distinctes côté navigateur, donc deux
`localStorage` séparés (sessions console et ERP indépendantes, Q-13).

Dès que `erpadmin-dev.groupeentrepriseaka.com` a été créé (site **et**
certificat émis via l'interface aaPanel), la bascule a consisté à :
1. ajouter l'extension de proxy vers `127.0.0.1:8091` sur le nouveau vhost ;
2. supprimer `primemat-admin-dev.conf` (le vhost 8443) ;
3. `ufw delete allow 8443/tcp`.

Le port 8443 est aujourd'hui **fermé** et le domaine dédié porte **son propre**
certificat (`CN=erpadmin-dev…`, Let's Encrypt, échéance 06/03/2027).

## Différences avec la production

| Réglage | Dev | Prod |
|---|---|---|
| `DEBUG` | **true** | false |
| `ENVIRONMENT` | development | production |
| Bootstrap | **automatique** au démarrage | manuel, une fois (§Runbook étape 4) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 60 | 15 (Q-04) |
| Certificats | un par domaine | un par domaine |


## Vérifications passées

| Contrôle | Résultat |
|---|---|
| Migrations | 16 upgrades → `product_agencies_20261205`, **98 tables** |
| Conteneurs | **9/9 Up** |
| HTTP → HTTPS | **301** sur les deux domaines |
| Pages | ERP `200 / GEA ERP` · console `200 / PrimeMat · Console` |
| Assets JS/CSS | **3/3 en 200** sur les deux domaines |
| API sans jeton | **401** sur les deux domaines |
| Connexion + indicateurs | jetons émis · `comptes=1, sites=1, rôles=10` · `150 permissions` |
| Certificats (TLS réel) | `CN=erp-dev…` et `CN=erpadmin-dev…`, Let's Encrypt, échéance **06/03/2027** |
| Port 8443 (ancienne solution) | **fermé** — vhost supprimé, règle `ufw` retirée |


## Fichiers créés sur le serveur

| Fichier | Rôle |
|---|---|
| `/opt/primemat/.env` + `backend/.env` | secrets de dev, `chmod 600`, hors dépôt |
| `…/vhost/nginx/extension/erp-dev.groupeentrepriseaka.com/primemat-proxy.conf` | ERP → `127.0.0.1:8090`, `location ^~ /` |
| `…/vhost/nginx/extension/erpadmin-dev.groupeentrepriseaka.com/primemat-proxy.conf` | console → `127.0.0.1:8091`, `location ^~ /` |
| pare-feu | **aucun ajout** — 80/443 uniquement |

Les deux domaines utilisent les vhosts générés par aaPanel (site + certificat
émis depuis l'interface) ; seul un fichier d'extension y est ajouté pour le
proxy. L'interface du panneau ne gère pas ces fichiers, mais elle ne les
supprime pas non plus : ils survivent à une modification des sites.


