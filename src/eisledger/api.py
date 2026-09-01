from __future__ import annotations

from .application import create_app
from .config import Settings
from .service import EisledgerService

settings = Settings.from_env()
service = EisledgerService(settings)
app = create_app(settings, service)
