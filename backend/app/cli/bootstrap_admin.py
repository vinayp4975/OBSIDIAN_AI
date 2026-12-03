"""Secure, repeatable CLI to bootstrap the initial PROJECT_ADMIN account.

Usage:
  OBSIDIAN_ADMIN_EMAIL=admin@obsidian.local OBSIDIAN_ADMIN_PASSWORD=... python -m app.cli.bootstrap_admin
Or interactive prompt (via getpass, no password echoed or printed).
"""

import argparse
import getpass
import os
from sqlalchemy import select
from app.core.security import hash_password, normalize_email
from app.database.session import get_session_factory
from app.models.auth import User
from app.models.enums import UserRole


def bootstrap_project_admin(email: str, display_name: str, password: str) -> bool:
    if len(password) < 8:
        raise ValueError("Administrator password must be at least 8 characters long.")

    session_factory = get_session_factory()
    if session_factory is None:
        raise RuntimeError("DATABASE_URL must be configured in backend/.env")

    normalized = normalize_email(email)
    with session_factory() as db:
        existing = db.scalar(select(User).where(User.email == normalized))
        if existing is not None:
            print(f"Project Admin account already exists for {normalized} (role={existing.role}).")
            return False

        user = User(
            email=normalized,
            display_name=display_name.strip(),
            password_hash=hash_password(password),
            role=UserRole.PROJECT_ADMIN.value,
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"Created PROJECT_ADMIN account for {normalized}.")
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap initial OBSIDIAN AI PROJECT_ADMIN account")
    parser.add_argument("--email", default=os.environ.get("OBSIDIAN_ADMIN_EMAIL"))
    parser.add_argument("--name", default=os.environ.get("OBSIDIAN_ADMIN_NAME", "OBSIDIAN Project Admin"))
    args = parser.parse_args()

    email = args.email or input("Project Admin Email: ").strip()
    password = os.environ.get("OBSIDIAN_ADMIN_PASSWORD") or getpass.getpass("Project Admin Password: ")
    bootstrap_project_admin(email=email, display_name=args.name, password=password)


if __name__ == "__main__":
    main()
