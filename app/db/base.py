"""
app/db/base.py
Declarative base for SQLAlchemy models.
Models are imported in env.py (Alembic) and via the app's import chain.
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
