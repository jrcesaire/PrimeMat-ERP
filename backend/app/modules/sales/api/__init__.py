"""Routeurs API du module Ventes."""
from app.modules.sales.api import (
    routes_pos_fund_movement,
    routes_pos_session,
    routes_pos_settings,
    quote_share,
    sales,
    web_requests,
)

routers = [
    sales.router,
    routes_pos_session.router,
    routes_pos_fund_movement.router,
    routes_pos_settings.router,
    quote_share.router,
    web_requests.router,
]

__all__ = [
    "sales",
    "routes_pos_fund_movement",
    "routes_pos_session",
    "routes_pos_settings",
    "quote_share",
    "web_requests",
    "routers",
]