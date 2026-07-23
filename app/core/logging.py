import logging

from app.core.config import settings


def setup_logging() -> None:

    level = logging.DEBUG if settings.debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    sqlalchemy_level = logging.INFO if settings.sql_echo else logging.WARNING

    logging.getLogger("sqlalchemy.engine").setLevel(sqlalchemy_level)
    logging.getLogger("aiokafka").setLevel(logging.INFO)
