"""Shared pytest fixtures.

The `client` fixture drives the real Flask app against a throwaway in-memory
SQLite database, so the P&L and risk routes are exercised end-to-end without
touching the production `algo_trading.db` or the network.

The database URL is forced into the environment *before* `app` is imported.
That ordering is essential: config.py reads DATABASE_URL at import time and
Flask-SQLAlchemy binds its engine during `init_app`, so overriding
SQLALCHEMY_DATABASE_URI from inside a fixture is too late to take effect —
the tests would quietly run against the real database file, and the
`db.drop_all()` below would delete the live tables.
"""
import os

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

import pytest

# Importing app.py only wires up the Flask app + SocketIO at module scope; it
# does NOT start the background thread or hit the broker (that happens in
# create_app(), which the tests deliberately never call).
from app import app as flask_app
from models import db


@pytest.fixture
def app():
    flask_app.config.update(TESTING=True)

    # Belt and braces: whatever the config ended up being, never let
    # create_all/drop_all touch a database that lives on disk.
    uri = str(flask_app.config['SQLALCHEMY_DATABASE_URI'])
    assert ':memory:' in uri, (
        f'refusing to run tests against a non-memory database: {uri!r}'
    )

    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
