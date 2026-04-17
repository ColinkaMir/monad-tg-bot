from fastapi import FastAPI

from app.api.routes import alert_rules, health, watches
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, debug=settings.app_debug)
    app.include_router(health.router)
    app.include_router(watches.router, prefix="/v1")
    app.include_router(alert_rules.router, prefix="/v1")
    return app


app = create_app()
