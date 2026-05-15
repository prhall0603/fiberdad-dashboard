import os

class Settings:
    app_name: str = "The Fiber Dad Dashboard"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./fiberdad.db")
    nas_path: str = os.getenv("NAS_PATH", "/mnt/truenas")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"

settings = Settings()
