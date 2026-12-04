"""
Views Package
"""

from app.views.web_mobile_view import router as web_router
from app.views.cli_view import run_cli

__all__ = ["web_router", "run_cli"]
