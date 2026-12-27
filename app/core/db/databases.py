from fastapi import FastAPI
from tortoise import Tortoise
from tortoise.contrib.fastapi import register_tortoise

from app.core import config

TORTOISE_APP_MODELS = [
    "aerich.models",
    "app.models.guardians",
    "app.models.children",
    "app.models.prescriptions",
    "app.models.medications",
    "app.models.guides",
    "app.models.push_tokens",
    "app.models.medication_alarms",
    "app.models.medication_dose_logs",
    "app.models.medication_as_needed_logs",
    "app.models.home_medications",
    "app.models.home_medication_dose_logs",
    "app.models.child_shares",
    "app.models.child_consents",
    "app.models.medication_requests",
    "app.models.signup_email_codes",
    "app.models.guardian_consents",
    "app.models.temporary_shares",
    "app.models.social_accounts",
    "app.models.health_records",
    "app.models.chat_messages",
]

TORTOISE_ORM = {
    "connections": {
        "default": {
            "engine": "tortoise.backends.mysql",
            "dialect": "asyncmy",
            "credentials": {
                "host": config.DB_HOST,
                "port": config.DB_PORT,
                "user": config.DB_USER,
                "password": config.DB_PASSWORD,
                "database": config.DB_NAME,
                "connect_timeout": config.DB_CONNECT_TIMEOUT,
                "maxsize": config.DB_CONNECTION_POOL_MAXSIZE,
            },
        },
    },
    "apps": {
        "models": {
            "models": TORTOISE_APP_MODELS,
        },
    },
    "timezone": "Asia/Seoul",
}


def initialize_tortoise(app: FastAPI) -> None:
    Tortoise.init_models(TORTOISE_APP_MODELS, "models")
    register_tortoise(app, config=TORTOISE_ORM)
