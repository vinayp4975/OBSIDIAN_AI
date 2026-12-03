"""Verify Stage 2D/9B Development Access Mode configuration, DB readiness, and dev-session flows."""

import sys
from fastapi.testclient import TestClient
from app.config.settings import get_settings
from app.database.session import check_database_health
from app.main import create_app


def main() -> int:
    settings = get_settings()
    if settings.app_env != "development" or not settings.is_dev_access_active():
        print(
            f"FAIL: Development Access Mode is not active (APP_ENV={settings.app_env}, "
            f"DEV_ACCESS_ENABLED={settings.dev_access_enabled})."
        )
        return 1

    db_health = check_database_health()
    if db_health["status"] != "healthy":
        print(f"FAIL: PostgreSQL is not healthy: {db_health}")
        return 1

    with TestClient(create_app()) as client:
        st = client.get("/api/v1/system/status")
        if st.status_code != 200 or not st.json()["data"].get("devAccessEnabled"):
            print(f"FAIL: /api/v1/system/status did not report devAccessEnabled=True: {st.text}")
            return 1

        adm = client.post("/api/v1/auth/dev-session", json={"workspace": "admin"})
        if adm.status_code != 200 or adm.json()["data"]["user"]["role"] != "PROJECT_ADMIN":
            print(f"FAIL: Project Admin dev-session failed: {adm.status_code} {adm.text}")
            return 1

        cli = client.post("/api/v1/auth/dev-session", json={"workspace": "client"})
        if cli.status_code != 200 or cli.json()["data"]["user"]["role"] != "CLIENT_ADMIN":
            print(f"FAIL: Client Admin dev-session failed: {cli.status_code} {cli.text}")
            return 1

        orgs = cli.json()["data"]["organizations"]
        if not orgs or orgs[0]["org_key"] != settings.dev_org_key:
            print(f"FAIL: Client Admin dev-session did not select '{settings.dev_org_key}': {orgs}")
            return 1

    print("PASS: Development Access Mode verified (PostgreSQL healthy, admin & client dev sessions active).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
