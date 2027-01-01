import os

from alembic import command
from alembic.config import Config

from tests.conftest import BACKEND


def test_migrations_match_the_models():
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    command.check(cfg)  # raises if a model change has no migration
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
