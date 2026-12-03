"""Stage 12 final readiness check (non-mutating, no privileged dev-session creation)."""

import sys
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.config.settings import get_settings
from app.database.session import check_database_health, get_engine
from app.main import create_app


def main() -> int:
    settings = get_settings()
    if settings.is_dev_access_active():
        print("FAIL: Direct development access is still active.")
        return 1

    db_health = check_database_health()
    if db_health.get("status") != "healthy":
        print(f"FAIL: PostgreSQL database is not healthy: {db_health}")
        return 1

    engine = get_engine()
    if engine is None:
        print("FAIL: DATABASE_URL is not configured.")
        return 1

    with engine.connect() as conn:
        rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
    if not rev:
        print("FAIL: alembic_version table is empty; run npm run db:migrate.")
        return 1

    app = create_app()
    with TestClient(app) as client:
        st = client.get("/api/v1/system/status")
        if st.status_code != 200:
            print(f"FAIL: /api/v1/system/status returned {st.status_code}")
            return 1
        data = st.json()["data"]
        if data.get("devAccessEnabled") is not False:
            print("FAIL: system/status reports devAccessEnabled != False.")
            return 1

        dev_res = client.post("/api/v1/auth/dev-session", json={"workspace": "admin"})
        if dev_res.status_code not in (404, 405):
            print(f"FAIL: /api/v1/auth/dev-session is still reachable ({dev_res.status_code}).")
            return 1

        unauth = client.get("/api/v1/analytics/overview")
        if unauth.status_code != 401:
            print(f"FAIL: Protected endpoint /api/v1/analytics/overview returned {unauth.status_code} instead of 401.")
            return 1

    llm = settings.get_ai_configuration_status()
    smtp = settings.get_email_configuration_status()
    print(
        f"PASS: Stage 12 readiness verified "
        f"(PostgreSQL healthy, alembic={rev}, mandatory auth enforced, dev-session disabled, "
        f"LLM={llm['status']}, SMTP={smtp['status']})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
