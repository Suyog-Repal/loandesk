from alembic import context

from app.db import Base, database_status, get_engine

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    # Checked first because a failed connection would print the host and user in a traceback.
    if (status := database_status()) != "ok":
        raise SystemExit(f"database: {status}")
    with get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
