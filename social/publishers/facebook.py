from pathlib import Path
import requests
from social.publishers import PublishError

GRAPH_URL = "https://graph.facebook.com/v18.0"


def post_text(token: str, page_id: str, message: str) -> dict:
    if not token:
        raise PublishError("facebook", "No access token")
    resp = requests.post(
        f"{GRAPH_URL}/{page_id}/feed",
        data={"message": message, "access_token": token},
        timeout=30,
    )
    if not resp.ok:
        raise PublishError("facebook", resp.json().get("error", {}).get("message", resp.text))
    return resp.json()


def post_video(token: str, page_id: str, message: str, video_path: str) -> dict:
    if not token:
        raise PublishError("facebook", "No access token")
    path = Path(video_path)
    if not path.exists():
        raise PublishError("facebook", f"Video file not found: {video_path}")
    with open(path, "rb") as f:
        resp = requests.post(
            f"{GRAPH_URL}/{page_id}/videos",
            data={"description": message, "access_token": token},
            files={"source": (path.name, f, "video/mp4")},
            timeout=300,
        )
    if not resp.ok:
        raise PublishError("facebook", resp.json().get("error", {}).get("message", resp.text))
    return resp.json()
