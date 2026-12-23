import os
import ssl
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

import app.models  # noqa: F401 - register models with Base.metadata
from app.core.config import get_settings, normalize_postgres_url
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
# Prefer direct (non-pooled) DATABASE_URL_UNPOOLED for Alembic migrations per Neon best practices,
# unless caller explicitly supplied DATABASE_URL in process env without DATABASE_URL_UNPOOLED.
if "DATABASE_URL" in os.environ and "DATABASE_URL_UNPOOLED" not in os.environ:
    migration_url = normalize_postgres_url(os.environ["DATABASE_URL"])
else:
    migration_url = settings.DATABASE_URL_UNPOOLED or settings.DATABASE_URL

config.set_main_option("sqlalchemy.url", migration_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url") or ""
    connect_args: dict[str, object] = {}
    if (
        url.startswith("postgresql+pg8000://")
        and "localhost" not in url
        and "127.0.0.1" not in url
    ):
        connect_args["ssl_context"] = ssl.create_default_context()

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
