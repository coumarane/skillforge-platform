from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

SINGLE_FACTOR_AMR = frozenset({"pwd", "kba", "pin"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = Field(default="local", alias="SKILLFORGE_ENV")
    log_level: str = Field(default="INFO", alias="SKILLFORGE_LOG_LEVEL")
    session_secret: str = Field(default="", alias="SKILLFORGE_SESSION_SECRET")
    database_url: str = Field(
        default="postgresql+psycopg://skillforge_app@localhost:5433/skillforge",
        alias="DATABASE_URL",
    )
    migration_database_url: str = Field(
        default="postgresql+psycopg://skillforge:skillforge@localhost:5433/skillforge",
        alias="MIGRATION_DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    public_app_url: str = Field(default="http://localhost:3000", alias="SKILLFORGE_PUBLIC_APP_URL")
    execution_enabled: bool = Field(default=False, alias="SKILLFORGE_EXECUTION_ENABLED")
    dev_login_enabled: bool = Field(default=False, alias="SKILLFORGE_DEV_LOGIN")
    oidc_issuer_url: str = Field(default="", alias="OIDC_ISSUER_URL")
    oidc_client_id: str = Field(default="", alias="OIDC_CLIENT_ID")
    oidc_client_secret: str = Field(default="", alias="OIDC_CLIENT_SECRET")
    oidc_redirect_uri: str = Field(
        default="http://localhost:3000/api/v1/auth/callback",
        alias="OIDC_REDIRECT_URI",
    )
    invitation_ttl_hours: int = Field(default=72, alias="INVITATION_TTL_HOURS")
    member_invitation_ttl_hours: int = Field(default=168, alias="MEMBER_INVITATION_TTL_HOURS")
    session_ttl_hours: int = Field(default=12, alias="SESSION_TTL_HOURS")
    # RFC 8176 amr values that count as a second factor for platform administrators.
    platform_admin_mfa_amr: str = Field(default="otp,hwk,swk,mfa", alias="PLATFORM_ADMIN_MFA_AMR")
    # Platform administrator session limits (issue #246). Platform permissions end this long after the sign-in
    # that proved a second factor, or after this much inactivity, whichever comes first.
    platform_session_max_minutes: int = Field(default=60, alias="PLATFORM_SESSION_MAX_MINUTES")
    platform_session_idle_minutes: int = Field(default=15, alias="PLATFORM_SESSION_IDLE_MINUTES")
    # Sensitive platform operations need a second-factor sign-in at most this old.
    platform_recent_mfa_minutes: int = Field(default=5, alias="PLATFORM_RECENT_MFA_MINUTES")
    break_glass_max_minutes: int = Field(default=30, alias="BREAK_GLASS_MAX_MINUTES")
    cors_origins: str = Field(default="http://localhost:3000", alias="SKILLFORGE_CORS_ORIGINS")
    rate_limit_login_per_minute: int = Field(default=20, alias="RATE_LIMIT_LOGIN_PER_MINUTE")
    rate_limit_redeem_per_minute: int = Field(default=10, alias="RATE_LIMIT_REDEEM_PER_MINUTE")
    s3_endpoint: str = Field(default="", alias="SKILLFORGE_S3_ENDPOINT")
    s3_access_key: str = Field(default="", alias="SKILLFORGE_S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", alias="SKILLFORGE_S3_SECRET_KEY")
    s3_assets_bucket: str = Field(default="skillforge-assets", alias="SKILLFORGE_S3_ASSETS_BUCKET")
    s3_confidential_bucket: str = Field(default="skillforge-confidential", alias="SKILLFORGE_S3_CONFIDENTIAL_BUCKET")
    smtp_host: str = Field(default="", alias="SKILLFORGE_SMTP_HOST")
    smtp_port: int = Field(default=1025, alias="SKILLFORGE_SMTP_PORT")
    smtp_from: str = Field(default="no-reply@skillforge.test", alias="SKILLFORGE_SMTP_FROM")
    mail_key: str = Field(default="", alias="SKILLFORGE_MAIL_KEY")
    # Erasure ledger (issue #248): a database outside the application database's backup and restore boundary that
    # records which candidates were erased. Required in production. Empty elsewhere turns the ledger off.
    erasure_ledger_url: str = Field(default="", alias="SKILLFORGE_ERASURE_LEDGER_URL")

    def model_post_init(self, _context: object) -> None:
        if self.env == "production" and (not self.session_secret or self.dev_login_enabled):
            raise RuntimeError("production refuses an empty session secret or dev login")
        if self.env == "production" and not self.erasure_ledger_url:
            raise RuntimeError("production requires SKILLFORGE_ERASURE_LEDGER_URL")
        if self.erasure_ledger_url and _same_database(self.erasure_ledger_url, self.database_url):
            # A ledger inside the restored database would be restored with it and could not undo the restore.
            raise RuntimeError("SKILLFORGE_ERASURE_LEDGER_URL must name a database other than the application database")
        if not 1 <= self.member_invitation_ttl_hours <= 720:
            raise RuntimeError("MEMBER_INVITATION_TTL_HOURS must be between 1 and 720")
        if not 1 <= self.platform_session_max_minutes <= min(self.session_ttl_hours * 60, 720):
            raise RuntimeError("PLATFORM_SESSION_MAX_MINUTES must be between 1 and the staff session lifetime (at most 720)")
        if not 1 <= self.platform_session_idle_minutes <= self.platform_session_max_minutes:
            raise RuntimeError("PLATFORM_SESSION_IDLE_MINUTES must be between 1 and PLATFORM_SESSION_MAX_MINUTES")
        if not 1 <= self.platform_recent_mfa_minutes <= self.platform_session_max_minutes:
            raise RuntimeError("PLATFORM_RECENT_MFA_MINUTES must be between 1 and PLATFORM_SESSION_MAX_MINUTES")
        if not 1 <= self.break_glass_max_minutes <= 60:
            raise RuntimeError("BREAK_GLASS_MAX_MINUTES must be between 1 and 60")
        amr = {value.strip() for value in self.platform_admin_mfa_amr.split(",") if value.strip()}
        if not amr:
            raise RuntimeError("PLATFORM_ADMIN_MFA_AMR must name at least one second-factor method")
        if amr & SINGLE_FACTOR_AMR:
            # RFC 8176: these values prove only a knowledge factor, so accepting one would grant platform
            # permissions after a password-only sign-in.
            raise RuntimeError(f"PLATFORM_ADMIN_MFA_AMR cannot accept single-factor methods: {', '.join(sorted(amr & SINGLE_FACTOR_AMR))}")


def _same_database(first: str, second: str) -> bool:
    a, b = make_url(first), make_url(second)
    return (a.host or "localhost", a.port or 5432, a.database) == (b.host or "localhost", b.port or 5432, b.database)


@lru_cache
def get_settings() -> Settings:
    return Settings()
