"""The migrations are what a real database gets, so check them against the models."""

from alembic import command
from alembic.config import Config

from tests.conftest import ROOT


def test_the_migrations_and_the_models_agree():
    command.check(Config(ROOT / "alembic.ini"))


def test_the_migrations_can_be_undone():
    config = Config(ROOT / "alembic.ini")

    command.downgrade(config, "base")
    command.upgrade(config, "head")
