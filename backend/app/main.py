"""
Point d'entrée de l'application FastAPI.

Configure :
- le routeur API (`/api/v1`)
- l'authentification / ouverture de session
- Sentry
- Prometheus
- l'événement de démarrage / arrêt (init DB, modules)
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.api import api_router, include_module_routers
from app.core.config import settings
from app.core.database import close_db, init_db
from app.core.modules import ModuleRegistry
from app.core.relay import client as relay_client, state as relay_state, tracking  # noqa: F401
from app.core.relay.guard import relay_guard
from app.core.tenant import reset_tenant_context

logging.basicConfig(
    level=logging.INFO if settings.debug else logging.WARNING,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# Lifespan — initialise les composants au démarrage
# ------------------------------------------------------------------ #
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Démarrage de %s v%s", settings.app_name, settings.app_version)
    logger.info("Environnement : %s", settings.environment)

    # Initialise la base de données (création des tables en dev)
    if settings.debug:
        logger.info("Création des tables — mode développement")
        await init_db()
        # Bootstrap du premier compte admin (idempotent, dev)
        from app.core.services.seed_service import run_bootstrap_if_needed

        await run_bootstrap_if_needed()

    # Données de référence (devises). Indispensables au parcours de première
    # installation : `/setup/admin` valide la devise choisie AVANT toute autre
    # écriture, donc avant que le bootstrap ne la crée. Hors du bloc `debug` à
    # dessein — en production les tables viennent des migrations Alembic et le
    # bootstrap automatique est désactivé, les devises doivent exister quand
    # même. Idempotent.
    try:
        from app.core.services.seed_service import seed_reference_data

        await seed_reference_data()
    except Exception:  # pragma: no cover — défensif (DB indisponible)
        logger.exception("Peuplement des données de référence impossible")

    # Synchronisation add-only des permissions système : le bootstrap ne
    # tourne que sur une base vide, toute permission ajoutée après coup
    # (ex. les actions « delete » de la cascade de suppression) serait
    # absente des bases existantes. Idempotent, sans effet de bord.
    try:
        from app.core.services.seed_service import sync_system_permissions

        await sync_system_permissions()
    except Exception:  # pragma: no cover — défensif (DB indisponible)
        logger.exception("Synchronisation des permissions système impossible")

    # Structures de paie : le socle n'est semé qu'au bootstrap (base vide).
    # Sur une base existante, la liste déroulante du salarié serait sans option.
    # Idempotent, sans effet de bord.
    try:
        from app.core.services.seed_service import sync_payroll_defaults

        await sync_payroll_defaults()
    except Exception:  # pragma: no cover — défensif (DB indisponible)
        logger.exception("Synchronisation des structures de paie impossible")

    # Unités de mesure du catalogue : même logique — une base existante n'a pas
    # reçu le seed initial, et le formulaire produit a besoin d'options.
    try:
        from app.core.services.seed_service import sync_catalogue_defaults

        await sync_catalogue_defaults()
    except Exception:  # pragma: no cover — défensif (DB indisponible)
        logger.exception("Synchronisation des unités de mesure impossible")

    # Charge les modules activés
    registry = ModuleRegistry()
    await registry.load_modules()
    app.state.module_registry = registry
    logger.info("Modules chargés : %s", registry.list_active_modules())

    # Inclusion des routeurs des modules (purchases)
    include_module_routers(registry.list_active_modules())

    # Poste relais : échanges avec le serveur, tant que l'ERP tourne.
    relay_task = None
    if relay_state.is_relay():
        await relay_client.load_link()
        relay_task = asyncio.create_task(relay_client.run_forever())

    yield

    # Cleanup
    if relay_task:
        relay_task.cancel()
    await close_db()
    await registry.shutdown()
    logger.info("👋 Arrêt de l'application")


# ------------------------------------------------------------------ #
# Application
# ------------------------------------------------------------------ #
if settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        traces_sample_rate=0.2,
        profiles_sample_rate=0.1,
    )

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    # Sécurité : la doc interactive est TOUJOURS désactivée en production,
    # même si DOCS_ENABLED=true (protection défensive S-2).
    docs_url="/docs" if (settings.docs_enabled and settings.environment != "production") else None,
    redoc_url="/redoc" if (settings.docs_enabled and settings.environment != "production") else None,
    # Le schéma OpenAPI n'est pas exposé si la doc est désactivée
    openapi_url=(
        f"{settings.api_v1_prefix}/openapi.json"
        if (settings.docs_enabled and settings.environment != "production")
        else None
    ),
    lifespan=lifespan,
)

# Isolation multi-tenant — remise à zéro du contexte à chaque requête.
#
# Les ContextVar sont portées par la tâche asyncio : sans remise à zéro, le
# contexte d'une requête pourrait survivre à la suivante (client ASGI partagé,
# serveur mono-worker) et filtrer les données du mauvais établissement. Ce
# middleware garantit un contexte « neutre » à l'entrée et à la sortie.
@app.middleware("http")
async def tenant_context_isolation(request, call_next):  # noqa: ANN001
    reset_tenant_context()
    try:
        return await call_next(request)
    finally:
        reset_tenant_context()


# Poste relais : refuse les actions qu'il ne sait pas renvoyer au serveur.
app.middleware("http")(relay_guard)

# CORS — origines explicites (jamais `*` avec allow_credentials)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Le frontend lit le nom du rapport (« Devis - DEV-000019.pdf ») pour
    # nommer le fichier enregistré, et le total de pagination des listes :
    # en-têtes exposés au JS en cross-origin.
    expose_headers=["Content-Disposition", "X-Total-Count"],
)

# Routes
app.include_router(api_router, prefix=settings.api_v1_prefix)

# Fichiers téléversés (logos, photos produits) : le stockage local renvoie des
# URL `/files/<clé>` ; sans ce montage, elles répondraient 404. nginx proxifie
# `/files/` vers le backend. Un stockage S3/MinIO reste possible en parallèle.
from app.core.storage.local import LocalStorage  # noqa: E402

_local_storage = LocalStorage()
app.mount(
    "/files",
    StaticFiles(directory=_local_storage.base_path),
    name="files",
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Endpoint de santé."""
    return {"status": "healthy", "app": settings.app_name}


@app.get("/")
async def root() -> dict[str, str]:
    """Point d'accueil."""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
    }
