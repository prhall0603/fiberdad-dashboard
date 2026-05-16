import requests
from social.publishers import PublishError

LINKEDIN_API = "https://api.linkedin.com/v2"


def post_text(token: str, author_urn: str, message: str) -> dict:
    if not token:
        raise PublishError("linkedin", "No access token")
    if not author_urn:
        raise PublishError("linkedin", "No author URN (not connected)")
    body = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": message},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    resp = requests.post(
        f"{LINKEDIN_API}/ugcPosts",
        json=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
        },
        timeout=30,
    )
    if not resp.ok:
        raise PublishError("linkedin", resp.text[:200])
    return {"id": resp.headers.get("X-RestLi-Id", "")}
