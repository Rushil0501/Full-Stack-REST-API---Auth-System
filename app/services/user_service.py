"""
app/services/user_service.py
Data access layer for User operations.
"""
import math
import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models.user import User, UserRole
from app.schemas.user import RegisterRequest, UpdateUserRequest


class UserService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: str | uuid.UUID) -> Optional[User]:
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Optional[User]:
        result = await self.db.execute(
            select(User).where(User.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def create(self, data: RegisterRequest) -> User:
        user = User(
            email=data.email.lower(),
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
            role=UserRole.USER,
        )
        self.db.add(user)
        await self.db.flush()
        return user

    async def authenticate(self, email: str, password: str) -> Optional[User]:
        user = await self.get_by_email(email)
        if not user:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        return user

    async def update(self, user: User, data: UpdateUserRequest) -> User:
        if data.full_name is not None:
            user.full_name = data.full_name
        if data.password is not None:
            user.hashed_password = hash_password(data.password)
        self.db.add(user)
        await self.db.flush()
        return user

    async def update_role(self, user: User, role: UserRole) -> User:
        user.role = role
        self.db.add(user)
        await self.db.flush()
        return user

    async def set_active(self, user: User, is_active: bool) -> User:
        user.is_active = is_active
        self.db.add(user)
        await self.db.flush()
        return user

    async def verify_email(self, user: User) -> User:
        user.is_email_verified = True
        self.db.add(user)
        await self.db.flush()
        return user

    async def update_password(self, user: User, new_password: str) -> User:
        user.hashed_password = hash_password(new_password)
        self.db.add(user)
        await self.db.flush()
        return user

    async def update_last_login(self, user: User) -> User:
        from datetime import datetime, timezone
        user.last_login = datetime.now(timezone.utc)
        self.db.add(user)
        await self.db.flush()
        return user

    async def delete(self, user: User) -> None:
        await self.db.delete(user)
        await self.db.flush()

    async def list_users(
        self, page: int = 1, size: int = 20
    ) -> tuple[list[User], int]:
        offset = (page - 1) * size

        count_result = await self.db.execute(select(func.count()).select_from(User))
        total = count_result.scalar_one()

        result = await self.db.execute(
            select(User).order_by(User.created_at.desc()).offset(offset).limit(size)
        )
        users = list(result.scalars().all())
        return users, total
