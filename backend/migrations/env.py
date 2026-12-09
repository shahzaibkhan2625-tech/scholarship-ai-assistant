from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

from app.core.config import migration_url, settings
from app.data.repositories.db import Base
from app.models import user  # noqa: F401  (registers User with Base.metadata)
from app.models import profile  # noqa: F401  (registers profile tables with Base.metadata)
from app.models import scholarship  # noqa: F401  (registers scholarship tables with Base.metadata)
from app.models import requirement  # noqa: F401  (registers requirements with Base.metadata)
from app.models import funding  # noqa: F401  (registers funding_details with Base.metadata)
from app.models import match  # noqa: F401  (registers matches with Base.metadata)
from app.models import audit  # noqa: F401  (registers audit_log with Base.metadata)
from app.models import llm_budget  # noqa: F401  (registers llm_budget_ledger / llm_budget_state)
from app.models import check_state  # noqa: F401  (registers source_check_state)
from app.models import classify_pending  # noqa: F401  (registers classify_pending)
from app.models import record_confirmation  # noqa: F401  (registers record_confirmation)
from app.models import merges  # noqa: F401  (registers scholarship_merges, verification_reclassification)
from app.models import llm_usage  # noqa: F401  (registers llm_usage)
from app.models import record_page  # noqa: F401  (registers record_page)

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Inject the real database URL from our Settings/.env instead of the
# hardcoded placeholder in alembic.ini.
config.set_main_option("sqlalchemy.url", migration_url(settings))

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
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
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
