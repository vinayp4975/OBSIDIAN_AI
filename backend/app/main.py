from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api.routes.analytics import router as analytics_router
from app.api.routes.audit import router as audit_router
from app.api.routes.auth import router as auth_router
from app.api.routes.connections import router as connections_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.dev_fixtures import router as dev_fixtures_router
from app.api.routes.executions import router as executions_router
from app.api.routes.health import router as health_router
from app.api.routes.incidents import router as incidents_router
from app.api.routes.ingest import router as ingest_router
from app.api.routes.investigations import router as investigations_router
from app.api.routes.monitoring import router as monitoring_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.organizations import router as organizations_router
from app.api.routes.recovery_plans import router as recovery_plans_router
from app.api.routes.runbooks import router as runbooks_router
from app.api.routes.safety import router as safety_router
from app.api.routes.services import router as services_router
from app.api.routes.simulator import router as simulator_router
from app.api.routes.system import router as system_router
from app.api.routes.verifications import router as verifications_router
from app.config.settings import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.middleware import configure_middleware
from app.database.session import reset_engine
from app.investigation.scheduler import investigation_scheduler
from app.monitoring.scheduler import monitoring_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await monitoring_scheduler.start()
    await investigation_scheduler.start()
    yield
    await investigation_scheduler.stop()
    await monitoring_scheduler.stop()
    reset_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="OBSIDIAN AI Backend",
        version="0.1.0",
        docs_url="/api/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    configure_middleware(application, settings)
    register_exception_handlers(application)

    application.include_router(health_router, prefix="/api")
    application.include_router(system_router, prefix="/api")
    application.include_router(auth_router, prefix="/api")
    application.include_router(organizations_router, prefix="/api")
    application.include_router(services_router, prefix="/api")
    application.include_router(incidents_router, prefix="/api")
    application.include_router(dashboard_router, prefix="/api")
    application.include_router(audit_router, prefix="/api")
    application.include_router(monitoring_router, prefix="/api")
    application.include_router(investigations_router, prefix="/api")
    application.include_router(connections_router, prefix="/api")
    application.include_router(ingest_router, prefix="/api")
    application.include_router(notifications_router, prefix="/api")
    application.include_router(runbooks_router, prefix="/api")
    application.include_router(recovery_plans_router, prefix="/api")
    application.include_router(safety_router, prefix="/api")
    application.include_router(executions_router, prefix="/api")
    application.include_router(verifications_router, prefix="/api")
    application.include_router(analytics_router, prefix="/api")
    application.include_router(simulator_router, prefix="/api")
    application.include_router(dev_fixtures_router, prefix="/api")

    return application


app = create_app()
