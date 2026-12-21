from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ENV: str = "dev"  # dev | prod
    DATABASE_URL: str = "sqlite+aiosqlite:///./gateway.db"
    DB_DISABLE_POOL: bool = False  # tests: each test has its own event loop, so connections must not be reused across tests

    # Upstream provider credentials (platform default; per-org vault comes later)
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    # Limits on calls made with the shared keys above. NEXORA pays for those tokens while a plan is priced per call, so the
    # caller may not pick any model or size. Calls on a customer's own provider key are never limited by these.
    SHARED_KEY_MODELS: str = ""  # comma-separated; empty = only each provider's default model
    SHARED_KEY_MAX_OUTPUT_TOKENS: int = Field(1024, gt=0)
    SHARED_KEY_MAX_INPUT_CHARS: int = Field(100_000, gt=0)
    # In dev with no upstream key, answer from a built-in mock so the full loop is testable
    ALLOW_MOCK_UPSTREAM: bool = True
    MOCK_PROVIDER_CHECK: bool = False  # dev/e2e: accept provider keys without calling the provider (keys containing "bad" are rejected); ignored in prod
    MOCK_STREAM_DELAY_MS: int = 0  # dev: slow the mock stream to watch it arrive or test disconnects

    # Control-plane auth (NEXORA account SSO). JWKS URL + issuer verify session JWTs in prod.
    AUTH_JWKS_URL: str = ""
    AUTH_ISSUER: str = ""
    # Dev only: trust X-Dev-Org / X-Dev-User headers. Ignored when ENV=prod.
    DEV_AUTH: bool = True
    # The platform owner's NEXORA account user id(s), comma-separated (`user_...`). Only they see the cross-organization
    # owner view (/api/owner); everyone else gets a 404. Empty = nobody, the view is off.
    NEXORA_OWNER_USER_IDS: str = ""

    REDIS_URL: str = ""  # empty = in-memory limiter (dev/tests only)

    # Plans are bought in the NEXORA Console; NEXORA Core pushes them to /internal/org-plan and the Gateway pulls them
    # every CORE_PLAN_SYNC_MINUTES (app.core_plans). Shared with Core's GATEWAY_SYNC_SECRET. Empty = no sync:
    # organizations keep their stored plan, and those without one are on Free.
    NEXORA_SYNC_SECRET: str = ""
    NEXORA_API_URL: str = "https://api.onenexora.com"
    NEXORA_CONSOLE_URL: str = "https://console.onenexora.com"
    CORE_PLAN_SYNC_MINUTES: int = 60
    APP_URL: str = "http://localhost:3000"

    CORS_ORIGINS: str = "http://localhost:3000,https://gateway.onenexora.com"
    # Email alerts (80% / 100% of the monthly quota) through Resend. Empty key = no email; the dashboard banner still shows.
    RESEND_API_KEY: str = ""
    ALERT_FROM_EMAIL: str = ""  # e.g. "NEXORA Gateway <alerts@your-verified-domain>"

    # 32 random bytes, base64. Encrypts customers' provider API keys at rest (AES-256-GCM). Required when ENV=prod.
    CREDENTIAL_ENCRYPTION_KEY: str = ""

    # NEXORA account (Clerk/Svix) webhook signing secret, `whsec_...`. Empty = /webhooks/account refuses all requests.
    ACCOUNT_WEBHOOK_SECRET: str = ""

    RETENTION_JOB_ENABLED: bool = True
    RETENTION_INTERVAL_HOURS: int = 24
    DEFAULT_RPM: int = 60
    FREE_MONTHLY_QUOTA: int = 100

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def owner_ids(self) -> frozenset[str]:
        return frozenset(u.strip() for u in self.NEXORA_OWNER_USER_IDS.split(",") if u.strip())

    @property
    def shared_key_models(self) -> frozenset[str]:
        return frozenset(m.strip() for m in self.SHARED_KEY_MODELS.split(",") if m.strip())

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
