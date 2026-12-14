"""Root ASGI entrypoint for platforms such as Vercel that auto-discover app.py."""

from src.app import app

__all__ = ["app"]
