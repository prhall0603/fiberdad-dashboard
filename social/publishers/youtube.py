from pathlib import Path
from typing import Optional
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from config import settings
from social.publishers import PublishError


def upload_video(
    access_token: str,
    refresh_token: Optional[str],
    title: str,
    description: str,
    video_path: Optional[str],
    privacy: str = "public",
) -> dict:
    if not access_token:
        raise PublishError("youtube", "No access token")
    if not video_path:
        raise PublishError("youtube", "No video file specified")
    path = Path(video_path)
    if not path.exists():
        raise PublishError("youtube", f"Video file not found: {video_path}")

    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["TheFiberDad", "WiFi", "HomeNetwork", "KnoxvilleTN"],
            "categoryId": "28",
        },
        "status": {"privacyStatus": privacy},
    }
    media = MediaFileUpload(str(path), chunksize=5 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media,
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    if "id" not in response:
        raise PublishError("youtube", f"Upload failed: {response}")
    return {"id": response["id"]}
