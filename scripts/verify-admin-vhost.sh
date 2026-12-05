#!/usr/bin/env bash
# =============================================================================
#  Console d'administration — vérification du vhost (phase 9, T-9.5)
# =============================================================================
#  À lancer après deploy-admin-vhost.sh, et à rejouer après chaque
#  redéploiement. Chaque test affiche OK ou KO ; le script sort en erreur au
#  premier KO rencontré (à la fin, pour tout voir).
#
#  Usage :
#      sudo ADMIN_HOST=admin.vmi3772999.contaboserver.net \
#           ADMIN_IP=62.171.139.163 ./scripts/verify-admin-vhost.sh
#
#  `ADMIN_IP` permet de tester AVANT la propagation DNS : les requêtes sont
#  envoyées à l'IP avec l'en-tête Host du sous-domaine (`curl --resolve`).
# =============================================================================
set -uo pipefail

ADMIN_HOST="${ADMIN_HOST:-}"
ADMIN_IP="${ADMIN_IP:-}"
HESTIA_USER="${HESTIA_USER:-user}"

info() { printf '\033[1;34m[info]\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[ ok ]\033[0m %s\n' "$*"; }
ko()   { printf '\033[1;31m[ KO ]\033[0m %s\n' "$*"; FAILED=1; }

FAILED=0
[[ -n "$ADMIN_HOST" ]] || { echo "ADMIN_HOST est obligatoire." >&2; exit 2; }

RESOLVE=()
if [[ -n "$ADMIN_IP" ]]; then
    RESOLVE=(--resolve "${ADMIN_HOST}:443:${ADMIN_IP}" --resolve "${ADMIN_HOST}:80:${ADMIN_IP}")
fi

code() { curl -s -o /dev/null -w '%{http_code}' "${RESOLVE[@]}" "$@" || echo 000; }

info "hôte vérifié : ${ADMIN_HOST}${ADMIN_IP:+ (via ${ADMIN_IP})}"

# --- 1. Redirection HTTP → HTTPS ------------------------------------------- #
c=$(code "http://${ADMIN_HOST}/login")
[[ "$c" == "301" ]] && ok "HTTP redirige vers HTTPS (301)" || ko "HTTP ne redirige pas (code ${c})"

# --- 2. Page de connexion --------------------------------------------------- #
c=$(code "https://${ADMIN_HOST}/login")
[[ "$c" == "200" ]] && ok "page de connexion servie (200)" || ko "page de connexion en échec (code ${c})"

# --- 3. En-têtes de sécurité ------------------------------------------------ #
headers=$(curl -sSI "${RESOLVE[@]}" "https://${ADMIN_HOST}/login" || true)
expect_header() {
    local name="$1" needle="$2"
    if grep -qi "^${name}:.*${needle}" <<<"$headers"; then
        ok "en-tête ${name} présent"
    else
        ko "en-tête ${name} absent ou inattendu"
    fi
}
expect_header 'X-Robots-Tag' 'noindex'
expect_header 'X-Frame-Options' 'DENY'
expect_header 'X-Content-Type-Options' 'nosniff'
expect_header 'Referrer-Policy' 'no-referrer'
expect_header 'Content-Security-Policy' "frame-ancestors 'none'"

# --- 4. Indexation interdite ------------------------------------------------ #
robots=$(curl -sS "${RESOLVE[@]}" "https://${ADMIN_HOST}/robots.txt" || true)
grep -q 'Disallow: /' <<<"$robots" && ok "robots.txt interdit l'indexation" || ko "robots.txt inattendu"

# --- 5. API derrière le même proxy ----------------------------------------- #
c=$(code "https://${ADMIN_HOST}/api/v1/core/setup/status")
[[ "$c" == "200" ]] && ok "API /api/v1 joignable sur la même origine" || ko "API non joignable (code ${c})"

# --- 6. La console exige une habilitation ---------------------------------- #
c=$(code "https://${ADMIN_HOST}/api/v1/core/admin/overview")
[[ "$c" == "401" || "$c" == "403" ]] && ok "accès aux indicateurs refusé sans jeton (code ${c})" \
    || ko "l'API des indicateurs répond ${c} sans jeton — garde serveur à vérifier"

# --- 7. Certificat ------------------------------------------------------------ #
if [[ -n "$ADMIN_IP" ]]; then
    san=$(openssl s_client -servername "$ADMIN_HOST" -connect "${ADMIN_IP}:443" </dev/null 2>/dev/null \
        | openssl x509 -noout -text 2>/dev/null | grep -A1 'Alternative' || true)
    grep -q "DNS:${ADMIN_HOST}" <<<"$san" && ok "le certificat couvre ${ADMIN_HOST}" \
        || ko "le certificat ne couvre pas ${ADMIN_HOST}"
fi

# --- 8. Liste d'IP (état, pas un test) -------------------------------------- #
allow_file="/home/${HESTIA_USER}/conf/web/${ADMIN_HOST}/primemat-admin-ipallow.conf"
if [[ -f "$allow_file" ]]; then
    info "liste d'IP active :"
    grep -E '^(allow|deny)' "$allow_file" | sed 's/^/        /'
    info "test négatif à faire depuis une IP NON autorisée : attendu 403"
else
    info "aucune liste d'IP : la console est joignable depuis Internet"
fi

echo
if [[ $FAILED -eq 0 ]]; then
    ok "toutes les vérifications passent"
else
    ko "au moins une vérification a échoué"
fi
exit $FAILED
