"""Repeatable authenticated bootstrap script connecting NOVA STORE to OBSIDIAN AI via supported APIs.

Never inserts fake database rows directly. Authenticates with a genuine Client Admin account.
"""

import getpass
import os
from pathlib import Path
import httpx
from dotenv import dotenv_values

_ROOT = Path(__file__).resolve().parents[1]
_ENV_PATH = _ROOT / ".env"


def bootstrap_connection() -> None:
    env = dotenv_values(_ENV_PATH)
    obs_api = env.get("OBSIDIAN_API_BASE_URL", "http://127.0.0.1:5000/api/v1").rstrip("/")
    mon_tok = env.get("NOVA_INTEGRATION_MONITORING_TOKEN", "nova_mon_local_dev_token")
    rec_tok = env.get("NOVA_INTEGRATION_RECOVERY_TOKEN", "nova_rec_local_dev_token")
    sim_tok = env.get("NOVA_SIMULATOR_TOKEN", "nova_sim_local_dev_token")

    client_email = os.environ.get("OBSIDIAN_CLIENT_EMAIL") or env.get("OBSIDIAN_CLIENT_EMAIL")
    client_password = os.environ.get("OBSIDIAN_CLIENT_PASSWORD") or env.get("OBSIDIAN_CLIENT_PASSWORD")
    if not client_email:
        client_email = input("OBSIDIAN Client Admin Email: ").strip()
    if not client_password:
        client_password = getpass.getpass("OBSIDIAN Client Admin Password: ")

    with httpx.Client(timeout=10.0, trust_env=False) as client:
        # 1. Authenticate with genuine Client Admin credentials
        sess = client.post(f"{obs_api}/auth/login", json={"email": client_email, "password": client_password})
        if sess.status_code != 200:
            raise RuntimeError(f"Failed to authenticate Client Admin: {sess.status_code} {sess.text}")
        csrf = sess.json()["data"]["csrf_token"]
        headers = {"X-CSRF-Token": csrf}

        # 2. Test Advanced Connect against NOVA STORE Integration Service (port 8001)
        payload = {
            "application_name": "NOVA STORE",
            "website_url": "http://127.0.0.1:5174",
            "integration_api_url": "http://127.0.0.1:8001",
            "connection_credential": mon_tok,
            "recovery_credential": rec_tok,
            "simulator_credential": sim_tok,
            "environment_name": "nova-sandbox",
            "environment_type": "demonstration",
        }
        test_resp = client.post(f"{obs_api}/connections/advanced/test", json=payload, headers=headers)
        test_resp.raise_for_status()
        discovered = test_resp.json()["data"]
        print(
            f"Discovery verified: {len(discovered['discovered_services'])} services, "
            f"{len(discovered['discovered_dependencies'])} dependencies"
        )

        # 3. Confirm connection and obtain scoped inbound_ingestion_key
        conf_resp = client.post(f"{obs_api}/connections/advanced/confirm", json=payload, headers=headers)
        conf_resp.raise_for_status()
        conf_data = conf_resp.json()["data"]
        ingest_key = conf_data["inbound_ingestion_key"]
        print(f"Connection confirmed (id={conf_data['connection']['id']}), services_synced={conf_data['services_synced']}")

        # 4. Persist OBSIDIAN_INGEST_KEY into demo-environment/.env for webhooks, heartbeats, and logs
        lines = _ENV_PATH.read_text(encoding="utf-8").splitlines()
        updated = False
        new_lines = []
        for line in lines:
            if line.startswith("OBSIDIAN_INGEST_KEY="):
                new_lines.append(f"OBSIDIAN_INGEST_KEY={ingest_key}")
                updated = True
            else:
                new_lines.append(line)
        if not updated:
            new_lines.append(f"OBSIDIAN_INGEST_KEY={ingest_key}")
        _ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        os.environ["OBSIDIAN_INGEST_KEY"] = ingest_key
        print("Updated demo-environment/.env with OBSIDIAN_INGEST_KEY.")


if __name__ == "__main__":
    bootstrap_connection()
