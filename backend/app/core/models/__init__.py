"""
Modèles SQLAlchemy du Core.

Exporte tous les modèles pour un import centralisé::

    from app.core.models import User, Company, Role
"""
from app.core.database import Base, TenantMixin  # noqa: F401
from app.core.models.agency_membership import UserAgency
from app.core.models.company import Agency, Company
from app.core.models.currency import Currency
from app.core.models.tax import Tax
from app.core.models.user import User, UserRole
from app.core.models.user_code import UserCode
from app.core.models.role import Permission, Role, RolePermission
from app.core.models.setting import Setting
from app.core.models.sequence import Sequence
from app.core.models.audit_log import AuditLog
from app.core.models.document_delivery import DocumentDelivery
from app.core.models.document_template import DocumentTemplate
from app.core.models.dunning_event import DunningEvent
from app.core.models.module_info import ModuleInfo
from app.core.models.relay import (
    Relay,
    RelayBalance,
    RelayConflict,
    RelayCounter,
    RelayLink,
    RelayOutbox,
    RelayRow,
)

__all__ = [
    "Base",
    "TenantMixin",
    "Company",
    "Agency",
    "UserAgency",
    "Currency",
    "Tax",
    "User",
    "UserRole",
    "UserCode",
    "Role",
    "Permission",
    "RolePermission",
    "Setting",
    "Sequence",
    "AuditLog",
    "DocumentDelivery",
    "DocumentTemplate",
    "DunningEvent",
    "ModuleInfo",
    "Relay",
    "RelayConflict",
    "RelayLink",
    "RelayBalance",
    "RelayCounter",
    "RelayOutbox",
    "RelayRow",
]
