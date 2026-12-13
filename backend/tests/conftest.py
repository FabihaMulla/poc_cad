"""Integration tests run against a real PostgreSQL (TEST_DATABASE_URL), and an S3 endpoint.
Locally: Postgres 16 + moto's S3 server (started here when S3_ENDPOINT is not set); in Compose: the services."""
import os
import socket
import struct

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL",
                         "postgresql+psycopg://dental:dental-dev-password@localhost:5432/dental_cad_test")
os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("JWT_SECRET", "test-secret-of-at-least-32-bytes-long")


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


_MOTO = None
if "TEST_S3_ENDPOINT" in os.environ:
    os.environ["S3_ENDPOINT"] = os.environ["S3_PUBLIC_ENDPOINT"] = os.environ["TEST_S3_ENDPOINT"]
else:
    try:
        from moto.server import ThreadedMotoServer
        _port = _free_port()
        _MOTO = ThreadedMotoServer(ip_address="127.0.0.1", port=_port, verbose=False)
        _MOTO.start()
        os.environ["S3_ENDPOINT"] = os.environ["S3_PUBLIC_ENDPOINT"] = f"http://127.0.0.1:{_port}"
    except ImportError:
        pass
os.environ["S3_BUCKET"] = "dental-cad-test"


def _db_available() -> bool:
    try:
        from sqlalchemy import create_engine, text
        with create_engine(TEST_DB, connect_args={"connect_timeout": 2}).connect() as c:
            c.execute(text("select 1"))
        return True
    except Exception:
        return False


requires_db = pytest.mark.skipif(not _db_available(), reason="TEST_DATABASE_URL not reachable")


def alembic_cfg():
    from alembic.config import Config
    here = os.path.dirname(os.path.dirname(__file__))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DB)
    return cfg


def binary_stl(n_tri: int = 4) -> bytes:
    """A small valid binary STL (a tetrahedron-ish fan)."""
    pts = [(0, 0, 0), (40, 0, 0), (0, 30, 0), (0, 0, 10)]
    tris = [(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)][:n_tri]
    body = b"".join(struct.pack("<12fH", 0, 0, 0, *pts[a], *pts[b], *pts[c], 0) for a, b, c in tris)
    return b"\0" * 80 + struct.pack("<I", len(tris)) + body
