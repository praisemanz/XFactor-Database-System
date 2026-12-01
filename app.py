"""Entry point for hosts that look for `app` at the repository root (Vercel)."""
from xfactor.web import create_app

app = create_app()
