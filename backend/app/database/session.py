import time
from collections.abc import Generator
from typing import Any, Optional
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from app.config.settings import get_settings
from app.core.exceptions import AppError

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker] = None


def get_engine() -> Optional[Engine]:
    global _engine, _session_factory
    settings = get_settings()
    db_url = settings.sqlalchemy_database_url()
    if not db_url:
        return None

    if _engine is None:
        _engine = create_engine(
            db_url,
            pool_pre_ping=True,
            future=True,
        )
        _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def get_session_factory() -> Optional[sessionmaker]:
    if _session_factory is None:
        get_engine()
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    factory = get_session_factory()
    if factory is None:
        raise AppError(
            "PostgreSQL database is not configured",
            status_code=503,
            code="SERVICE_UNAVAILABLE",
        )
    db = factory()
    try:
        yield db
    finally:
        db.close()


def reset_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _session_factory = None


def check_database_health() -> dict[str, Any]:
    settings = get_settings()
    if not settings.database_url:
        return {
            "status": "unconfigured",
            "message": "DATABASE_URL is not configured",
        }

    engine = get_engine()
    if engine is None:
        return {
            "status": "unconfigured",
            "message": "SQLAlchemy engine is not initialized",
        }

    started_at = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        return {
            "status": "healthy",
            "latencyMs": latency_ms,
            "message": "PostgreSQL connection verified",
        }
    except Exception as exc:
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        first_line = str(exc).splitlines()[0] if str(exc) else "Database connectivity check failed"
        return {
            "status": "unhealthy",
            "latencyMs": latency_ms,
            "message": first_line,
        }
