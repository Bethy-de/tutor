"""python -m app.cli seed-locations | create-admin | generate-keys | demo-data"""
import argparse
import getpass
import json
import os
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, normalize_phone
from app.database.session import SessionLocal
from app.models import BankAccount, Neighborhood, Role, SubCity, User
from app.services import accounts, workflow


def seed_locations(db) -> None:
    data = json.loads((Path(__file__).parent / "database" / "seed_locations.json").read_text())
    if db.scalar(select(SubCity.id).limit(1)):
        print("Locations already exist; leaving admin edits untouched.")
        return
    for city, hoods in data.items():
        if not city.startswith("_"):
            db.add(SubCity(name=city, neighborhoods=[Neighborhood(name=h) for h in hoods]))
    db.commit()
    print("Locations seeded (review them in Location Management).")


def create_admin(db) -> None:
    phone = normalize_phone(os.getenv("ADMIN_PHONE") or input("Admin phone: "))
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Admin password (min 12 characters): ")
    if len(password) < 12:
        sys.exit("Password too short")
    user = db.scalar(select(User).where(User.phone == phone))
    if user and user.role != Role.ADMIN:
        sys.exit("That phone belongs to a non-admin account")
    user = user or User(role=Role.ADMIN, full_name="Super Admin", phone=phone)
    user.password_hash = hash_password(password)
    user.token_version = (user.token_version or 0) + 1
    db.add(user)
    db.commit()
    print("Admin saved.")


def demo_data(db) -> None:
    if get_settings().is_production:
        sys.exit("demo-data is disabled in production")
    seed_locations(db)
    if db.scalar(select(User.id).where(User.phone == "+251900000001")):
        print("Demo data already present.")
        return
    password = secrets.token_urlsafe(9)
    hoods = {n.name: n.id for n in db.scalars(select(Neighborhood))}
    for i, (name, hood, rate, hours, days) in enumerate([
        ("Demo Parent One", "Gerji", 300, 2, 5), ("Demo Parent Two", "Ayat", 250, 1.5, 3),
        ("Demo Parent Three", "Kazanchis", 400, 2, 4)], start=1):
        parent = User(role=Role.PARENT, full_name=name, phone=f"+25190000000{i}",
                      password_hash=hash_password(password))
        db.add(parent)
        db.commit()
        req = workflow.create_request(db, parent, full_name=name, phone=parent.phone, children=i,
                                      days_per_week=days, hours_per_day=hours, hourly_rate=rate,
                                      neighborhood_id=hoods[hood], latitude=9.0 + i / 100, longitude=38.78,
                                      idempotency_key=f"demo-request-{i}")
        if i < 3:
            workflow.review_request(db, workflow.Actor("cli", True), req.id, True)
    teacher = User(role=Role.TEACHER, full_name="Demo Teacher", phone="+251900000009",
                   password_hash=hash_password(password))
    db.add(teacher)
    db.commit()
    accounts.save_teacher_profile(db, teacher, dict(
        gender=None, age=27, qualification="BSc", institution="Sample University", field_of_study="Mathematics",
        experience="3 years of home tutoring", subjects="Mathematics, Physics", residential_area="Gerji"))
    db.add(BankAccount(bank_name="DEMO BANK (not real)", holder_name="DEMO ONLY", account_number="0000000000",
                       instructions="Test data. Do not send money.", is_active=True))
    db.commit()
    print(f"Demo parents 0900000001-3 and teacher 0900000009. Password for all: {password}")


def generate_keys() -> None:
    print(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"DATA_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
    print(f"TELEGRAM_WEBHOOK_SECRET={secrets.token_urlsafe(32)}")
    print(f"POSTGRES_PASSWORD={secrets.token_hex(24)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["seed-locations", "create-admin", "demo-data", "generate-keys"])
    command = parser.parse_args().command
    if command == "generate-keys":
        return generate_keys()
    with SessionLocal() as db:
        {"seed-locations": seed_locations, "create-admin": create_admin, "demo-data": demo_data}[command](db)


if __name__ == "__main__":
    main()
