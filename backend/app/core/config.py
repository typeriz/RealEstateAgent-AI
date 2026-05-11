from pathlib import Path
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_DATABASE_URL = "postgresql+psycopg2://realestate:realestate@127.0.0.1:5432/realestate_ai"
BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SECRET_KEY = "your-secret-key-here"
INSECURE_SECRET_KEY_VALUES = {
    "",
    DEFAULT_SECRET_KEY,
    "changeme",
    "change-me",
    "secret",
    "default",
    "placeholder",
}
PRIVATE_DEV_CORS_ORIGIN_REGEX = (
    r"^https?://("
    r"localhost|127\.0\.0\.1|"
    r"10(?:\.\d{1,3}){3}|"
    r"192\.168(?:\.\d{1,3}){2}|"
    r"172\.(?:1[6-9]|2\d|3[0-1])(?:\.\d{1,3}){2}"
    r")(?::\d+)?$"
)


class Settings(BaseSettings):
    app_name: str = "RealEstateAgent AI"
    app_env: str = "development"
    debug: bool = True
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://127.0.0.1:3001"]

    # Database configuration
    database_url: str = DEFAULT_DATABASE_URL

    # Security configuration
    secret_key: str = DEFAULT_SECRET_KEY
    frontend_base_url: str = "http://localhost:3000"
    backend_base_url: str = "http://localhost:8000"
    downloads_dir: str | None = None
    walkthroughs_enabled: bool = True
    walkthrough_storage_dir: str | None = None
    walkthrough_max_video_size_mb: int = 250
    walkthrough_frame_interval_seconds: float = 2.0
    walkthrough_max_frames: int = 300
    walkthrough_processor: str = "none"
    walkthrough_processing_enabled: bool = False
    walkthrough_manual_splat_upload_enabled: bool = True
    walkthrough_local_processor: str = "opensplat"
    walkthrough_colmap_binary: str = "colmap"
    walkthrough_open_splat_binary: str = "opensplat"
    walkthrough_local_processor_timeout_seconds: int = 7200
    walkthrough_local_processor_max_frames: int = 300
    walkthrough_local_processor_output_format: str = "ply"
    walkthrough_cuda_required: bool = False
    walkthrough_local_processor_command: str | None = None
    walkthrough_external_processor_url: str | None = None
    walkthrough_share_link_ttl_hours: int = 168
    app_timezone: str = "America/Los_Angeles"
    seed_demo_data: bool = True
    single_user_mode: bool = True

    # LLM configuration
    ai_provider: str = "ollama"
    ai_fallback_provider: str = "ollama"
    llm_provider: str = "ollama"
    
    # Model Concept: Default (Light) vs Heavy
    llm_default_model: str = "glm-4.7-flash:latest"
    llm_heavy_model: str = "glm-4.7-flash:latest"
    
    # Active Models
    llm_model: str = "glm-4.7-flash:latest"
    assistant_model: str | None = "glm-4.7-flash:latest"
    
    openai_api_key: str | None = None
    openai_model: str | None = None
    nvidia_api_key: str | None = None
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "stepfun-ai/step-3.5-flash"
    moonshot_api_key: str | None = None
    moonshot_model: str = "kimi-k2-0711-preview"
    moonshot_base_url: str = "https://api.moonshot.ai/v1"
    ollama_base_url: str = "http://172.19.208.1:11434"
    ollama_model: str = "glm-4.7-flash:latest"
    ollama_timeout_seconds: int = 120
    assistant_request_timeout_seconds: int = 120
    assistant_default_name: str = "Ziza"
    assistant_default_tone: str = "executive, warm, concise"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-3-5-sonnet-latest"
    simplyrets_base_url: str = "https://api.simplyrets.com"
    simplyrets_user: str = "simplyrets"
    simplyrets_password: str = "simplyrets"
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str | None = None
    microsoft_oauth_client_id: str | None = None
    microsoft_oauth_client_secret: str | None = None
    microsoft_oauth_redirect_uri: str | None = None
    sms_provider: str = "local"
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_phone_number: str | None = None
    lead_sequence_auto_send: bool = False
    lead_webhook_secret: str | None = None
    facebook_app_secret: str | None = None
    automation_worker_interval_seconds: int = 600
    stripe_secret_key: str | None = None
    stripe_publishable_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_price_pro_monthly: str | None = None
    stripe_price_power_agent_monthly: str | None = None
    stripe_price_team_base_monthly: str | None = None
    stripe_price_team_seat_monthly: str | None = None

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("debug", mode="before")
    @classmethod
    def normalize_debug(cls, value):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"1", "true", "yes", "on", "debug", "development"}:
                return True
            if normalized in {"0", "false", "no", "off", "release", "prod", "production"}:
                return False
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def normalize_cors_origins(cls, value):
        if isinstance(value, str):
            raw_items = [item.strip() for item in value.split(",") if item.strip()]
            origins = raw_items or [value]
        else:
            origins = list(value or [])

        normalized: list[str] = []
        for origin in origins + [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ]:
            cleaned = origin.strip()
            if cleaned and cleaned not in normalized:
                normalized.append(cleaned)
        return normalized

    @field_validator("frontend_base_url", "backend_base_url", mode="before")
    @classmethod
    def normalize_base_urls(cls, value):
        if isinstance(value, str):
            return value.rstrip("/")
        return value

    @model_validator(mode="after")
    def include_frontend_origin_in_cors(self):
        frontend_origin = extract_origin(self.frontend_base_url)
        if frontend_origin and frontend_origin not in self.cors_origins:
            self.cors_origins.append(frontend_origin)
        if not self.is_development and self.uses_insecure_secret_key:
            raise ValueError("SECRET_KEY must be explicitly configured outside development/test.")
        return self

    @property
    def is_development(self) -> bool:
        normalized = (self.app_env or "").strip().lower()
        return normalized in {"development", "dev", "local", "test", "testing"}

    @property
    def uses_insecure_secret_key(self) -> bool:
        normalized = (self.secret_key or "").strip().lower()
        return normalized in INSECURE_SECRET_KEY_VALUES or len(self.secret_key.strip()) < 32


def extract_origin(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlsplit(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


settings = Settings()
