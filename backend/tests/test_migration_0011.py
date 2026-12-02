"""Feature 019: migration 0011 creates meter_reading_profiles."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = next((Path(__file__).resolve().parents[1] / "alembic" / "versions").glob("0011_*.py"))
_spec = importlib.util.spec_from_file_location("mig0011", _PATH)
mig = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mig)


def _run(conn, fn):
    mig.op = Operations(MigrationContext.configure(conn))
    fn()


def test_revision_chain():
    assert mig.revision == "0011" and mig.down_revision == "0010"


def test_upgrade_creates_table_and_downgrade_drops_it():
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(sa.text("CREATE TABLE meters (id CHAR(32) PRIMARY KEY)"))
        c.execute(sa.text("CREATE TABLE users (id CHAR(32) PRIMARY KEY)"))
        _run(c, mig.upgrade)
        cols = {col["name"] for col in sa.inspect(c).get_columns("meter_reading_profiles")}
        assert {"meter_id", "recognition", "instruction", "digits", "decimals", "register",
                "updated_by_id", "updated_at"} <= cols
        _run(c, mig.downgrade)
        assert "meter_reading_profiles" not in sa.inspect(c).get_table_names()
