"""
Application Configuration
Supports multiple environments: development, testing, production
"""

import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class BaseConfig:
    """Base configuration shared across environments."""

    # ------------------------------------------------
    # Security
    # ------------------------------------------------
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-prod")

    JWT_SECRET_KEY = os.getenv(
        "JWT_SECRET_KEY",
        "super-secret-key-change-this"
    )

    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=9)

    JSON_SORT_KEYS = False

    # ------------------------------------------------
    # Database Configuration
    # ------------------------------------------------
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME", "bias_reduction_db")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ------------------------------------------------
    # Redis Configuration
    # ------------------------------------------------
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # ------------------------------------------------
    # Encryption
    # ------------------------------------------------
    FIELD_ENCRYPTION_KEY = os.getenv("FIELD_ENCRYPTION_KEY", "")

    # ------------------------------------------------
    # Rate Limiting
    # ------------------------------------------------
    RATELIMIT_STORAGE_URL = os.getenv("REDIS_URL", "memory://")
    RATELIMIT_DEFAULT = "200 per day;50 per hour"

    # ------------------------------------------------
    # Anonymization Toggles
    # ------------------------------------------------
    ANONYMIZE_NAME = os.getenv("ANONYMIZE_NAME", "true").lower() == "true"
    ANONYMIZE_GENDER = os.getenv("ANONYMIZE_GENDER", "true").lower() == "true"
    ANONYMIZE_AGE = os.getenv("ANONYMIZE_AGE", "true").lower() == "true"
    ANONYMIZE_EMAIL = os.getenv("ANONYMIZE_EMAIL", "true").lower() == "true"
    ANONYMIZE_PHONE = os.getenv("ANONYMIZE_PHONE", "true").lower() == "true"
    ANONYMIZE_ADDRESS = os.getenv("ANONYMIZE_ADDRESS", "true").lower() == "true"
    ANONYMIZE_PHOTO_URL = os.getenv("ANONYMIZE_PHOTO_URL", "true").lower() == "true"

    # ------------------------------------------------
    # Pagination
    # ------------------------------------------------
    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100


# ------------------------------------------------
# Development Environment
# ------------------------------------------------
class DevelopmentConfig(BaseConfig):

    DEBUG = True
    SQLALCHEMY_ECHO = True

    # Optional: use SQLite locally
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DEV_DATABASE_URI",
        "sqlite:///app.db"
    )


# ------------------------------------------------
# Testing Environment
# ------------------------------------------------
class TestingConfig(BaseConfig):

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


# ------------------------------------------------
# Production Environment
# ------------------------------------------------
class ProductionConfig(BaseConfig):

    DEBUG = False

    SQLALCHEMY_POOL_RECYCLE = 280
    SQLALCHEMY_POOL_TIMEOUT = 20
    SQLALCHEMY_POOL_SIZE = 10
    SQLALCHEMY_MAX_OVERFLOW = 20


# ------------------------------------------------
# Config Map
# ------------------------------------------------
config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config():
    """
    Load configuration based on FLASK_ENV
    """

    env = os.getenv("FLASK_ENV", "production").lower()

    config_class = config_map.get(env, ProductionConfig)

    return config_class()