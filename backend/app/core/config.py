from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read configuration from environment variables and an optional local file."""

    model_config = SettingsConfigDict(
        env_prefix="HISSIYAT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    service_name: str = "Hissiyat API"
    environment: Literal["development", "test", "production"] = "development"
    local_text_analysis: Literal["0", "1"] = "0"
    local_research: Literal["0", "1"] = "0"
    workspace_persistence: bool = False
    workspace_wiki_exact_only: bool = False
    local_interpretation: Literal["0", "1"] = "0"
    local_interpretation_model_disabled: bool = False
    local_interpretation_port: int = Field(default=8091, ge=1024, le=65535)
    bluesky_approved_request: SecretStr | None = Field(default=None, repr=False)
    lemmy_approved_request: SecretStr | None = Field(default=None, repr=False)
    wikimedia_approved_request: SecretStr | None = Field(default=None, repr=False)
    civil_approved_request: SecretStr | None = Field(default=None, repr=False)
    google_trends_approved_request: SecretStr | None = Field(default=None, repr=False)
    google_trends_api_key: SecretStr | None = Field(default=None, repr=False)
    google_trends_summary_contract: SecretStr | None = Field(default=None, repr=False)
    gemini_api_key: SecretStr | None = Field(default=None, repr=False)
    gemini_model: str = "gemini-2.5-flash"
    nlp_engine: Literal["auto", "hybrid_gpu", "lexical"] = "lexical"
    hybrid_model_id: str = "Qwen/Qwen2.5-3B-Instruct"
    local_analysis_model_dir: Path | None = Field(default=None, repr=False)
    local_polis_directory: Path | None = Field(default=None, repr=False)

    database_host: str = "127.0.0.1"
    database_port: int = Field(default=55432, ge=1, le=65535)
    database_name: str | None = None
    database_user: str | None = None
    database_password: SecretStr | None = Field(default=None, repr=False)
    database_connect_timeout: int = Field(default=3, ge=1, le=30)
    database_pool_timeout: int = Field(default=2, ge=1, le=30)
    database_statement_timeout_ms: int = Field(default=3000, ge=1, le=30000)

    @field_validator("database_host", "database_name", "database_user")
    @classmethod
    def reject_blank_database_settings(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Database settings must not be blank.")
        return value

    @field_validator("database_password")
    @classmethod
    def reject_blank_database_password(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value().strip():
            raise ValueError("Database password must not be blank.")
        return value

    @property
    def database_is_configured(self) -> bool:
        return all(
            value is not None
            for value in (self.database_name, self.database_user, self.database_password)
        )
