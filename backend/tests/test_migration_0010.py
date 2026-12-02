"""Feature 018: migration 0010 adds oil_deliveries.amount_confirmed (default false)."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = next((Path(__file__).resolve().parents[1] / "alembic" / "versions").glob("0010_*.py"))
_spec = importlib.util.spec_from_file_location("mig0010", _PATH)
mig = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mig)


def test_revision_chain():
    assert mig.revision == "0010" and mig.down_revision == "0009"


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    op = Operations(ctx)
    mig.op = op
    fn()


def test_upgrade_adds_column_with_default_false_and_downgrade_removes_it():
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(sa.text("CREATE TABLE oil_deliveries (id INTEGER PRIMARY KEY, liters NUMERIC)"))
        c.execute(sa.text("INSERT INTO oil_deliveries (id, liters) VALUES (1, 800)"))
        _run(c, mig.upgrade)
        cols = {col["name"] for col in sa.inspect(c).get_columns("oil_deliveries")}
        assert "amount_confirmed" in cols
        assert c.execute(sa.text("SELECT amount_confirmed FROM oil_deliveries WHERE id = 1")).scalar() in (0, False)
        _run(c, mig.downgrade)
        cols = {col["name"] for col in sa.inspect(c).get_columns("oil_deliveries")}
        assert "amount_confirmed" not in cols
