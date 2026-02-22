#!/usr/bin/env python
"""
scripts/seed_admin.py
Creates an initial admin user. Run once after first deployment.

Usage:
    ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=Secret123 python scripts/seed_admin.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import hash_password
from app.models.user import User, UserRole


async def seed():
    email = os.environ.get("ADMIN_EMAIL", "admin@example.com")
    password = os.environ.get("ADMIN_PASSWORD", "Admin1234!")

    engine = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        from sqlalchemy import select
        existing = await db.execute(select(User).where(User.email == email))
        if existing.scalar_one_or_none():
            print(f"Admin user {email} already exists.")
            return

        admin = User(
            email=email,
            hashed_password=hash_password(password),
            full_name="System Admin",
            role=UserRole.ADMIN,
            is_active=True,
            is_email_verified=True,
        )
        db.add(admin)
        await db.commit()
        print(f"Admin user created: {email}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
