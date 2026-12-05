# ===========================================================================
#  Template Hestia — vhost de la CONSOLE D'ADMINISTRATION (HTTP)
# ===========================================================================
#  À déposer dans /usr/local/hestia/data/templates/web/nginx/ sous le nom
#  "primemat-admin.tpl" (le .stpl porte le HTTPS). Puis :
#      v-change-web-domain-proxy-tpl USER DOMAIN primemat-admin
#      v-rebuild-web-domain USER DOMAIN
#
#  Il proxifie vers `admin-nginx` (conteneur), publié sur 127.0.0.1:8091.
#  Le port 8091 n'entre en collision avec rien : 8080/8081/8443 = Apache Hestia,
#  8090 = nginx de l'ERP.
#
#  Différences assumées avec le template `erp` :
#   - pas d'en-têtes `Upgrade` : en production la console est servie en statique,
#     sans HMR ni SSE — inutile d'autoriser un tunnel ;
#   - `client_max_body_size 2m` : la console n'envoie aucun fichier ;
#   - la **liste d'IP** (Q-03) est incluse DANS `location /` : un `deny all` au
#     niveau `server` bloquerait aussi `/.well-known/acme-challenge/` et ferait
#     échouer le renouvellement Let's Encrypt.
#
#  Les en-têtes de sécurité (CSP, noindex, frame-ancestors…) ne sont pas répétés
#  ici : ils sont posés par `nginx/admin.conf` (conteneur), source unique, et
#  vérifiés par scripts/verify-admin-vhost.sh à travers ce proxy.
# ===========================================================================
server {
	listen      %ip%:%proxy_port%;
	server_name %domain_idn% %alias_idn%;
	error_log   /var/log/%web_system%/domains/%domain%.error.log error;

	include %home%/%user%/conf/web/%domain%/nginx.forcessl.conf*;

	# Fichiers cachés : refusés (sauf les challenges ACME)
	location ~ /\.(?!well-known\/) {
		deny all;
		return 404;
	}

	location / {
		# Liste d'IP optionnelle : fichier présent = restriction active.
		# Contenu type : d'abord les `allow`, puis `deny all;`.
		#
		# Le fichier NE DOIT PAS s'appeler `nginx.conf_*` : Hestia inclut déjà
		# ce motif au niveau `server`, et l'allowlist s'appliquerait alors aussi
		# à `/.well-known/acme-challenge/` — le renouvellement Let's Encrypt
		# échouerait. D'où le préfixe `primemat-admin-ipallow`.
		include %home%/%user%/conf/web/%domain%/primemat-admin-ipallow*;

		proxy_pass http://127.0.0.1:8091;
		proxy_http_version 1.1;
		proxy_set_header Host $host;
		proxy_set_header X-Real-IP $remote_addr;
		proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
		proxy_set_header X-Forwarded-Proto $scheme;
		proxy_read_timeout 120s;
		proxy_connect_timeout 10s;
		client_max_body_size 2m;
	}

	include %home%/%user%/conf/web/%domain%/nginx.conf_*;
}
