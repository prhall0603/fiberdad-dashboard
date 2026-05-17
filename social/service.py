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
        "facebook": None, "youtube": None, "linkedin": None, "google_calendar": None,
    }
    for row in rows:
        result[row.platform] = row
    return result


import json
from social.models import Post, PostResult


def create_post(
    session: Session,
    title: str,
    body: str,
    platforms: list,
    media_path=None,
    generated_by: str = "manual",
    scheduled_at=None,
) -> Post:
    post = Post(
        title=title.strip(),
        body=body.strip(),
        platforms=json.dumps(platforms),
        media_path=media_path or None,
        generated_by=generated_by,
        scheduled_at=scheduled_at,
        status="draft",
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def get_posts(session: Session, limit: int = 20) -> list:
    from sqlmodel import select
    return list(session.exec(
        select(Post).order_by(Post.created_at.desc()).limit(limit)
    ).all())


def get_post(session: Session, post_id: int):
    return session.get(Post, post_id)


def delete_post(session: Session, post_id: int) -> None:
    from sqlmodel import select
    post = session.get(Post, post_id)
    if post:
        for r in session.exec(
            select(PostResult).where(PostResult.post_id == post_id)
        ).all():
            session.delete(r)
        session.delete(post)
        session.commit()


def save_post_result(
    session: Session,
    post_id: int,
    platform: str,
    status: str,
    platform_post_id=None,
    error_message=None,
) -> PostResult:
    from datetime import datetime, timezone
    result = PostResult(
        post_id=post_id,
        platform=platform,
        status=status,
        platform_post_id=platform_post_id,
        error_message=error_message,
        published_at=datetime.now(timezone.utc) if status == "published" else None,
    )
    session.add(result)
    session.commit()
    session.refresh(result)
    return result


def get_post_results(session: Session, post_id: int) -> list:
    from sqlmodel import select
    return list(session.exec(
        select(PostResult).where(PostResult.post_id == post_id)
    ).all())


def publish_post(session: Session, post: Post) -> dict:
    from social.publishers import PublishError
    from social.publishers.facebook import post_text as fb_text, post_video as fb_video
    from social.publishers.youtube import upload_video as yt_upload
    from social.publishers.linkedin import post_text as li_text

    platforms = json.loads(post.platforms)
    results = {}

    post.status = "publishing"
    session.add(post)
    session.commit()

    for platform in platforms:
        raw_token = get_decrypted_token(session, platform)
        tok_record = get_token(session, platform)
        if not raw_token or not tok_record:
            save_post_result(session, post.id, platform, "failed",
                             error_message="Not connected")
            results[platform] = {"status": "failed", "error": "Not connected"}
            continue
        try:
            if platform == "facebook":
                if post.media_path:
                    r = fb_video(raw_token, tok_record.page_id, post.body, post.media_path)
                else:
                    r = fb_text(raw_token, tok_record.page_id, post.body)
                save_post_result(session, post.id, "facebook", "published",
                                 platform_post_id=r.get("id"))
                results["facebook"] = {"status": "published", "id": r.get("id")}

            elif platform == "youtube":
                refresh = decrypt(tok_record.refresh_token) if tok_record.refresh_token else None
                r = yt_upload(raw_token, refresh,
                              title=post.title, description=post.body,
                              video_path=post.media_path)
                save_post_result(session, post.id, "youtube", "published",
                                 platform_post_id=r.get("id"))
                results["youtube"] = {"status": "published", "id": r.get("id")}

            elif platform == "linkedin":
                author_urn = f"urn:li:person:{tok_record.page_id}"
                r = li_text(raw_token, author_urn, post.body)
                save_post_result(session, post.id, "linkedin", "published",
                                 platform_post_id=r.get("id"))
                results["linkedin"] = {"status": "published", "id": r.get("id")}

        except PublishError as e:
            save_post_result(session, post.id, platform, "failed",
                             error_message=str(e))
            results[platform] = {"status": "failed", "error": str(e)}
        except Exception as e:
            save_post_result(session, post.id, platform, "failed",
                             error_message=str(e)[:200])
            results[platform] = {"status": "failed", "error": str(e)[:200]}

    any_published = any(v["status"] == "published" for v in results.values())
    post.status = "posted" if any_published else "failed"
    session.add(post)
    session.commit()
    return results
