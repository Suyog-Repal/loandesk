from alembic import context

import app.tables  # noqa: F401  registers the tables
from app.db import Base, is_reachable, migration_engine

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = migration_engine()
    # Checked first because a failed connection would print the host and user in a traceback.
    if not is_reachable(engine):
        raise SystemExit("database: unavailable")
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
