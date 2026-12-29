"""TranslaChat backend settings.

Environment variables prefixed with `TRANSLACHAT_`.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRANSLACHAT_",
        env_file=".env",
        extra="ignore",
    )

    # Service
    host: str = "0.0.0.0"
    port: int = 8400
    log_level: str = "INFO"

    # CORS — comma-separated origins
    cors_origins: str = "http://localhost:5400,http://127.0.0.1:5400"

    # Translation backends
    # Primary: ACH Sanctum Engine
    engine_url: str = "http://localhost:8100"
    engine_enabled: bool = True

    # Secondary: local Ollama (direct, for dev / fallback)
    ollama_url: str = "http://localhost:11434"
    ollama_enabled: bool = True

    # Tertiary: OpenAI-compatible endpoint (coyotegpt / OpenWebUI)
    openai_base_url: str = "https://coyotegpt.ngrok.app/api"
    openai_api_key: str = ""
    openai_enabled: bool = True

    # Sanctum Forge (document conversion service)
    forge_url: str = "http://localhost:8200"
    forge_enabled: bool = True
    forge_upload_timeout: float = 180.0

    # Yjs CRDT relay (y-websocket server). Backend WS-proxies /yjs/* to this.
    yjs_ws_url: str = "ws://localhost:1234"
    yjs_enabled: bool = True

    # Translation call timeouts (seconds)
    translation_connect_timeout: float = 10.0
    translation_read_timeout: float = 120.0

    # DB (persistence arrives in v1; present in v0 for compose, unused)
    database_url: str = "postgresql+psycopg://translachat:translachat@localhost:5450/translachat"

    # If set, serve the built frontend from this directory at `/`.
    # (Populated in the container image by the multi-stage Dockerfile.)
    static_dir: str = ""


settings = Settings()
