import os
from urllib.parse import quote_plus


def build_database_url() -> str:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        return database_url

    user = quote_plus(os.getenv("POSTGRES_USER", "wiremit"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", "wiremit"))
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    dbname = quote_plus(os.getenv("POSTGRES_DB", "wiremit"))
    return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"


def get_log_level() -> str:
    return os.getenv("LOG_LEVEL", "INFO").upper()
