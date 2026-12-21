from celery.signals import setup_logging

from documind.core.celery import create_celery_app
from documind.core.config import Settings
from documind.core.logging_config import configure_logging

settings = Settings()
app = create_celery_app(settings)


@setup_logging.connect
def configure_worker_logging(**_: object) -> None:
    configure_logging(settings.log_level)
