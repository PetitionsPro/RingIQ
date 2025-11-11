"""Configuration module for Voice Booking MVP.

Loads environment variables and provides application settings.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Required settings
    DB_URL: str
    REDIS_URL: str
    
    # Optional settings with defaults
    LOCK_TTL_MS: int = 5000
    HOLD_TTL_SECS: int = 120
    GEMINI_API_KEY: str
    MODEL_PROVIDER: str = "google"
    MODEL_ID: str | None = None
    GEMINI_MODEL_ID: str = "gemini-2.0-flash-lite"
    AGENT_REDIS_URL: str | None = None
    AGNO_CONFIG: str | None = None
    DEEPGRAM_KEY: str | None = None
    GOOGLE_TTS_KEY: str | None = None
    LOCAL_TIMEZONE: str = "America/Chicago"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow",
    )


# Global settings instance
settings = Settings()
