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
