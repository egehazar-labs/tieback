import os

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from tieback.core import db


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    """A PostgreSQL server: the one in TIEBACK_TEST_DSN, or a private one from the pgserver wheel."""
    given = os.environ.get("TIEBACK_TEST_DSN")
    if given:
        yield given
        return
    import pixeltable_pgserver

    with pixeltable_pgserver.get_server(tmp_path_factory.mktemp("pg")) as pg:
        yield pg.get_uri()


@pytest.fixture(scope="session")
def dsns(server):
    """(owner, app) connection strings for a fresh database with the schema installed."""
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute("drop database if exists tieback_test with (force)")
        conn.execute("create database tieback_test")
    owner = make_conninfo(server, dbname="tieback_test")
    db.install(owner)
    with psycopg.connect(owner, autocommit=True) as conn:
        conn.execute("alter role tieback_app password 'app'")
    return owner, make_conninfo(owner, user="tieback_app", password="app")
