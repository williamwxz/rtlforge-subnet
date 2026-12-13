"""Live Interactive RTLForge Explorer Dashboard (FastAPI + self-contained SPA)."""

from rtlforge.dashboard.app import create_dashboard_app, main

__all__ = ["create_dashboard_app", "main"]
