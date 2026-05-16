from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class Post(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    body: str
    platforms: str = "[]"         # JSON string: '["tiktok","facebook"]'
    status: str = "draft"         # "draft", "scheduled", "posted"
    scheduled_at: Optional[datetime] = None
    media_path: Optional[str] = None   # NAS path to video/image
    generated_by: str = "manual"       # "manual" or "claude"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ContentDraft(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    topic: str
    platform: str                 # "tiktok", "youtube", "facebook", "linkedin"
    script: Optional[str] = None
    hooks: str = "[]"             # JSON string: list of hook options
    status: str = "draft"         # "draft", "approved", "filmed"
    post_id: Optional[int] = Field(default=None, foreign_key="post.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PlatformToken(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str                        # "facebook", "youtube", "linkedin"
    access_token: str                    # Fernet-encrypted
    refresh_token: Optional[str] = None  # Fernet-encrypted
    expires_at: Optional[datetime] = None
    page_id: Optional[str] = None        # FB Page ID or YT channel ID
    page_name: Optional[str] = None      # Display name shown in settings UI
    scope: Optional[str] = None          # Granted permission scopes
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PostResult(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id")
    platform: str                          # "facebook", "youtube", "linkedin"
    status: str = "pending"               # "pending", "published", "failed"
    platform_post_id: Optional[str] = None # ID from platform
    error_message: Optional[str] = None
    published_at: Optional[datetime] = None
