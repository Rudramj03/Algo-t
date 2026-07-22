"""Shared pytest fixtures.

The `client` fixture drives the real Flask app against a throwaway in-memory
SQLite database, so the P&L and risk routes are exercised end-to-end without
touching the production `algo_trading.db` or the network.
"""
import pytest

# Importing app.py only wires up the Flask app + SocketIO at module scope; it
# does NOT start the background thread or hit the broker (that happens in
# create_app(), which the tests deliberately never call).
from app import app as flask_app
from models import db


@pytest.fixture
def app():
    flask_app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',
    )
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
