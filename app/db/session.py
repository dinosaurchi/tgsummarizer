from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

settings = get_settings()
engine = create_engine(settings.database_url, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)


def get_db() -> Session:
    db = SessionLocal()
    try:
        return db
    finally:
        db.close()


def check_database_connectivity(session_factory: Callable[[], Session]) -> bool:
    with session_factory() as session:
        session.execute(text("SELECT 1"))
    return True
