from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Конфигурация приложения. Значения подтягиваются из переменных окружения
    (или из .env файла при локальном запуске без docker).

    Если обязательное поле (без значения по умолчанию) отсутствует в окружении —
    приложение упадёт при старте с понятной ошибкой, а не тихо продолжит
    работу с None где-то в глубине кода.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # --- Database ---
    database_url: str

    # --- Kafka ---
    kafka_bootstrap_servers: str
    kafka_topic_order_created: str = "order.created"
    kafka_topic_order_processed: str = "order.processed"

    # --- App ---
    app_env: str = "local"
    debug: bool = False


settings = Settings()
