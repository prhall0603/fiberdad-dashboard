from datetime import datetime, timezone
from typing import Optional

from cryptography.fernet import Fernet
from sqlmodel import Session, select

from config import settings
from social.models import PlatformToken


def _fernet() -> Fernet:
    import os
    key = os.getenv("ENCRYPTION_KEY") or settings.encryption_key
    if not key:
        raise RuntimeError("ENCRYPTION_KEY not set in environment")
    return Fernet(key.encode())


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


def save_token(
    session: Session,
    platform: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: Optional[datetime],
    page_id: Optional[str],
    page_name: Optional[str],
    scope: Optional[str],
) -> PlatformToken:
    existing = session.exec(
        select(PlatformToken).where(PlatformToken.platform == platform)
    ).first()
    if existing:
        existing.access_token = access_token
        existing.refresh_token = refresh_token
        existing.expires_at = expires_at
        existing.page_id = page_id
        existing.page_name = page_name
        existing.scope = scope
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing
    token = PlatformToken(
        platform=platform,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        page_id=page_id,
        page_name=page_name,
        scope=scope,
    )
    session.add(token)
    session.commit()
    session.refresh(token)
    return token


def get_token(session: Session, platform: str) -> Optional[PlatformToken]:
    return session.exec(
        select(PlatformToken).where(PlatformToken.platform == platform)
    ).first()


def get_decrypted_token(session: Session, platform: str) -> Optional[str]:
    token = get_token(session, platform)
    if not token:
        return None
    return decrypt(token.access_token)


def delete_token(session: Session, platform: str) -> None:
    token = get_token(session, platform)
    if token:
        session.delete(token)
        session.commit()


def get_all_tokens(session: Session) -> dict[str, Optional[PlatformToken]]:
    rows = session.exec(select(PlatformToken)).all()
    result: dict[str, Optional[PlatformToken]] = {
        "facebook": None, "youtube": None, "linkedin": None
    }
    for row in rows:
        result[row.platform] = row
    return result
