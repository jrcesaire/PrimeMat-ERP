# Déploiement ERP PrimeMat sur VPS — runbook

> **Statut : validé en conditions réelles** sur un VPS Contabo
> (`vmi3772999.contaboserver.net`) le 28/11/2026.
> Serveur : Ubuntu 24.04, 4 vCPU, 8 Go RAM, 96 Go disque, HestiaCP (nginx 80/443).
>
> Ce document décrit **la méthode fonctionnelle complète**, dans l'ordre, avec
> les commandes réellement exécutées, les pièges rencontrés et leurs correctifs.
> Objectif : rejouer le déploiement sur le serveur définitif sans perte de temps.
>
> ⚠️ Aucun mot de passe réel n'est écrit ici : les secrets sont générés sur le
> serveur et stockés dans `/root/erp-secrets.env` (chmod 600).

---

## 1. Architecture retenue

Le port 80/443 est déjà tenu par HestiaCP. L'ERP est donc servi par un nginx
interne (conteneur), publié **uniquement sur la boucle locale**, et Hestia joue
le rôle de reverse proxy public avec le certificat Let's Encrypt.

```
Internet
   │  https://<domaine>  (Hestia nginx, TLS Let's Encrypt)
   ▼
Hestia nginx  (0.0.0.0:80 / :443)
   │  proxy_pass http://127.0.0.1:8090   ← template proxy « erp »
   ▼
erp-nginx (conteneur, 127.0.0.1:8090 → 80)
   ├── /api/  → erp-backend:8000   (FastAPI + Alembic)
   ├── /files/→ erp-backend:8000   (fichiers téléversés)
   ├── /ws/   → erp-backend:8000   (websocket)
   └── /      → erp-frontend:3000  (Next.js)
        │
        ├── erp-db    :5432  (PostgreSQL 16, volume)
        ├── erp-redis :6379  (Redis 7, volume)
        ├── erp-worker       (Celery)
        └── erp-beat         (Celery beat, planning dans le volume)
```

Ports à retenir :

| Service | Écoute | Exposition |
|---|---|---|
| Hestia nginx | `62.171.139.163:80/443` | publique |
| Hestia Apache (backend des vhosts) | `:8080`, `:8443`, `127.0.0.1:8081` | local |
| Panneau Hestia | `:8083` | publique |
| **erp-nginx** | `127.0.0.1:8090` | locale (proxy Hestia) |
| Console MinIO (optionnelle) | `127.0.0.1:9001` | locale |

> **Ne jamais publier l'ERP sur 80/443/8080/8081** : ces ports sont occupés par
> Hestia. Le choix de `8090` est volontaire (8080/8081/8443 = Apache de Hestia).

---

## 2. Inventaire du serveur (avant toute action)

```bash
head -5 /etc/os-release           # Ubuntu 24.04
nproc                             # 4
free -h                           # 7,8 Gi
df -h /                           # 96 Go
ss -tlnp | head -25               # 80/443 nginx, 8080/8443/8081 apache, 8083 panneau
command -v docker || echo "docker absent"
git --version
/usr/local/hestia/bin/v-list-web-domains user plain
```

Résultat attendu : Docker **absent** (installation à faire), Hestia présent avec
un domaine par défaut (`vmi3772999.contaboserver.net`) déjà en HTTPS.

---

## 3. Installation de Docker (une seule fois)

```bash
export DEBIAN_FRONTEND=noninteractive
curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
sh /tmp/get-docker.sh
systemctl enable --now docker
docker --version          # ex. 29.10.1
docker compose version    # ex. v5.8.1
```

Vérification : `docker info --format '{{.ServerVersion}} {{.Driver}}'`.

> Le script officiel ajoute une source APT ; l'avertissement « Target Packages
> configured multiple times » (docker.list + docker.sources) est bénin.

---

## 4. Récupération du code

Répertoire de référence : **`/opt/primemat`**.

### 4.1 Depuis GitHub (dépôt public)

```bash
git clone --depth 1 https://github.com/jrcesaire/PrimeMat-ERP /opt/primemat
cd /opt/primemat && git log --oneline -1
```

### 4.2 Si le code local contient des correctifs non poussés

Le dépôt GitHub peut être en retard sur l'arbre de travail local. Méthode
utilisée : cloner puis **écraser** avec une archive du poste de développement
(sans `node_modules`, `.next`, `.git`, bases locales ni secrets).

```powershell
# Poste Windows — préparation de l'archive
$src = 'D:\Travail\Projets\JR\ERP Matériaux de Construction'
$dst = "$env:TEMP\erp-stage"
robocopy $src $dst /E /XD .git node_modules .next .swc __pycache__ `
  .pytest_cache .ruff_cache logs backups .idea .vscode `
  /XF .env .env.local *.db '*.db.bak*' '*.xml' 'jrcesaire-*.md' `
      '_build_out.txt' 'test_out.txt' '*.pyc' 'tsconfig.tsbuildinfo'
Remove-Item "$dst\backend\resources\generated" -Recurse -Force -ErrorAction SilentlyContinue
Compress-Archive -Path "$dst\*" -DestinationPath "$env:TEMP\erp-deploy.zip" -Force
```

Puis (SFTP/`scp`), sur le serveur :

```bash
unzip -o /tmp/erp-deploy.zip -d /opt/primemat
rm -f /tmp/erp-deploy.zip
mkdir -p /opt/primemat/backend/resources/uploads /opt/primemat/backend/resources/generated
chown -R 1000:1000 /opt/primemat/backend/resources
```

> `chown 1000:1000` est **indispensable** : les conteneurs backend/worker/beat
> tournent avec l'UID 1000 (`appuser`) et doivent écrire dans le volume
> `resources` (téléversements, PDF générés, planning Celery).


---

## 5. Configuration (secrets et variables)

### 5.1 Génération des secrets sur le serveur

```bash
umask 077
SECRET_KEY=$(openssl rand -base64 48 | tr -d '\n')
PG_PASS=$(openssl rand -hex 24)
ADMIN_PASS=$(openssl rand -base64 12 | tr -d '\n/+=')

cat > /root/erp-secrets.env <<EOF
SECRET_KEY=$SECRET_KEY
POSTGRES_PASSWORD=$PG_PASS
ADMIN_EMAIL=admin@gea.ci
ADMIN_PASSWORD=$ADMIN_PASS
EOF
chmod 600 /root/erp-secrets.env
```

### 5.2 `/opt/primemat/.env` (racine — lu par docker compose)

```bash
cd /opt/primemat
printf 'POSTGRES_PASSWORD=%s\n' "$PG_PASS" > .env
chmod 600 .env
```

> `docker-compose.yml` utilise `${POSTGRES_PASSWORD}` pour le service `db`.
> `PG_PASS` est en hexadécimal : aucun `$` à échapper.

### 5.3 `/opt/primemat/backend/.env` (lu par FastAPI et Celery)

```bash
. /root/erp-secrets.env
cat > /opt/primemat/backend/.env <<EOF
# Production — généré le $(date -u +%Y-%m-%dT%H:%M:%SZ)
DEBUG=false
ENVIRONMENT=production
DOCS_ENABLED=false
SECRET_KEY=$SECRET_KEY
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
REFRESH_TOKEN_EXPIRE_DAYS=7
JWT_ISSUER=erp-materiaux

# Base PostgreSQL du conteneur db
# NOTE : docker-compose.yml surcharge cette valeur via `environment`
#        (voir §6.1). Garder les deux alignées : base `erp_db`, driver `psycopg`.
DATABASE_URL=postgresql+psycopg://erp_user:$POSTGRES_PASSWORD@db:5432/erp_db

# Redis / Celery
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

# Même origine derrière Hestia : aucun CORS nécessaire

# Stockage local dans le volume monté (pas de S3 pour l'instant)
LOCAL_STORAGE_PATH=/app/resources/uploads
S3_ENDPOINT_URL=
S3_ACCESS_KEY=
S3_SECRET_KEY=
S3_BUCKET_NAME=
S3_REGION=

# Divers
SENTRY_DSN=
EMAIL_ENABLED=false
MAIL_DRY_RUN=true
DOCUMENT_SEND_ASYNC=false
WHATSAPP_MODE=disabled
PUBLIC_LINKS_ENABLED=false
DEFAULT_MODULES=core,catalogue,crm,sales,stock,purchases,delivery,invoicing,payments,finance,reporting,accounting,payroll
EOF
chmod 600 /opt/primemat/backend/.env
```

> **Pièges**
> - **Ne pas** ajouter `CORS_ORIGINS=` (chaîne vide) : Pydantic refuse de parser
>   une liste vide et le backend crashe au démarrage. On l'**omet** totalement.
> - La base s'appelle **`erp_db`** (utilisateur `erp_user`) — c'est le nom défini
>   dans `docker-compose.yml`, il doit être repris partout (psql, pg_dump).
> - Le bloc `environment` du service `backend` **surcharge** `backend/.env` :
>   `DATABASE_URL` y est réécrite en `postgresql+psycopg://…`. Les deux valeurs
>   doivent donc rester identiques, sinon l'application et Alembic ne voient pas
>   la même base.
> - Le mot de passe PostgreSQL doit être **identique** dans `.env` (racine,
>   service `db`) et dans l'URL de connexion (`backend/.env` + compose).

---

## 6. Correctifs de code indispensables (déjà intégrés au dépôt)

Ces points ont bloqué le déploiement ; ils sont corrigés dans l'arbre de travail.
Si vous repartez d'un commit antérieur, **vérifiez-les un par un**.

| # | Fichier | Problème | Correctif |
|---|---|---|---|
| 1 | `nginx/nginx.conf` | `gzip_prox_min_responses` n'existe pas → nginx redémarre en boucle | directive supprimée |
| 2 | `frontend/Dockerfile` | `next build` échoue sans `node_modules` (pages `'use client'` + `export const metadata`) | `COPY package*.json` + `npm ci` avant le code, build multi-étapes |
| 3 | `frontend/.dockerignore` | absent → `.env.local` (API sur `localhost:8000`) embarqué dans l'image | fichier ajouté (exclut `.env*`, `.next`, `node_modules`) |
| 4 | `backend/Dockerfile` | `python:3.12-slim` : Chromium/Playwright et `libpq` manquants | base **`python:3.12-slim-bookworm`**, deps système, `PLAYWRIGHT_BROWSERS_PATH=/ms-playwright` |
| 5 | `backend/requirements.txt` | pins inexistants (`pyphen`, `cssselect2`), versions introuvables (`aioboto3`, `dropbox`, `google-api-python-client`), conflit `boto3` | versions valides (`aioboto3==12.4.0`, `dropbox==12.2.5`, `google-api-python-client==2.159.0`) ou suppression ; `kombu==5.4.2` |
| 6 | `backend/app/main.py` | `/files/...` renvoyait 404 | montage `StaticFiles` sur `LOCAL_STORAGE_PATH` |
| 7 | migrations Alembic | `CREATE TYPE` des ENUM absents → `UndefinedObject: type taxregime does not exist` | `ENUM(..., create_type=False)` + `DO $$ ... CREATE TYPE` idempotent |
| 8 | migration `product_attributes` | tables `product_properties` / `product_property_values` manquantes | tables créées dans la migration |
| 9 | migration `document_addresses_invoice_edit` | `revision` > 32 caractères → `alembic_version.version_num` trop court | revision raccourcie en `invoice_edit_20261127` |
| 10 | `backend/app/tasks/pos_session_tasks.py` | `AsyncSessionLocal` importé au mauvais endroit → crash du worker | import corrigé depuis `app.core.database` |
| 11 | `docker-compose.yml` | ports publiés sur `0.0.0.0` (conflits Hestia), beat sans volume, MinIO systématique | voir §6.1 |
| 12 | `backend/app/core/storage/local.py`, `backend/app/core/database.py` | chemins/URL mal résolus en conteneur | normalisation ajoutée |
| 13 | migration `product_variants_20261128` (nouvelle) | tables `product_variants` / `product_variant_properties` jamais créées → `GET` **et** `POST /catalogue/products` en **500** (`relation "product_variants" does not exist`) | migration idempotente créant les 2 tables + index |
| 14 | `backend/app/modules/catalogue/services/product_service.py` | `company_id` jamais posé sur le produit **sans catégorie** → `NotNullViolation: null value in column "company_id"` (500) | `payload["company_id"] = company_id` après résolution du tenant |

> Les points 13 et 14 sont les deux causes du symptôme « impossible d'ajouter
> un produit » constaté en ligne. Ils se cumulaient : l'erreur 500 de la liste
> masquait celle de la création.


### 6.1 Extrait `docker-compose.yml` (points sensibles)

```yaml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: erp_db
      POSTGRES_USER: erp_user
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes: [postgres_data:/var/lib/postgresql/data]
    healthcheck: { test: ["CMD-SHELL", "pg_isready -U erp_user"], interval: 10s, retries: 5 }
    restart: unless-stopped

  minio:                       # optionnel, non démarré sans `--profile s3`
    profiles: ["s3"]
    image: minio/minio:latest
    ports: ["127.0.0.1:9001:9001"]

  backend:
    build: { context: ./backend }
    env_file: [./backend/.env]
    environment:
      - DATABASE_URL=postgresql+psycopg://erp_user:${POSTGRES_PASSWORD}@db:5432/erp_db
      - LOCAL_STORAGE_PATH=/app/resources/uploads
    volumes: [./backend/resources:/app/resources]
    depends_on: { db: { condition: service_healthy }, redis: { condition: service_started } }
    restart: unless-stopped

  worker:
    build: { context: ./backend }
    command: celery -A celery_worker.celery_app worker --loglevel=info --concurrency=2
    volumes: [./backend/resources:/app/resources]
    restart: unless-stopped

  beat:
    build: { context: ./backend }
    command: >
      celery -A celery_worker.celery_app beat --loglevel=info
      -s /app/resources/celerybeat-schedule
    volumes: [./backend/resources:/app/resources]   # OBLIGATOIRE (droit d'écriture)
    restart: unless-stopped

  frontend:
    build:
      context: ./frontend
      args: { NEXT_PUBLIC_API_URL: "/api/v1" }   # même origine, pas de CORS
    restart: unless-stopped

  nginx:
    image: nginx:1.27-alpine
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - ./backend/resources/uploads:/var/www/files:ro
    ports: ["127.0.0.1:8090:80"]        # boucle locale uniquement
    restart: unless-stopped
```

> Sans volume sur `beat`, Celery beat meurt en boucle :
> `Permission denied: '/app/resources/celerybeat-schedule'` (le répertoire
> `/app/resources` appartient à root dans l'image). `docker compose restart`
> ne suffit pas — il faut `docker compose up -d beat` pour recréer le conteneur
> avec le volume.

---

## 7. Construction des images

```bash
cd /opt/primemat
docker compose config >/dev/null && echo "compose valide"

# Build en arrière-plan (12–20 min au premier lancement, ~5–8 min ensuite)
nohup docker compose build > /root/build.log 2>&1 &
echo $! > /root/build.pid

# Suivi
tail -f /root/build.log
```

Durées/taille constatées sur le VPS : backend ≈ 4–6 min (~1,6 Go avec Chromium),
frontend ≈ 3–4 min (~700 Mo).

> `backend`, `worker` et `beat` utilisent le même contexte de build mais
> produisent **trois images distinctes** : après une modification du code
> Python, rebuilder les trois (`docker compose build backend worker beat`),
> sinon le worker/beat continuent d'exécuter l'ancien code.

```bash
docker images | grep erp-materiaux   # 3 images attendues
df -h /                              # ~20 Go utilisés après build
```

---

## 8. Démarrage et vérifications

```bash
cd /opt/primemat
docker compose up -d                 # démarre db, redis, backend, worker, beat, frontend, nginx
docker compose ps                    # tout « Up », db « healthy »

# Migrations — IMPORTANT : `python -m alembic`, jamais `alembic` seul
# (le binaire installé n'ajoute pas /app au sys.path → ModuleNotFoundError: app)
docker compose exec -T backend python -m alembic current   # -> head
docker compose exec -T backend python -m alembic heads

# Santé applicative
curl -s http://127.0.0.1:8090/health                  # {"status":"healthy",...}
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/          # 200
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/api/v1/core/setup/status

# Logs utiles
docker compose logs --tail=50 backend
docker compose logs --tail=50 worker beat
```

Attendu : aucun conteneur en `Restarting`. Si `beat` boucle → §6.1 (volume).

---

## 9. Initialisation applicative (entreprise, comptes, admin)

L'application expose un assistant (`/setup`) et deux endpoints d'amorçage.
Méthode scriptable utilisée sur le VPS :

```bash
. /root/erp-secrets.env
API=http://127.0.0.1:8090/api/v1

# 1) État de l'installation
curl -s $API/core/setup/status
# -> {"needs_admin":true,"needs_company":true,...}

# 2) Création de l'administrateur
curl -s -X POST $API/core/setup/admin -H 'Content-Type: application/json' -d "{
  \"email\":\"$ADMIN_EMAIL\",
  \"password\":\"$ADMIN_PASSWORD\",
  \"full_name\":\"Administrateur\"
}"

# 3) Jeton
TOKEN=$(curl -s -X POST $API/core/auth/login -H 'Content-Type: application/json' \
  -d "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}" \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["access_token"])')
echo "$TOKEN" > /root/erp-token.txt && chmod 600 /root/erp-token.txt

# 4) Création de l'entreprise (code court utilisé au login)
curl -s -X POST $API/core/setup/company \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "name":"Groupe Entreprise AKA - GEA",
  "code":"GEA",
  "country":"CI",
  "currency":"XOF",
  "tax_id":"CI-0000000000",
  "phone":"+225 00 00 00 00 00",
  "email":"contact@gea.ci",
  "address":"Abidjan, Côte d Ivoire"
}'
```

### 9.1 Profil entreprise obligatoire (sinon 409)

Tant que la fiche est incomplète, les écritures renvoient
`409 {"detail":{"code":"company_incomplete"}}`. Compléter :

```bash
curl -s -X PUT $API/core/company -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{
  "legal_name":"GEA SARL","trade_name":"GEA",
  "tax_id":"CI-0000000000","rccm":"CI-ABJ-2020-B-00000",
  "phone":"+225 00 00 00 00 00","email":"contact@gea.ci",
  "address_line1":"Abidjan","city":"Abidjan","country":"CI",
  "currency_code":"XOF","fiscal_year_start_month":1
}'
curl -s $API/core/setup/status    # company_complete: true
```

### 9.2 Données de base

L'amorçage crée le plan comptable **SYSCOHADA** (≈ 1 411 comptes), les
séquences de numérotation, les modules et les rôles. Vérification :

```bash
docker compose exec -T db psql -U erp_user -d erp_db \
  -c "select count(*) from accounts;"          # 1411 (plan SYSCOHADA)
docker compose exec -T db psql -U erp_user -d erp_db \
  -c "select code, name from companies;"       # GEA / Groupe Entreprise AKA - GEA
```

> Les identifiants générés sont consignés dans `/root/erp-credentials.txt`
> (chmod 600). **Ne jamais** les committer.

---

## 10. Exposition publique via HestiaCP (reverse proxy + TLS)

### 10.1 Créer le template proxy `erp`

Hestia lit les templates dans `/usr/local/hestia/data/templates/web/nginx/`.
Un template = un fichier `.tpl` (HTTP) + un `.stpl` (HTTPS).

```bash
cat > /usr/local/hestia/data/templates/web/nginx/erp.tpl <<'EOF'
server {
	listen      %ip%:%proxy_port%;
	server_name %domain_idn% %alias_idn%;
	error_log   /var/log/%web_system%/domains/%domain%.error.log error;

	include %home%/%user%/conf/web/%domain%/nginx.forcessl.conf*;

	location ~ /\.(?!well-known\/) {
		deny all;
		return 404;
	}

	location / {
		proxy_pass http://127.0.0.1:8090;
		proxy_http_version 1.1;
		proxy_set_header Host $host;
		proxy_set_header X-Real-IP $remote_addr;
		proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
		proxy_set_header X-Forwarded-Proto $scheme;
		proxy_set_header Upgrade $http_upgrade;
		proxy_set_header Connection "upgrade";
		proxy_read_timeout 300s;
		proxy_connect_timeout 10s;
		client_max_body_size 20m;
	}

	include %home%/%user%/conf/web/%domain%/nginx.conf_*;
}
EOF

cat > /usr/local/hestia/data/templates/web/nginx/erp.stpl <<'EOF'
server {
	listen      %ip%:%proxy_ssl_port% ssl;
	server_name %domain_idn% %alias_idn%;
	error_log   /var/log/%web_system%/domains/%domain%.error.log error;

	ssl_certificate     %ssl_pem%;
	ssl_certificate_key %ssl_key%;

	if ($anti_replay = 307) { return 307 https://$host$request_uri; }
	if ($anti_replay = 425) { return 425; }

	include %home%/%user%/conf/web/%domain%/nginx.hsts.conf*;

	location ~ /\.(?!well-known\/) {
		deny all;
		return 404;
	}

	location / {
		proxy_pass http://127.0.0.1:8090;
		proxy_http_version 1.1;
		proxy_set_header Host $host;
		proxy_set_header X-Real-IP $remote_addr;
		proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
		proxy_set_header X-Forwarded-Proto $scheme;
		proxy_set_header Upgrade $http_upgrade;
		proxy_set_header Connection "upgrade";
		proxy_read_timeout 300s;
		proxy_connect_timeout 10s;
		proxy_ssl_server_name on;
		client_max_body_size 20m;
	}

	include %home%/%user%/conf/web/%domain%/nginx.conf_*;
}
EOF

chmod 644 /usr/local/hestia/data/templates/web/nginx/erp.*
/usr/local/hestia/bin/v-list-web-templates-proxy user | grep -w erp   # doit apparaître
```

> `%ip%` + `%proxy_port%` = 80, `%proxy_ssl_port%` = 443, `%ssl_pem%`/`%ssl_key%`
> pointent vers le certificat du domaine. Ne **pas** mettre `listen 443 ssl`
> en dur : Hestia gère les IP multiples.

### 10.2 Alias + bascule du domaine sur le template

```bash
H=/usr/local/hestia/bin
U=user
D=vmi3772999.contaboserver.net

# Alias (le premier n'est valable que si le DNS existe, cf. §10.4)
$H/v-add-web-domain-alias $U $D gea-erp.vmi3772999.contaboserver.net no
$H/v-add-web-domain-alias $U $D gea-erp.62.171.139.163.nip.io no

# Bascule du reverse proxy sur l'ERP
$H/v-change-web-domain-proxy-tpl $U $D erp
$H/v-rebuild-web-domain $U $D
```

### 10.3 Vérification de la configuration générée

```bash
H=/usr/local/hestia/bin; U=user; D=vmi3772999.contaboserver.net
$H/v-list-web-domain $U $D plain | grep -iE 'PROXY|ALIAS'
grep -n 'server_name\|proxy_pass' /home/$U/conf/web/$D/nginx.conf \
  /home/$U/conf/web/$D/ssl/$D.conf
openssl x509 -in /home/$U/conf/web/$D/ssl/$D.pem -noout -text | grep -A2 'Alternative'
nginx -t
```

Attendu :
- `server_name vmi3772999.contaboserver.net gea-erp.vmi3772999.contaboserver.net gea-erp.62.171.139.163.nip.io;`
- `proxy_pass http://127.0.0.1:8090;` (HTTP **et** HTTPS)
- `ALIAS` renseigné, `PROXY=erp`

### 10.4 Certificat Let's Encrypt incluant l'alias

```bash
# Le certificat initial ne contient que le domaine principal.
H=/usr/local/hestia/bin; U=user; D=vmi3772999.contaboserver.net
$H/v-add-letsencrypt-domain $U $D "gea-erp.62.171.139.163.nip.io" no

# Contrôle du SAN
openssl x509 -in /home/$U/conf/web/$D/ssl/$D.crt -noout -text | grep -A2 'Alternative'
# DNS:gea-erp.62.171.139.163.nip.io, DNS:vmi3772999.contaboserver.net
```

> **DNS obligatoire pour un alias** : le challenge HTTP-01 doit atteindre le
> serveur. `gea-erp.<ip>.nip.io` résout automatiquement (pas de zone à créer).
> `gea-erp.vmi3772999.contaboserver.net` **exige** un enregistrement
> `A gea-erp → 62.171.139.163` chez le registrar / la zone Contabo, sinon le
> navigateur renverra une erreur TLS (certificat absent pour ce nom) et
> l'émission Let's Encrypt échouera.

---

## 11. Recette fonctionnelle (à rejouer après chaque déploiement)

### 11.1 Couche réseau / proxy

```bash
IP=62.171.139.163
D=vmi3772999.contaboserver.net
A=gea-erp.62.171.139.163.nip.io

# HTTP : redirection forcée vers HTTPS
curl -s -o /dev/null -w 'http  main -> %{http_code}\n' -H "Host: $D" "http://$IP/"   # 301
curl -s -o /dev/null -w 'http  nip  -> %{http_code}\n' -H "Host: $A" "http://$IP/"   # 301

# HTTPS avec validation réelle du certificat
curl -s -o /dev/null -w 'https main -> %{http_code}\n' --resolve "$D:443:$IP" "https://$D/"   # 200
curl -s -o /dev/null -w 'https nip  -> %{http_code}\n' --resolve "$A:443:$IP" "https://$A/"   # 200

# API derrière le proxy
curl -s --resolve "$D:443:$IP" "https://$D/api/v1/core/setup/status"
# {"needs_admin":false,"needs_company":false,"company_complete":true,
#  "company_name":"Groupe Entreprise AKA - GEA","company_code":"GEA","currency_code":"XOF"}
```

### 11.2 Depuis un poste extérieur (validation DNS + TLS + proxy)

```powershell
Invoke-WebRequest -Uri 'https://vmi3772999.contaboserver.net/login' -UseBasicParsing |
  Select-Object StatusCode, @{n='Taille';e={$_.Content.Length}}
# 200 / ~17 Ko

Invoke-WebRequest -Uri 'https://gea-erp.62.171.139.163.nip.io/login' -UseBasicParsing |
  Select-Object StatusCode
# 200
```

### 11.3 Parcours métier complet (API publique)

```powershell
$base = 'https://vmi3772999.contaboserver.net/api/v1'
$login = Invoke-RestMethod -Method Post -Uri "$base/core/auth/login" -ContentType 'application/json' `
  -Body (@{ email='admin@gea.ci'; password='<MOT_DE_PASSE>'; company_code='GEA' } | ConvertTo-Json)
$h = @{ Authorization = "Bearer $($login.access_token)" }

$partners = Invoke-RestMethod -Uri "$base/crm/partners"       -Headers $h
$quotes   = Invoke-RestMethod -Uri "$base/sales/quotes"       -Headers $h
$invoices = Invoke-RestMethod -Uri "$base/invoicing/invoices" -Headers $h
"clients=$($partners.Count) devis=$($quotes.Count) factures=$($invoices.Count)"

# Devis → confirmation → facture
$body = @{
  partner_id = 1; tax_percent = 18
  lines = @(@{ description='Ciment 50 kg'; quantity=100; unit='sac'; unit_price=9500 })
} | ConvertTo-Json -Depth 6
$q = Invoke-RestMethod -Method Post -Uri "$base/sales/quotes" -Headers $h -ContentType 'application/json' -Body $body
"devis $($q.reference) total=$($q.amount_total)"

$conf = Invoke-RestMethod -Method Post -Uri "$base/sales/quotes/$($q.id)/confirm" -Headers $h
$inv  = Invoke-RestMethod -Method Post -Uri "$base/sales/quotes/$($q.id)/invoice" -Headers $h
"facture $($inv.reference) total=$($inv.amount_total)"

# Édition d'un brouillon (ne doit pas modifier la facture déjà émise)
$edit = Invoke-RestMethod -Method Patch -Uri "$base/invoicing/invoices/$($inv.id)" -Headers $h `
  -ContentType 'application/json' -Body (@{ lines = @(@{ description='Ciment 50 kg'; quantity=100; unit='sac'; unit_price=8900 }) } | ConvertTo-Json -Depth 6)
"total modifié=$($edit.amount_total)"

# PDF + fichiers statiques
$pdf = Invoke-WebRequest -Uri "$base/invoicing/invoices/$($inv.id)/print" -Headers $h -UseBasicParsing
"PDF HTTP $($pdf.StatusCode) / $($pdf.RawContentLength) octets / magic=$([Text.Encoding]::ASCII.GetString($pdf.Content[0..4]))"
```

**Résultats obtenus sur le VPS (référence)** :

| Étape | Attendu | Constaté |
|---|---|---|
| Login public | 200 + jeton | OK (`admin@gea.ci`) |
| Devis 100 sacs × 9 500 + TVA 18 % | total `1 121 000` | OK |
| Confirmation devis | statut `confirmed` | OK |
| Génération facture | total identique au devis | OK |
| Édition du brouillon | total recalculé, facture émise intacte | OK |
| PDF facture | `%PDF-`, ~94 Ko | OK |
| `/files/...` | 200 | OK |

> Les totaux dépendent de la TVA et des remises paramétrées. Le test de
> référence du déploiement utilisait 12 620 → 11 800 (édition) ; l'important est
> la **cohérence** devis / facture / PDF.

### 11.4 Interface web

1. Ouvrir `https://vmi3772999.contaboserver.net` → redirection `/login`.
2. Se connecter avec `admin@gea.ci` / mot de passe de `/root/erp-credentials.txt`
   et le code entreprise `GEA`.
3. Vérifier : tableau de bord, liste clients, création d'un devis, aperçu PDF,
   téléchargement du PDF (bouton), page Paramètres → Entreprise.

### 11.5 Catalogue — création de produit (régression à surveiller)

Le catalogue dépend de deux choses qui ont déjà cassé en production : les tables
de variantes (§6 n°13) et le `company_id` à la création (§6 n°14). Test rapide :

```bash
# 1) la liste doit répondre 200 (sinon : tables de variantes manquantes)
curl -s -o /dev/null -w 'GET  products -> %{http_code}\n' \
  -H "Authorization: Bearer $TOKEN" "$API/catalogue/products"     # 200

# 2) création sans catégorie (exerce le tenant par défaut)
curl -s -X POST "$API/catalogue/products" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Test sans catégorie","selling_price":1000}'        # 201
```

Dans l'interface : `Catalogue → Nouveau produit`, saisir un nom, **choisir une
catégorie** (obligatoire côté formulaire, message « Choisissez une catégorie. »),
un prix, puis « Créer le produit » → redirection vers la fiche du produit créé.

> Supprimer ensuite les produits de test (`DELETE /catalogue/products/<id>`)
> pour ne pas polluer le catalogue réel.

---

## 12. Exploitation courante

### 12.1 Commandes du quotidien

```bash
cd /opt/primemat
docker compose ps                      # état
docker compose logs -f --tail=100 backend
docker compose logs -f --tail=50 worker beat nginx
docker compose restart backend worker beat
docker compose up -d --force-recreate backend    # après changement d'env
docker stats --no-stream
```

Redémarrage complet du serveur : Docker est activé au boot
(`systemctl is-enabled docker`) et tous les services sont en
`restart: unless-stopped` → la pile remonte seule.

### 12.2 Mise à jour de l'application

```bash
cd /opt/primemat
cp -a backend/resources /root/backup-resources-$(date +%F)   # fichiers utilisateurs
git pull                                   # ou déposer la nouvelle archive
docker compose build backend frontend
docker compose up -d                       # recrée ce qui a changé
docker compose exec -T backend python -m alembic upgrade head
curl -s http://127.0.0.1:8090/health
```

> Toujours **sauvegarder la base avant** une mise à jour contenant des
> migrations (voir 12.3).

### 12.3 Sauvegardes

```bash
mkdir -p /root/backups
# Base
docker compose exec -T db pg_dump -U erp_user -d erp_db -Fc \
  > /root/backups/erp_db-$(date +%F-%H%M).dump

# Fichiers (PDF, pièces jointes) — volume bind
tar czf /root/backups/resources-$(date +%F).tgz -C /opt/primemat/backend resources

# Rotation simple : conserver 14 jours
find /root/backups -type f -mtime +14 -delete
```

Restauration :

```bash
docker compose stop backend worker beat
docker compose exec -T db dropdb   -U erp_user --if-exists erp_db
docker compose exec -T db createdb -U erp_user erp_db
docker compose exec -T db pg_restore -U erp_user -d erp_db --no-owner < /root/backups/<fichier>.dump
docker compose start backend worker beat
```

Automatisation conseillée : cron quotidien 02:00 + copie hors serveur (rclone/S3).

### 12.4 Certificat et proxy

```bash
/usr/local/hestia/bin/v-list-letsencrypt-log user       # journal ACME
/usr/local/hestia/bin/v-check-letsencrypt-domain user vmi3772999.contaboserver.net
systemctl list-timers | grep -i hestia                   # renouvellement auto
```

Le renouvellement est assuré par Hestia ; l'alias est conservé si
`v-add-letsencrypt-domain` a été appelé avec le SAN.

---

## 13. Dépannage — symptôme → cause → correctif

| Symptôme | Cause | Correctif |
|---|---|---|
| `erp-nginx` en `Restarting`, log `unknown directive "gzip_prox_min_responses"` | directive inexistante | la supprimer de `nginx/nginx.conf` puis `docker compose up -d nginx` |
| Build frontend : `Module not found` / erreur `'use client'` + `export const metadata` | `node_modules` absent, deps non installées avant `next build` | `package*.json` + `npm ci` avant `COPY . .` |
| Frontend appelle `http://localhost:8000` en production | `.env.local` embarqué dans l'image | `.dockerignore` excluant `.env*`, rebuild avec `NEXT_PUBLIC_API_URL=/api/v1` |
| Backend `Restarting` : `libpq.so.5: cannot open shared object` / Chromium manquant | image `-slim` sans deps système | base `bookworm` + `apt-get install libpq5 libpq-dev ...`, `PLAYWRIGHT_BROWSERS_PATH` |
| `pip install` : `No matching distribution found for pyphen==...` | pins inexistants | corriger/supprimer les pins (§6) |
| Migration : `UndefinedObject: type taxregime does not exist` | ENUM jamais créés sur PostgreSQL | `DO $$ CREATE TYPE ... $$` + `create_type=False` |
| Migration : `value too long for type character varying(32)` | identifiant de révision Alembic > 32 car. | revision courte (`invoice_edit_20261127`) |
| Migration : `relation "product_properties" does not exist` | tables oubliées | créer les 2 tables dans la migration |
| Worker : `ImportError: cannot import name 'AsyncSessionLocal'` | import au mauvais module | importer depuis `app.core.database` |
| Worker/beat : `AttributeError` kombu / redis | incompatibilité Celery↔kombu | `kombu==5.4.2` |
| `beat` boucle : `Permission denied: '/app/resources/celerybeat-schedule'` | service `beat` sans volume `resources` (dir root dans l'image) | ajouter le volume **puis** `docker compose up -d beat` |
| `/files/...` → 404 | `StaticFiles` non monté | monter `LOCAL_STORAGE_PATH` dans `main.py` |
| Backend refuse de démarrer : erreur de parsing `CORS_ORIGINS` | variable présente mais vide | supprimer la ligne de `backend/.env` |
| Erreurs CORS dans la console navigateur | API appelée sur une autre origine | servir le front et l'API sous le **même** domaine (proxy) |
| Écriture métier : `409 company_incomplete` | profil entreprise incomplet | compléter via `PUT /core/company` (§9.1) |
| `docker compose up` : `bind: address already in use` | port déjà pris par Hestia/Apache | publier uniquement `127.0.0.1:8090` |
| Hestia ne liste pas `erp` dans les templates | droits/extension du fichier | `chmod 644 .../nginx/erp.tpl erp.stpl` |
| HTTPS : `NET::ERR_CERT_COMMON_NAME_INVALID` sur l'alias | certificat sans SAN | `v-add-letsencrypt-domain ... "<alias>"` |
| Alias injoignable | pas d'enregistrement DNS | créer `A gea-erp → <IP>` ou utiliser nip.io |
| 502 Bad Gateway via Hestia | conteneur `erp-nginx` arrêté | `docker compose up -d nginx` ; tester `curl 127.0.0.1:8090/health` |
| `GET`/`POST /catalogue/products` → 500 `relation "product_variants" does not exist` | tables de variantes jamais créées | `docker compose exec -T backend python -m alembic upgrade head` (migration `product_variants_20261128`) |
| `POST /catalogue/products` → 500 `null value in column "company_id"` | produit créé sans catégorie : tenant non posé | correctif §6 n°14 (`payload["company_id"] = company_id`) |
| `alembic` → `ModuleNotFoundError: No module named 'app'` | binaire console hors `sys.path` | toujours `python -m alembic …` |
| Modification du code Python sans effet après `up -d` | `backend`, `worker` et `beat` ont **chacun** leur image | `docker compose build backend worker beat` puis `up -d` |

---

## 14. Sécurité et recommandations avant la mise en production réelle

| Sujet | Action |
|---|---|
| Accès root | **Changer le mot de passe** fourni par l'hébergeur, créer une clé SSH, désactiver `PasswordAuthentication` |
| Pare-feu | Vérifier `ufw`/Hestia : n'ouvrir que 22, 80, 443, 8083 (panneau) ; 8090 reste en local |
| Panneau Hestia | Restreindre l'accès à 8083 par IP, activer 2FA |
| Secrets | `/root/erp-secrets.env`, `/opt/primemat/.env`, `backend/.env`, `erp-credentials.txt` en `chmod 600` ; jamais dans Git |
| Next.js | **à jour** : `next@15.5.29` (l'avis qui visait 15.1.3 est levé) ; reste un `postcss` embarqué corrigible seulement en Next 16 — décision consignée dans le plan d'administration |
| Console d'administration | Second vhost `admin.<domaine>` : **liste d'IP** (§16.4), `CORS_ORIGINS` **vide** (même origine), journaux nginx séparés (`admin.access.log`) |
| Mot de passe admin ERP | Le remplacer après la recette (`PATCH /core/users/<id>` ou UI) |
| Sauvegardes | cron quotidien + copie hors site (le disque du VPS n'est pas une sauvegarde) |
| Journalisation | Envisager `SENTRY_DSN` et la rotation des logs Docker (`max-size`) |
| TLS | Vérifier le renouvellement Hestia, garder `forcessl` actif |
| Données de recette | Supprimer les devis/factures de test avant l'ouverture aux utilisateurs |
| Domaine définitif | Remplacer `vmi3772999...` par le vrai domaine client, relancer §10.2 → §10.4 |

> Les tests de recette ont créé des documents de démonstration (client + devis +
> facture). Ils sont identifiables par leur libellé `Test ...` et peuvent être
> supprimés depuis l'interface ou via `DELETE /api/v1/...` avant la production.

---

## 15. Récapitulatif express (checklist de redéploiement)

À dérouler dans l'ordre sur un serveur neuf, sans rien sauter :

1. **Inventaire** : `nproc`, `free -h`, `df -h`, `ss -tlnp` → confirmer 80/443 pris par Hestia.
2. **Docker** : `curl -fsSL https://get.docker.com | sh` puis `systemctl enable --now docker`.
3. **Code** : `git clone … /opt/primemat` (ou archive du poste, §4.2).
4. **Droits** : `mkdir -p backend/resources/{uploads,generated} && chown -R 1000:1000 backend/resources`.
5. **Secrets** : `/root/erp-secrets.env` → `.env` racine → `backend/.env` (§5).
6. **Correctifs** : vérifier la liste §6 (tous doivent déjà être dans le code).
7. **Build** : `docker compose build` (10–20 min).
8. **Démarrage** : `docker compose up -d` + `docker compose ps` (aucun `Restarting`).
9. **Migrations** : `docker compose exec -T backend python -m alembic current` → head.
10. **Amorçage** : `/core/setup/admin` → login → `/core/setup/company` → `PUT /core/company`.
11. **Proxy Hestia** : templates `erp.tpl`/`erp.stpl` → alias → `v-change-web-domain-proxy-tpl … erp` → `v-rebuild-web-domain`.
12. **TLS** : `v-add-letsencrypt-domain <user> <domaine> "<alias>"` → contrôler le SAN.
13. **Recette** : §11.1 → §11.4 (réseau, login, devis→facture, PDF, `/files`, UI).
14. **Console d'admin** : `docker compose up -d admin-frontend admin-nginx` → §16.2 (`deploy-admin-vhost.sh`) → §16.3 (`verify-admin-vhost.sh`) → allowlist §16.4.
15. **Exploitation** : sauvegardes §12.3, mot de passe root, pare-feu, DNS définitif.

### Fichiers concernés par les correctifs (à committer ensemble)

```
docker-compose.yml
nginx/nginx.conf
frontend/Dockerfile
frontend/.dockerignore
backend/Dockerfile
backend/requirements.txt
backend/app/main.py
backend/app/core/database.py
backend/app/core/storage/local.py
backend/app/tasks/pos_session_tasks.py
backend/app/modules/catalogue/services/product_service.py
backend/alembic/versions/2026-11-28_1400_product_variants_20261128.py
backend/alembic/versions/2026-10-18_1200_xxxx_add_tax_regime_.py
backend/alembic/versions/2026-11-06_1000_chart_of_accounts_20261106.py
backend/alembic/versions/2026-11-10_1200_product_attributes_20261110.py
backend/alembic/versions/2026-11-27_1000_document_addresses_invoice_edit_20261127.py
```

### Emplacements utiles sur le serveur

| Chemin | Contenu |
|---|---|
| `/opt/primemat` | application (compose, code, ressources) |
| `/opt/primemat/.env` | mot de passe PostgreSQL (compose) |
| `/opt/primemat/backend/.env` | configuration FastAPI/Celery |
| `/opt/primemat/backend/resources/uploads` | fichiers & PDF générés |
| `/root/erp-secrets.env` | secrets générés (600) |
| `/root/erp-credentials.txt` | identifiants applicatifs (600) |
| `/root/erp-token.txt` | jeton admin de recette (600) |
| `/root/build.log` | journal de build |
| `/usr/local/hestia/data/templates/web/nginx/erp.{tpl,stpl}` | template proxy |
| `/home/user/conf/web/<domaine>/` | vhosts générés par Hestia |

---

## 16. Console d'administration — second vhost `admin.<domaine>`

La console est un **frontend séparé** (Next.js, port 3000 dans son conteneur),
servi par son propre nginx publié sur `127.0.0.1:8091`, puis exposé par un
**second vhost Hestia**. Elle ne partage ni l'origine, ni la session, ni les
journaux de l'ERP — mais elle consomme la **même API** et les **mêmes comptes**.

### 16.1 Le point bloquant : le nom doit résoudre

Le sous-domaine se crée comme **domaine web Hestia distinct** (un alias
pointerait vers l'ERP, pas vers la console). Il lui faut donc un enregistrement
DNS qui pointe vers le VPS :

| Cible | DNS à créer | Remarque |
|---|---|---|
| `admin.vmi3772999.contaboserver.net` | `A admin → 62.171.139.163` dans la zone de `vmi3772999.contaboserver.net` | dépend de l'accès à la zone chez l'hébergeur ; **sans cet enregistrement, Let's Encrypt échouera** (le challenge HTTP-01 doit joindre le nom) |
| `admin.62.171.139.163.nip.io` | aucun | `nip.io` résout `*.<ip>.nip.io` vers l'IP — c'est déjà la méthode employée pour l'ERP (§10.2) |

Contrôle avant tout :

```bash
dig +short admin.vmi3772999.contaboserver.net   # doit renvoyer 62.171.139.163
```

Tant que la commande ne renvoie rien, le vhost **existera** (Hestia le crée
sans DNS) mais le certificat échouera : relancer le script après création de la
zone. Le HTTP fonctionnera entre-temps.

### 16.2 Déploiement (script idempotent)

```bash
cd /opt/primemat

# 1. Les conteneurs d'abord — le vhost proxifie vers 8091
docker compose up -d admin-frontend admin-nginx
docker compose ps admin-frontend admin-nginx        # aucun "Restarting"
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8091/login   # 200

# 2. Le vhost
sudo ADMIN_HOST=admin.vmi3772999.contaboserver.net bash scripts/deploy-admin-vhost.sh
```

Le script fait, dans cet ordre, et **sans jamais masquer un échec** :

1. préflight : `127.0.0.1:8091` répond (sinon il s'arrête avec la commande à lancer) ;
2. installation de `nginx/hestia/primemat-admin.{tpl,stpl}` dans
   `/usr/local/hestia/data/templates/web/nginx/` ;
3. création du domaine web s'il n'existe pas (`v-add-web-domain`) ;
4. bascule sur le template proxy + `v-rebuild-web-domain` ;
5. liste d'IP optionnelle (§16.4) ;
6. certificat Let's Encrypt (`v-add-letsencrypt-domain`) — un échec est
   signalé avec la cause probable et la conduite à tenir, le script continue ;
7. `nginx -t` **avant** tout rechargement, puis `systemctl reload nginx`.

### 16.3 Vérification

```bash
sudo ADMIN_HOST=admin.vmi3772999.contaboserver.net ADMIN_IP=62.171.139.163 \
     bash scripts/verify-admin-vhost.sh
```

Neuf contrôles, dont : redirection HTTP → HTTPS, en-têtes de sécurité
(`X-Robots-Tag`, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, CSP avec
`frame-ancestors 'none'`), `robots.txt` en `Disallow: /`, API joignable sur la
même origine, et **refus `401/403` de `/core/admin/overview` sans jeton** — la
garde est serveur, pas seulement une redirection d'écran.

`ADMIN_IP` permet de tester **avant** la propagation DNS : les requêtes partent
vers l'IP avec l'en-tête `Host` du sous-domaine.

### 16.4 Liste d'IP (Q-03)

L'allowlist vit dans un fichier inclus **à l'intérieur du `location /`** du
template, et non au niveau `server` : un `deny all` global bloquerait aussi
`/.well-known/acme-challenge/` et ferait échouer les renouvellements.

```bash
sudo ADMIN_HOST=admin.vmi3772999.contaboserver.net \
     ADMIN_ALLOW_IPS="82.64.10.20 90.12.3.4" bash scripts/deploy-admin-vhost.sh
```

Le fichier produit est
`/home/user/conf/web/<hôte>/primemat-admin-ipallow.conf` :

```nginx
allow 82.64.10.20;
allow 90.12.3.4;
deny all;
```

> Le nom du fichier **n'est pas** `nginx.conf_admin_ipallow.conf` à dessein :
> Hestia inclut déjà `nginx.conf_*` au niveau `server`. Un fichier portant ce
> motif verrait son `deny all` s'appliquer aussi à
> `/.well-known/acme-challenge/`, et le renouvellement du certificat échouerait
> au bout de 90 jours — panne différée, donc invisible au déploiement.

Sans ce fichier, la console est joignable depuis Internet : la protection reste
le mot de passe **et** la permission `admin:view`. C'est un choix assumé —
l'allowlist protège d'une surface d'attaque, elle ne remplace pas
l'authentification.

### 16.5 Dépannage

| Symptôme | Cause | Correctif |
|---|---|---|
| `502 Bad Gateway` sur `admin.…` | conteneur `admin-nginx` arrêté, ou 8091 non publié | `docker compose ps`, `ss -tlnp \| grep 8091` |
| Page de l'**ERP** sur `admin.…` | le domaine a été créé en **alias** du domaine principal | créer un domaine web distinct, refaire §16.2 |
| Échec Let's Encrypt | DNS absent (§16.1) | créer l'enregistrement, relancer le script |
| `403` depuis votre poste | allowlist active sans votre IP | ajouter l'IP, relancer §16.4 |
| CORS / « Network Error » à la connexion | `CORS_ORIGINS` renseigné côté API | en production la console est en **même origine** : laisser `CORS_ORIGINS` **vide** |

> En production, `NEXT_PUBLIC_API_URL=/api/v1` (relatif) est injecté **au build**
> par `docker-compose.yml` : le navigateur appelle toujours `admin.<domaine>/api`.
> Changer d'API impose donc de **reconstruire** l'image `admin-frontend`, pas
> seulement de redémarrer.

### 16.6 Ce que le premier déploiement réel a appris

Déploiement effectué le 2026-12-05 sur `62.171.139.163`. Quatre pièges, tous
invisibles avant d'exécuter :

| Piège | Symptôme | Correctif appliqué |
|---|---|---|
| `nginx/admin.conf` commençait par un docstring Python (`"""`) | `nginx: [emerg] unexpected """` → conteneur en `Restarting` | commentaires `#` |
| `npm run start` écoutait `3100` (port de dev) | `502` du vhost qui proxifie vers `3000` | `next start -p 3000` |
| `worker` et `beat` ont des **images distinctes** | `build backend admin-frontend` les laisse sur l'ancien code | `docker compose build backend worker beat admin-frontend` |
| `v-list-web-templates-proxy` ne liste **rien** | le script concluait à tort que le template manquait | vérification par fichiers + `proxy_pass` généré |
| **Les proxys nginx gardent l'IP de l'upstream résolue au démarrage** | après recréation des deux frontends, les **vhosts s'échangent** : `admin.…` sert l'ERP (`<title>GEA ERP</title>`, `robots.txt` → 404) et inversement ; `verify-admin-vhost.sh` tombe à 10/11 sur « robots.txt inattendu » | recréer **aussi** `nginx` et `admin-nginx` (`docker compose up -d --no-deps --force-recreate nginx admin-nginx`) : ils re-résolvent les noms et les vhosts repartent sur la bonne application |

> Le dernier piège est le plus vicieux : il ne produit **aucune erreur** dans les
> logs, seulement un échange silencieux d'applications. Un `nginx` laissé « Up
> 47 hours » pendant que ses upstreams sont recréés est un proxy qui pointe vers
> des adresses recyclées par Docker — c'est-à-dire, souvent, vers l'autre
> application. Contrôle immédiat qui ne trompe pas : le `<title>` de `/login` et
> le `robots.txt` de chaque vhost.

**Ordre de déploiement qui a fonctionné** (application plusieurs phases en
retard) :

```bash
# 0. sauvegarde (dump + .env + vhosts + compose)
docker compose exec -T db pg_dump -U erp_user -d erp_db </dev/null | gzip > /root/backup-$(date +%F)/erp_db.sql.gz

# 1. code (archive tar sans node_modules ni .env)
# 2. images — les QUATRE services backend
docker compose build backend worker beat admin-frontend

# 3. migrations avec l'image neuve, SANS arrêter le backend en service
docker compose run -T --rm --no-deps --entrypoint python backend -m alembic upgrade head </dev/null

# 4. recréation — upstreams ET proxys dans le même appel
docker compose up -d --no-deps backend worker beat frontend admin-frontend nginx admin-nginx

# 5. vhost + TLS
ADMIN_HOST=... bash scripts/deploy-admin-vhost.sh
ADMIN_HOST=... ADMIN_IP=62.171.139.163 bash scripts/verify-admin-vhost.sh
```

> **`</dev/null` sur chaque `docker compose exec`/`run`** : un script transmis
> par `ssh … 'bash -s'` voit son stdin consommé par le conteneur — les
> instructions suivantes ne sont alors **jamais exécutées**, sans message
> d'erreur. Symptôme vécu : la sauvegarde se fait, puis le script « s'arrête »
> juste après.


> **Self-test sur le serveur** : `/etc/hosts` mappe `vmi3772999.contaboserver.net`
> sur `127.0.0.1`, où nginx **n'écoute pas** (il est lié à l'IP publique). Un
> `curl https://vmi3772999...` lancé *depuis le VPS* renvoie donc `000` — ce
> n'est pas une panne. Tester avec `--resolve ...:443:62.171.139.163` ou depuis
> l'extérieur.









