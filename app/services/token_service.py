"""
app/services/token_service.py
Manages persisted refresh tokens and one-time email tokens.
"""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import generate_secure_token
from app.models.token import EmailToken, EmailTokenType, RefreshToken


def _hash(token: str) -> str:
    """Store only SHA-256 hash of tokens in the DB."""
    return hashlib.sha256(token.encode()).hexdigest()


class TokenService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Refresh Tokens ─────────────────────────────────────────────────────────
    async def create_refresh_token(self, user_id: uuid.UUID) -> str:
        raw = generate_secure_token()
        expires = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        record = RefreshToken(
            user_id=user_id,
            token_hash=_hash(raw),
            expires_at=expires,
        )
        self.db.add(record)
        await self.db.flush()
        return raw

    async def get_valid_refresh_token(self, raw: str) -> Optional[RefreshToken]:
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == _hash(raw),
                RefreshToken.revoked.is_(False),
                RefreshToken.expires_at > datetime.now(timezone.utc),
            )
        )
        return result.scalar_one_or_none()

    async def revoke_refresh_token(self, raw: str) -> None:
        record = await self.get_valid_refresh_token(raw)
        if record:
            record.revoked = True
            self.db.add(record)
            await self.db.flush()

    async def revoke_all_user_tokens(self, user_id: uuid.UUID) -> None:
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked.is_(False),
            )
        )
        for token in result.scalars().all():
            token.revoked = True
            self.db.add(token)
        await self.db.flush()

    # ── Email Tokens ───────────────────────────────────────────────────────────
    async def create_email_token(
        self, user_id: uuid.UUID, token_type: EmailTokenType, ttl_hours: int = 24
    ) -> str:
        raw = generate_secure_token()
        expires = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
        record = EmailToken(
            user_id=user_id,
            token=raw,  # stored plaintext (single-use, short TTL)
            token_type=token_type,
            expires_at=expires,
        )
        self.db.add(record)
        await self.db.flush()
        return raw

    async def get_valid_email_token(
        self, raw: str, token_type: EmailTokenType
    ) -> Optional[EmailToken]:
        result = await self.db.execute(
            select(EmailToken).where(
                EmailToken.token == raw,
                EmailToken.token_type == token_type,
                EmailToken.used.is_(False),
                EmailToken.expires_at > datetime.now(timezone.utc),
            )
        )
        return result.scalar_one_or_none()

    async def consume_email_token(self, record: EmailToken) -> None:
        record.used = True
        self.db.add(record)
        await self.db.flush()
