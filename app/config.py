from pydantic import BaseModel
from pathlib import Path
import os


class Settings(BaseModel):
    app_host: str = os.getenv("APP_HOST", "0.0.0.0")
    app_port: int = int(os.getenv("APP_PORT", "8000"))
    app_base_url: str = os.getenv("APP_BASE_URL", "http://localhost:8000")
    app_secret_key: str = os.getenv("APP_SECRET_KEY", "change-this-secret")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "change-me")

    ms_tenant_id: str = os.getenv("MS_TENANT_ID", "common")
    ms_client_id: str = os.getenv("MS_CLIENT_ID", "")
    ms_client_secret: str = os.getenv("MS_CLIENT_SECRET", "")
    ms_redirect_path: str = os.getenv("MS_REDIRECT_PATH", "/auth/microsoft/callback")

    token_cache_file: str = os.getenv("TOKEN_CACHE_FILE", "./token_cache.bin")
    database_file: str = os.getenv("DATABASE_FILE", "./winesnap.db")

    graph_scope: list[str] = ["Files.ReadWrite", "offline_access"]
    graph_base: str = "https://graph.microsoft.com/v1.0"

    @property
    def redirect_uri(self) -> str:
        return f"{self.app_base_url.rstrip('/')}{self.ms_redirect_path}"

    @property
    def authority(self) -> str:
        return f"https://login.microsoftonline.com/{self.ms_tenant_id}"

    @property
    def token_cache_path(self) -> Path:
        return Path(self.token_cache_file)

    @property
    def db_path(self) -> Path:
        return Path(self.database_file)


settings = Settings()
