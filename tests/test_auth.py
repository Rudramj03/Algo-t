"""Tests for the API_TOKEN gate on order-placing endpoints.

These are live-money endpoints (place / close real orders). When API_TOKEN is
configured, requests without the matching X-API-Token header must be rejected.
"""
import pytest


@pytest.fixture
def secured_client(app):
    """A client whose app requires an API token for trade endpoints."""
    app.config['API_TOKEN'] = 's3cret'
    client = app.test_client()
    yield client
    app.config['API_TOKEN'] = ''


def _place_body():
    return {'symbol': 'NIFTY', 'entry_price': 100, 'qty': 50, 'direction': 'BUY'}


def test_place_without_token_is_unauthorized(secured_client):
    r = secured_client.post('/api/trade', json=_place_body())
    assert r.status_code == 401
    assert r.get_json()['error'] == 'unauthorized'


def test_place_with_wrong_token_is_unauthorized(secured_client):
    r = secured_client.post('/api/trade', json=_place_body(),
                            headers={'X-API-Token': 'nope'})
    assert r.status_code == 401


def test_place_with_correct_token_succeeds(secured_client):
    r = secured_client.post('/api/trade', json=_place_body(),
                            headers={'X-API-Token': 's3cret'})
    assert r.status_code == 200
    assert r.get_json()['status'] == 'ok'


def test_close_without_token_is_unauthorized(secured_client):
    tid = secured_client.post(
        '/api/trade', json=_place_body(),
        headers={'X-API-Token': 's3cret'}).get_json()['trade']['id']
    r = secured_client.post(f'/api/trade/{tid}/close', json={'exit_price': 120})
    assert r.status_code == 401


def test_endpoints_refuse_when_token_unset(app):
    """An unconfigured API_TOKEN must close these endpoints, not open them.

    This used to fall through to the handler, so a missing .env silently left
    the trade endpoints writable by anyone who could reach the host.
    """
    app.config['API_TOKEN'] = ''
    r = app.test_client().post('/api/trade', json=_place_body())
    assert r.status_code == 503
    assert 'not configured' in r.get_json()['error']
