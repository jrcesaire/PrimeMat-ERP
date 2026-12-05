#!/usr/bin/env bash
# =============================================================================
#  Console d'administration — création du vhost Hestia (phase 9)
# =============================================================================
#  Ce script fait UNIQUEMENT ce qui touche Hestia : template, domaine, proxy,
#  certificat, liste d'IP, rechargement. Il suppose que la pile Docker tourne
#  déjà (`docker compose up -d admin-frontend admin-nginx`) et que
#  `127.0.0.1:8091` répond.
#
#  Usage :
#      # Sous-domaine du domaine par défaut de Hestia (DNS requis, cf. §16)
#      sudo ADMIN_HOST=admin.vmi3772999.contaboserver.net \
#           ./scripts/deploy-admin-vhost.sh
#
#      # Variante sans DNS à créer (nip.io résout automatiquement)
#      sudo ADMIN_HOST=admin.62.171.139.163.nip.io ./scripts/deploy-admin-vhost.sh
#
#      # Avec liste d'IP (Q-03)
#      sudo ADMIN_HOST=... ADMIN_ALLOW_IPS="82.64.10.20 90.12.3.4" \
#           ./scripts/deploy-admin-vhost.sh
#
#  Le script est **idempotent** : relancé, il ne recrée rien et se contente de
#  remettre le template, le certificat et la liste d'IP à jour.
# =============================================================================
set -euo pipefail

HESTIA=/usr/local/hestia/bin
HESTIA_USER="${HESTIA_USER:-user}"
ADMIN_HOST="${ADMIN_HOST:-}"
ADMIN_ALLOW_IPS="${ADMIN_ALLOW_IPS:-}"
REPO="${REPO:-/opt/primemat}"
LOCAL_PORT="${LOCAL_PORT:-8091}"

info() { printf '\033[1;34m[info]\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[ ok ]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[attn]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[err ]\033[0m %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "à lancer en root (sudo)."
[[ -n "$ADMIN_HOST" ]] || die "ADMIN_HOST est obligatoire (ex. admin.vmi3772999.contaboserver.net)."
[[ -x "$HESTIA/v-change-web-domain-proxy-tpl" ]] || die "binaires Hestia introuvables dans $HESTIA."

# --- 0. Préflight : la console tourne-t-elle derrière 8091 ? --------------- #
info "vérification du conteneur admin-nginx sur 127.0.0.1:${LOCAL_PORT}"
if ! curl -fsS -o /dev/null --max-time 5 "http://127.0.0.1:${LOCAL_PORT}/login"; then
    die "127.0.0.1:${LOCAL_PORT} ne répond pas — lancer d'abord :
     cd ${REPO} && docker compose up -d admin-frontend admin-nginx"
fi
ok "console joignable en local"

# --- 1. Template proxy ------------------------------------------------------ #
info "installation du template primemat-admin"
install -m 644 "${REPO}/nginx/hestia/primemat-admin.tpl" \
    /usr/local/hestia/data/templates/web/nginx/primemat-admin.tpl
install -m 644 "${REPO}/nginx/hestia/primemat-admin.stpl" \
    /usr/local/hestia/data/templates/web/nginx/primemat-admin.stpl
# `v-list-web-templates-proxy` ne liste RIEN sur certaines installations (même
# le template `erp` qui fonctionne n'y apparaît pas) : on vérifie donc les
# fichiers, puis l'affectation réelle un peu plus bas.
[[ -f /usr/local/hestia/data/templates/web/nginx/primemat-admin.tpl ]] \
    && [[ -f /usr/local/hestia/data/templates/web/nginx/primemat-admin.stpl ]] \
    || die "les fichiers de template ne sont pas en place."
ok "template installé"

# --- 2. Domaine ------------------------------------------------------------- #
if "$HESTIA/v-list-web-domain" "$HESTIA_USER" "$ADMIN_HOST" >/dev/null 2>&1; then
    info "domaine ${ADMIN_HOST} déjà présent — rien à créer"
else
    info "création du domaine ${ADMIN_HOST}"
    "$HESTIA/v-add-web-domain" "$HESTIA_USER" "$ADMIN_HOST" || die "création du domaine refusée."
fi

# --- 3. Bascule sur le template + reconstruction ---------------------------- #
info "bascule du reverse proxy vers 127.0.0.1:${LOCAL_PORT}"
"$HESTIA/v-change-web-domain-proxy-tpl" "$HESTIA_USER" "$ADMIN_HOST" primemat-admin
"$HESTIA/v-rebuild-web-domain" "$HESTIA_USER" "$ADMIN_HOST"
ok "vhost reconstruit"

# --- 4. Liste d'IP (optionnelle) ------------------------------------------- #
CONF_DIR="/home/${HESTIA_USER}/conf/web/${ADMIN_HOST}"
mkdir -p "$CONF_DIR"
if [[ -n "$ADMIN_ALLOW_IPS" ]]; then
    info "pose de la liste d'IP (Q-03) : ${ADMIN_ALLOW_IPS}"
    {
        echo "# Console d'administration — accès restreint (Q-03)."
        echo "# Généré par scripts/deploy-admin-vhost.sh le $(date -u +%Y-%m-%dT%H:%M:%SZ)."
        echo "# Nom volontairement hors du motif nginx.conf_* : celui-ci est inclus"
        echo "# par Hestia au niveau server, ce qui bloquerait les challenges ACME."
        for ip in $ADMIN_ALLOW_IPS; do
            echo "allow ${ip};"
        done
        echo "deny all;"
    } > "${CONF_DIR}/primemat-admin-ipallow.conf"
else
    if [[ -f "${CONF_DIR}/primemat-admin-ipallow.conf" ]]; then
        warn "liste d'IP existante conservée (relancer avec ADMIN_ALLOW_IPS= pour la retirer)"
    else
        warn "aucune liste d'IP : la console est ouverte à Internet (protection = mot de passe + admin:view)"
    fi
fi

# --- 5. Certificat Let's Encrypt ------------------------------------------- #
CERT="/home/${HESTIA_USER}/conf/web/${ADMIN_HOST}/ssl/${ADMIN_HOST}.crt"
info "certificat TLS pour ${ADMIN_HOST}"
if [[ -f "$CERT" ]]; then
    ok "certificat déjà en place — émission non relancée"
else
    if "$HESTIA/v-add-letsencrypt-domain" "$HESTIA_USER" "$ADMIN_HOST" "" no; then
        ok "certificat émis"
    else
        warn "échec Let's Encrypt — cause la plus fréquente : le nom ne résout pas encore."
        warn "  • vérifier : dig +short ${ADMIN_HOST}   (doit renvoyer l'IP du VPS)"
        warn "  • puis relancer ce script (idempotent)."
        warn "  ⚠ sans certificat, la redirection HTTPS et HSTS ne sont PAS posées."
    fi
fi

# HTTPS obligatoire dès qu'un certificat existe : sans cela, le vhost répond 200
# en clair sur :80 et le mot de passe peut transiter sans chiffrement. HSTS
# verrouille en plus le navigateur pour un an.
if [[ -f "$CERT" ]]; then
    "$HESTIA/v-add-web-domain-ssl-force" "$HESTIA_USER" "$ADMIN_HOST" >/dev/null 2>&1 \
        && ok "redirection HTTPS forcée"
    "$HESTIA/v-add-web-domain-ssl-hsts" "$HESTIA_USER" "$ADMIN_HOST" >/dev/null 2>&1 \
        && ok "HSTS activé"
fi

# --- 6. Contrôle de syntaxe + rechargement -------------------------------- #
info "contrôle de la configuration nginx"
nginx -t || die "configuration nginx invalide — ne pas recharger, corriger d'abord."
systemctl reload nginx
ok "nginx rechargé"

# --- 7. Bilan -------------------------------------------------------------- #
echo
ok "vhost prêt : https://${ADMIN_HOST}"
echo "  vérification complète : sudo ADMIN_HOST=${ADMIN_HOST} ./scripts/verify-admin-vhost.sh"
