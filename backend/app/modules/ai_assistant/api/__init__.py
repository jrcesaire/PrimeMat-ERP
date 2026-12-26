"""Routeurs API du module Assistant IA."""
from app.modules.ai_assistant.api import quote_requests

routers = [quote_requests.router]

__all__ = ["quote_requests", "routers"]
