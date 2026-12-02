from datetime import datetime, timezone
from fastapi import APIRouter
from app.database.session import check_database_health
from app.utils.responses import error_response, success_response

router = APIRouter(tags=["health"])


@router.get("/health")
def get_health():
    return success_response(
        {
            "service": "obsidian-backend",
            "status": "healthy",
            "version": "0.1.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


@router.get("/ready")
def get_ready():
    db_health = check_database_health()
    timestamp = datetime.now(timezone.utc).isoformat()

    if db_health["status"] == "healthy":
        return success_response(
            {
                "service": "obsidian-backend",
                "status": "ready",
                "checks": {
                    "database": db_health,
                },
                "timestamp": timestamp,
            }
        )

    return error_response(
        code="SERVICE_UNAVAILABLE",
        message="Required PostgreSQL dependency is not ready",
        status_code=503,
        details={
            "service": "obsidian-backend",
            "status": "not_ready",
            "checks": {
                "database": db_health,
            },
            "timestamp": timestamp,
        },
    )
