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
    GEMINI_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    MODEL_PROVIDER: str = "openai"
    MODEL_ID: str | None = None
    GEMINI_MODEL_ID: str = "gemini-2.0-flash-lite"
    OPENAI_MODEL_ID: str = "gpt-4o-mini"
    AGENT_REDIS_URL: str | None = None
    AGNO_CONFIG: str | None = None
    AGENTOPS_API_KEY: str | None = None
    LANGSMITH_API_KEY: str | None = None
    LANGSMITH_PROJECT: str = "voice-booking-mvp"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com/otel/v1/traces"
    DEEPGRAM_KEY: str | None = None
    GOOGLE_TTS_KEY: str | None = None
    
    # Deepgram Configuration
    DEEPGRAM_API_KEY: str | None = None
    DEEPGRAM_ASR_MODEL: str = "nova-2"
    DEEPGRAM_TTS_MODEL: str = "aura-asteria-en"
    DEEPGRAM_TTS_ENCODING: str = "linear16"
    DEEPGRAM_TTS_SAMPLE_RATE: int = 24000
    
    # Tracing Configuration
    ENABLE_TRACING: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://jaeger:4318"
    
    # Intent Detection Configuration
    USE_LLM_INTENT_DETECTION: bool = True  # Set to False to use fast rules (default: True for better accuracy)
    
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
