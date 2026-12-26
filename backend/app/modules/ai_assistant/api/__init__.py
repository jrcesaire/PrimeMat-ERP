"""Routeurs API du module Assistant IA."""
from app.modules.ai_assistant.api import ai_settings, quote_requests

routers = [quote_requests.router, ai_settings.router]

__all__ = ["ai_settings", "quote_requests", "routers"]
