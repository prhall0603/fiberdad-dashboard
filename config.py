import os


class Settings:
    app_name: str = "The Fiber Dad Dashboard"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./fiberdad.db")
    nas_path: str = os.getenv("NAS_PATH", "/mnt/truenas")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Token encryption
    encryption_key: str = os.getenv("ENCRYPTION_KEY", "")

    # Platform credentials
    facebook_app_id: str = os.getenv("FACEBOOK_APP_ID", "")
    facebook_app_secret: str = os.getenv("FACEBOOK_APP_SECRET", "")
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    linkedin_client_id: str = os.getenv("LINKEDIN_CLIENT_ID", "")
    linkedin_client_secret: str = os.getenv("LINKEDIN_CLIENT_SECRET", "")
    base_url: str = os.getenv("BASE_URL", "https://dashboard.thefiberdad.com")


settings = Settings()
