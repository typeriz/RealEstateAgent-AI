from __future__ import annotations

import pytest
from sqlalchemy import text

from app.core.database import engine


def test_postgres_runtime_enables_vector_extension():
    if engine.dialect.name != "postgresql":
        pytest.skip("vector extension check only applies to Postgres-backed runs")

    with engine.connect() as connection:
        extension_name = connection.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one()

    assert extension_name == "vector"
