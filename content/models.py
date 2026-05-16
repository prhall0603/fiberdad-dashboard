from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class VideoProject(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    nas_path: str
    duration_secs: Optional[int] = None
    transcript: Optional[str] = None
    caption: Optional[str] = None
    status: str = "raw"  # "raw", "transcribed", "captioned", "published"
    post_id: Optional[int] = Field(default=None, foreign_key="post.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
