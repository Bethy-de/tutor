from alembic import context

from app import models  # noqa: F401  (registers tables)
from app.database.session import Base, engine


def render_item(type_, obj, autogen_context):
    if type_ == "type" and obj.__class__.__name__ == "EncryptedText":
        return f"sa.String(length={obj.impl.length})"
    return False


with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()
