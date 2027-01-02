"""
Routeurs API du Core.

Regroupe tous les routeurs du module Core, chacun sous son propre
sous-préfixe pour éviter les conflits de routes dynamiques.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.core.api.auth import router as auth_router
from app.core.api.display_backgrounds import router as display_backgrounds_router
from app.core.api.setup import router as setup_router
from app.core.api.users import router as users_router
from app.core.api.agencies import router as agencies_router
from app.core.api.companies import router as companies_router
from app.core.api.notifications import router as notifications_router
from app.core.api.relay import router as relay_router
from app.core.api.roles import router as roles_router
from app.core.api.settings import router as settings_router
from app.core.api.system import router as system_router
from app.core.api.admin import router as admin_router

router = APIRouter()

# Auth (préfixe /auth — correspond au frontend: /auth/login, /auth/me, ...)
router.include_router(auth_router, prefix="/auth", tags=["auth"])

# Sous-ressources du Core
router.include_router(users_router, prefix="/users", tags=["users"])
router.include_router(agencies_router, prefix="/agencies", tags=["agencies"])
router.include_router(companies_router, prefix="/companies", tags=["companies"])
router.include_router(roles_router, prefix="/roles", tags=["roles"])
# Avant `/settings/{key}`, qui capterait ces routes.
router.include_router(
    display_backgrounds_router, prefix="/settings/backgrounds", tags=["settings"]
)
router.include_router(settings_router, prefix="/settings", tags=["settings"])
# Notifications (préfixe "/notifications" — état des canaux d'envoi)
router.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
# System (préfixe "/system" — /modules, /currencies, /taxes)
router.include_router(system_router, prefix="/system", tags=["system"])
# Setup — configuration initiale (premier lancement, endpoints publics)
router.include_router(setup_router, prefix="/setup", tags=["setup"])
# Postes relais : ERP d'une succursale sans internet
router.include_router(relay_router, prefix="/relay", tags=["relay"])
# Console d'administration — backoffice séparé, gardé par ``admin:view``
router.include_router(admin_router, prefix="/admin", tags=["admin"])
