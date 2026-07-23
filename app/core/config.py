from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Database ---
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "postgres"
    postgres_port: int = 5432

    database_url_override: str | None = Field(
        default=None, validation_alias="DATABASE_URL"
    )

    # --- Kafka ---
    kafka_bootstrap_servers: str
    kafka_topic_order_created: str = "order.created"
    kafka_topic_order_processed: str = "order.processed"

    # --- App ---
    app_env: str = "local"
    debug: bool = False
    sql_echo: bool = False

    # --- Retention (чистка вспомогательных таблиц) ---
    # Сколько держать записи об обработанных событиях (защита от повторов при
    # at-least-once). Должно с запасом покрывать окно возможной переотправки.
    processed_events_retention_days: int = 7
    outbox_retention_days: int = 1

    @computed_field
    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
