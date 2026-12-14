"""WSGI entry point for production deployments (for example Gunicorn)."""
from .config import get_settings
from .storage.db import Storage
from .webapp import create_app

_settings = get_settings()
if not _settings.public_deploy:
    raise RuntimeError("Gunicorn entry point is for public deployments; set YTSC_PUBLIC_DEPLOY=true")
_base_storage = None if _settings.account_mode else Storage(_settings.db_path)
app = create_app(storage=_base_storage, settings=_settings)
