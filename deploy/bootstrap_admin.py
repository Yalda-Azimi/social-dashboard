"""Create the first real admin user in production (no demo seed).

Run inside the backend container:
  docker compose -f deploy/docker-compose.prod.yml exec backend \
    python /app/deploy_bootstrap_admin.py

Or locally with DATABASE_URL/JWT_SECRET set.
"""
from __future__ import annotations

import getpass
import os
import sys
import uuid

# Allow running from repo root or container /app
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, "/app")

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Institute, Role, User
from app.services import notification_service

def main() -> int:
    username = input("Admin username (3-40): ").strip().lower()
    full_name = input("Full name: ").strip()
    password = getpass.getpass("Password (8+ chars, letters+numbers): ")
    email = input("Email (optional, blank to skip): ").strip().lower() or None

    if len(username) < 3 or len(password) < 8:
        print("username/password too short", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        inst = db.query(Institute).first()
        if inst is None:
            inst = Institute(name="Institute", slug=f"inst-{uuid.uuid4().hex[:6]}", timezone="Asia/Tehran")
            db.add(inst)
            db.flush()
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            print("username already exists", file=sys.stderr)
            return 1
        user = User(
            institute_id=inst.id,
            username=username,
            email=email,
            password_hash=hash_password(password),
            full_name=full_name or username,
            role=Role.ADMIN,
            is_active=True,
            locale="fa",
        )
        db.add(user)
        db.flush()
        notification_service.get_or_create_preferences(db, user.id)
        db.commit()
        print(f"Created admin {username} ({user.id})")
        return 0
    finally:
        db.close()

if __name__ == "__main__":
    raise SystemExit(main())
