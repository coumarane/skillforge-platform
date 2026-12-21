from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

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

    def model_post_init(self, _context: object) -> None:
        if self.env == "production" and (not self.session_secret or self.dev_login_enabled):
            raise RuntimeError("production refuses an empty session secret or dev login")
        if not 1 <= self.member_invitation_ttl_hours <= 720:
            raise RuntimeError("MEMBER_INVITATION_TTL_HOURS must be between 1 and 720")
        amr = {value.strip() for value in self.platform_admin_mfa_amr.split(",") if value.strip()}
        if not amr:
            raise RuntimeError("PLATFORM_ADMIN_MFA_AMR must name at least one second-factor method")
        if amr & SINGLE_FACTOR_AMR:
            # RFC 8176: these values prove only a knowledge factor, so accepting one would grant platform
            # permissions after a password-only sign-in.
            raise RuntimeError(f"PLATFORM_ADMIN_MFA_AMR cannot accept single-factor methods: {', '.join(sorted(amr & SINGLE_FACTOR_AMR))}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
