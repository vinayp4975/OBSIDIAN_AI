"""Create isolated nova_store database, initialize tables, and seed synthetic products."""

import sys
from pathlib import Path
import psycopg
from dotenv import dotenv_values

_ROOT = Path(__file__).resolve().parents[1]
_BACKEND = _ROOT / "backend"
sys.path.insert(0, str(_BACKEND))


def ensure_database_exists() -> None:
    env_path = _ROOT / ".env"
    if not env_path.exists():
        obsidian_env = dotenv_values(_ROOT.parent / "backend" / ".env")
        obs_db_url = obsidian_env.get(
            "DATABASE_URL",
            "postgresql+psycopg://obsidian_user:obsidian_dev_pass@127.0.0.1:5433/obsidian_ai",
        )
        nova_db_url = obs_db_url.rsplit("/", 1)[0] + "/nova_store"
        if nova_db_url.startswith("postgresql://"):
            nova_db_url = "postgresql+psycopg://" + nova_db_url[len("postgresql://"):]
        example_text = (_ROOT / ".env.example").read_text(encoding="utf-8")
        example_text = example_text.replace(
            "NOVA_DATABASE_URL=postgresql+psycopg://obsidian_user:CHANGE_ME@127.0.0.1:5433/nova_store",
            f"NOVA_DATABASE_URL={nova_db_url}",
        )
        env_path.write_text(example_text, encoding="utf-8")

    env_vals = dotenv_values(env_path)
    nova_url = env_vals["NOVA_DATABASE_URL"].replace("+psycopg", "")
    admin_url = nova_url.rsplit("/", 1)[0] + "/postgres"

    with psycopg.connect(admin_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = 'nova_store'")
            if cur.fetchone() is None:
                cur.execute("CREATE DATABASE nova_store")
                print("Created isolated database: nova_store")
            else:
                print("Database nova_store already exists")


def init_tables_and_seed() -> None:
    from app.database import Base, get_engine, get_session_factory
    from app.seed import seed_nova_store

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    factory = get_session_factory()
    with factory() as db:
        result = seed_nova_store(db)
    print(f"NOVA STORE schema & seed ready: {result}")


if __name__ == "__main__":
    ensure_database_exists()
    init_tables_and_seed()
