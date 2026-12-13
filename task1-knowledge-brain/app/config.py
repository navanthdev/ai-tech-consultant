
"""Runtime settings for the knowledge brain.

Secrets and crawl limits come from the environment. Defaults stay small so a
full sitemap crawl is an explicit choice on an 8GB laptop.
"""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )

    host: str = Field(
        default="0.0.0.0",
        validation_alias=AliasChoices("TASK1_HOST"),
    )

    port: int = Field(
        default=8001,
        gt=0,
        le=65535,
        validation_alias=AliasChoices("TASK1_PORT"),
    )

    sitemap_url: str = Field(
        default="https://support.brilliantdirectories.com/support/sitemap.xml",
        validation_alias=AliasChoices("SITEMAP_URL", "TASK1_SITEMAP_URL"),
    )

    anthropic_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "LLM_API_KEY"),
    )

    anthropic_model: str = Field(
        default="claude-3-5-haiku-latest",
        validation_alias=AliasChoices("ANTHROPIC_MODEL"),
    )

    crawl_delay_seconds: float = Field(
        default=1.0,
        ge=0,
        validation_alias=AliasChoices("CRAWL_DELAY_SECONDS"),
    )

    crawl_timeout_seconds: float = Field(
        default=20.0,
        gt=0,
        validation_alias=AliasChoices("CRAWL_TIMEOUT_SECONDS"),
    )

    crawl_max_retries: int = Field(
        default=2,
        ge=0,
        validation_alias=AliasChoices("CRAWL_MAX_RETRIES"),
    )

    crawl_max_pages: int = Field(
        default=20,
        gt=0,
        validation_alias=AliasChoices("CRAWL_MAX_PAGES"),
    )

    scheduled_crawl_max_pages: int = Field(
    default=0,
    ge=0,
    validation_alias=AliasChoices("SCHEDULED_CRAWL_MAX_PAGES"),
    )

    user_agent: str = Field(
        default="BusinessLabsAIConsultant/0.1 (educational; polite crawler)",
        validation_alias=AliasChoices("CRAWL_USER_AGENT"),
    )

    mysql_host: str = Field(
        default="localhost",
        validation_alias=AliasChoices("MYSQL_HOST"),
    )

    mysql_port: int = Field(
        default=3306,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("MYSQL_PORT"),
    )

    mysql_user: str = Field(
        default="root",
        validation_alias=AliasChoices("MYSQL_USER"),
    )

    mysql_password: str = Field(
        default="",
        validation_alias=AliasChoices("MYSQL_PASSWORD"),
    )

    mysql_database: str = Field(
        default="knowledge_brain",
        validation_alias=AliasChoices("MYSQL_DATABASE"),
    )

    voyage_api_key: str = Field(
    default="",
    validation_alias=AliasChoices("VOYAGE_API_KEY"),
    )

    voyage_model: str = Field(
    default="voyage-4",
    validation_alias=AliasChoices("VOYAGE_MODEL"),
    )
    
    anthropic_base_url: str = Field(
    default="https://api.aicredits.in",
    validation_alias=AliasChoices("ANTHROPIC_BASE_URL"),
    )
settings = Settings()
