"""End-to-end tests for the trade P&L and risk-halt API paths.

This is the money path: placing a trade, closing it, and the daily-loss-limit
halt that stops further trading. A sign error here loses real money silently,
so it is tested against the real route + database.
"""


def _place(client, **kw):
    body = {'symbol': 'NIFTY', 'entry_price': 100, 'qty': 50, 'direction': 'BUY'}
    body.update(kw)
    return client.post('/api/trade', json=body)


def test_place_trade_succeeds_and_counts(client):
    r = _place(client)
    assert r.status_code == 200
    data = r.get_json()
    assert data['status'] == 'ok'
    assert data['trade']['id'] is not None
    # The trade counter advanced.
    stats = client.get('/api/stats/today').get_json()
    assert stats['trade_count'] == 1


def test_long_profit_pnl(client):
    """BUY 100 -> exit 120, qty 50 -> +1000."""
    tid = _place(client, entry_price=100, qty=50, direction='BUY').get_json()['trade']['id']
    r = client.post(f'/api/trade/{tid}/close', json={'exit_price': 120})
    trade = r.get_json()['trade']
    assert trade['pnl'] == 1000.0
    stats = client.get('/api/stats/today').get_json()
    assert stats['total_pnl'] == 1000.0
    assert stats['win_count'] == 1


def test_short_sign_is_inverted(client):
    """SELL 100 -> exit 90, qty 50 -> +500 (a short profits when price falls)."""
    tid = _place(client, entry_price=100, qty=50, direction='SELL').get_json()['trade']['id']
    trade = client.post(f'/api/trade/{tid}/close', json={'exit_price': 90}).get_json()['trade']
    assert trade['pnl'] == 500.0


def test_long_loss_records_as_loss(client):
    tid = _place(client, entry_price=100, qty=50, direction='BUY').get_json()['trade']['id']
    trade = client.post(f'/api/trade/{tid}/close', json={'exit_price': 90}).get_json()['trade']
    assert trade['pnl'] == -500.0
    stats = client.get('/api/stats/today').get_json()
    assert stats['loss_count'] == 1
    assert stats['win_count'] == 0


def test_loss_beyond_limit_halts_trading(client):
    """A loss past the daily limit halts trading and blocks the next order."""
    # BUY 100 -> exit 60, qty 50 -> -2000, past the 1750 base limit.
    tid = _place(client, entry_price=100, qty=50, direction='BUY').get_json()['trade']['id']
    client.post(f'/api/trade/{tid}/close', json={'exit_price': 60})

    stats = client.get('/api/stats/today').get_json()
    assert stats['total_pnl'] == -2000.0
    assert stats['trading_halted'] is True

    # The next attempt to place a trade is rejected by the risk gate.
    r = _place(client)
    assert r.status_code == 400
    assert 'loss limit' in r.get_json()['error'].lower()


def test_max_trades_per_day_enforced(client):
    # MAX_TRADES_PER_DAY == 3; the 4th placement is rejected.
    for _ in range(3):
        assert _place(client).status_code == 200
    r = _place(client)
    assert r.status_code == 400
    assert 'trades per day' in r.get_json()['error'].lower()


def test_close_missing_trade_returns_404(client):
    assert client.post('/api/trade/999999/close', json={'exit_price': 100}).status_code == 404


def test_double_close_is_rejected_and_pnl_counts_once(client):
    """Re-closing a trade must not double-count its P&L into the daily stats."""
    tid = _place(client, entry_price=100, qty=50, direction='BUY').get_json()['trade']['id']
    first = client.post(f'/api/trade/{tid}/close', json={'exit_price': 120})
    assert first.status_code == 200
    assert first.get_json()['trade']['pnl'] == 1000.0

    # A second close of the same trade is rejected...
    second = client.post(f'/api/trade/{tid}/close', json={'exit_price': 120})
    assert second.status_code == 409
    assert second.get_json()['status'] == 'CLOSED'

    # ...and the P&L was only counted once.
    stats = client.get('/api/stats/today').get_json()
    assert stats['total_pnl'] == 1000.0
    assert stats['win_count'] == 1
