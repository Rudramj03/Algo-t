"""Main Flask application for Algo Trading Dashboard."""
import os
import json
import hmac
import logging
import threading
import time as _time
from functools import wraps
from datetime import datetime, date, timedelta

from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from flask_socketio import SocketIO, emit
from flask_sqlalchemy import SQLAlchemy

from config import Config
from models import db
from models.trade import Trade, DailyStats, Signal
from trading import zerodha
from trading.signals import SignalEngine
from trading.oi_analysis import fetch_nifty_option_chain, _mock_oi_data
from utils.helpers import (
    ist_now, is_market_open, is_near_squareoff, format_pnl, get_daily_quote
)

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(name)s: %(message)s')
log = logging.getLogger(__name__)

# ── App Setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config.from_object(Config)

# Static assets are fingerprinted with their mtime by asset() below, so they
# can be cached hard. Nginx serves /static directly in production; this covers
# running the app standalone.
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 60 * 60 * 24 * 30


@app.context_processor
def _asset_helper():
    """`asset('css/style.css')` -> '/static/css/style.css?v=<mtime>'.

    The version changes whenever the file does, which lets the cache headers
    be long-lived without serving anyone a stale bundle after a deploy.
    """
    cache: dict = {}

    def asset(path: str) -> str:
        if path not in cache or app.debug:
            try:
                stamp = int(os.path.getmtime(os.path.join(app.static_folder, path)))
            except OSError:
                stamp = 0
            cache[path] = f'/static/{path}?v={stamp}'
        return cache[path]

    return {'asset': asset}


db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='gevent',
                    logger=False, engineio_logger=False)

signal_engine = SignalEngine(capital=50000.0)

# ── Background thread state ───────────────────────────────────────────────────
_bg_running = False
_market_data_cache: dict = {}
_candles_cache: dict = {}


def get_today_stats() -> DailyStats:
    today = date.today()
    stats = DailyStats.query.filter_by(date=today).first()
    if not stats:
        prev = DailyStats.query.order_by(DailyStats.date.desc()).first()
        cum_profit = prev.cumulative_profit if prev else 0.0
        stats = DailyStats(date=today, cumulative_profit=cum_profit)
        db.session.add(stats)
        db.session.commit()
    return stats


def refresh_market_data():
    """Fetch live LTPs and candle data for both indices."""
    global _market_data_cache, _candles_cache
    symbols = [Config.NIFTY_SYMBOL, Config.SENSEX_SYMBOL]
    ltp = zerodha.get_ltp(symbols)

    for sym in symbols:
        key = 'nifty' if 'NIFTY' in sym else 'sensex'
        price = ltp.get(sym, 0)
        prev = _market_data_cache.get(key, {}).get('price', price)
        change = round(price - prev, 2)
        change_pct = round((change / prev * 100) if prev else 0, 3)

        _market_data_cache[key] = {
            'symbol': sym,
            'price': price,
            'change': change,
            'change_pct': change_pct,
            'timestamp': ist_now().isoformat(),
        }

    # Fetch 15m candles for charts
    for key, token_key in [('nifty', 'NIFTY'), ('sensex', 'SENSEX')]:
        token = zerodha.INSTRUMENT_TOKENS.get(f'{token_key}_15MIN', 256265)
        raw = zerodha.get_historical_data(
            token,
            datetime.now() - timedelta(days=5),
            datetime.now(), '15minute'
        )
        _candles_cache[key] = raw


def background_loop():
    """Main background worker: refresh data, run signals, emit via WebSocket."""
    global _bg_running
    _bg_running = True
    while _bg_running:
        try:
            with app.app_context():
                refresh_market_data()

                # Emit live prices
                socketio.emit('market_update', _market_data_cache, namespace='/')

                # Emit candle data
                candle_payload = {}
                for key, candles in _candles_cache.items():
                    candle_payload[key] = [
                        {
                            'time': int(c['date'].timestamp()) if hasattr(c['date'], 'timestamp') else 0,
                            'open': c['open'], 'high': c['high'],
                            'low': c['low'], 'close': c['close'],
                            'volume': c.get('volume', 0),
                        }
                        for c in candles[-100:]
                    ]
                socketio.emit('candle_update', candle_payload, namespace='/')

                # OI data
                oi = fetch_nifty_option_chain()
                socketio.emit('oi_update', oi, namespace='/')

                # Run signals if market is open
                if is_market_open():
                    stats = get_today_stats()
                    if not stats.trading_halted:
                        for sym_key, sym_str in [('nifty', Config.NIFTY_SYMBOL),
                                                  ('sensex', Config.SENSEX_SYMBOL)]:
                            sigs = signal_engine.run(
                                sym_str,
                                today_pnl=stats.total_pnl,
                                today_trades=stats.trade_count,
                                cumulative_profit=stats.cumulative_profit
                            )
                            for sig in sigs:
                                # Save signal to DB
                                db_sig = Signal(
                                    symbol=sym_str,
                                    signal_type=sig.get('type'),
                                    timeframe=sig.get('timeframe', '15m'),
                                    direction=sig.get('direction'),
                                    strength=sig.get('strength', 0),
                                    details=json.dumps({
                                        k: v for k, v in sig.items()
                                        if k not in ('oi_data',)
                                    })
                                )
                                db.session.add(db_sig)
                            db.session.commit()
                            if sigs:
                                socketio.emit('signal_update',
                                              {'symbol': sym_key, 'signals': sigs},
                                              namespace='/')

                # Near square-off warning
                if is_near_squareoff():
                    socketio.emit('squareoff_warning',
                                  {'message': 'Auto square-off in < 15 min!'}, namespace='/')

        except Exception as e:
            log.error(f'Background loop error: {e}', exc_info=True)

        _time.sleep(30)  # refresh every 30 seconds


# ── Auth ──────────────────────────────────────────────────────────────────────

def require_api_token(f):
    """Guard order-placing endpoints with the shared ``API_TOKEN`` secret.

    Callers must send it in the ``X-API-Token`` header. If ``API_TOKEN`` is not
    configured the endpoint refuses to serve at all. It used to fall through to
    the handler instead, which meant a missing token — the default, and what a
    forgotten .env silently produces — left the trade endpoints writable by
    anyone who could open a socket to the host.
    """
    @wraps(f)
    def wrapper(*args, **kwargs):
        expected = app.config.get('API_TOKEN', '')
        if not expected:
            log.error('API_TOKEN not configured — refusing %s. '
                      'Set API_TOKEN in .env to enable trade endpoints.',
                      request.path)
            return jsonify({'error': 'trading endpoints not configured'}), 503
        provided = request.headers.get('X-API-Token', '')
        if not (provided and hmac.compare_digest(provided, expected)):
            return jsonify({'error': 'unauthorized'}), 401
        return f(*args, **kwargs)
    return wrapper


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def welcome():
    quote = get_daily_quote()
    connected = zerodha.is_connected()
    return render_template('welcome.html', quote=quote, connected=connected)


@app.route('/dashboard')
def dashboard():
    with app.app_context():
        stats = get_today_stats()
        open_trades = Trade.query.filter_by(
            date=date.today(), status='OPEN').all()
        recent_trades = Trade.query.filter_by(
            date=date.today()).order_by(Trade.timestamp.desc()).limit(10).all()
        recent_signals = Signal.query.order_by(
            Signal.timestamp.desc()).limit(20).all()

    return render_template(
        'dashboard.html',
        stats=stats.to_dict(),
        open_trades=[t.to_dict() for t in open_trades],
        recent_trades=[t.to_dict() for t in recent_trades],
        recent_signals=[s.to_dict() for s in recent_signals],
        market_data=_market_data_cache,
        connected=zerodha.is_connected(),
        is_market_open=is_market_open(),
    )


@app.route('/trades')
def trades():
    page = request.args.get('page', 1, type=int)
    trades_q = Trade.query.order_by(Trade.timestamp.desc()).paginate(
        page=page, per_page=20)
    daily_stats = DailyStats.query.order_by(
        DailyStats.date.desc()).limit(30).all()
    return render_template('trades.html',
                           trades=trades_q,
                           daily_stats=[d.to_dict() for d in daily_stats])


@app.route('/analysis')
def analysis():
    oi = fetch_nifty_option_chain()
    return render_template('analysis.html', oi_data=oi,
                           market_data=_market_data_cache)


# ── API Endpoints ─────────────────────────────────────────────────────────────

@app.route('/api/market')
def api_market():
    return jsonify(_market_data_cache)


@app.route('/api/candles/<symbol>/<timeframe>')
def api_candles(symbol, timeframe):
    interval_map = {
        '5m': '5minute', '15m': '15minute',
        '1h': '60minute', '1d': 'day', '1w': 'week'
    }
    interval = interval_map.get(timeframe, '15minute')
    lookback = {'5m': 1, '15m': 5, '1h': 30, '1d': 365, '1w': 730}.get(timeframe, 5)
    token_key = 'NIFTY' if symbol.upper() == 'NIFTY' else 'SENSEX'
    token = zerodha.INSTRUMENT_TOKENS.get(f'{token_key}_15MIN', 256265)
    raw = zerodha.get_historical_data(
        token, datetime.now() - timedelta(days=lookback), datetime.now(), interval)
    candles = [
        {
            'time': int(c['date'].timestamp()) if hasattr(c['date'], 'timestamp') else 0,
            'open': c['open'], 'high': c['high'],
            'low': c['low'], 'close': c['close'],
            'volume': c.get('volume', 0),
        }
        for c in raw
    ]
    return jsonify({'symbol': symbol, 'timeframe': timeframe, 'candles': candles})


@app.route('/api/oi')
def api_oi():
    oi = fetch_nifty_option_chain()
    return jsonify(oi)


@app.route('/api/trade', methods=['POST'])
@require_api_token
def api_place_trade():
    data = request.json or {}
    with app.app_context():
        stats = get_today_stats()
        allowed, reason = signal_engine.risk.can_trade(
            stats.total_pnl, stats.trade_count, stats.cumulative_profit)
        if not allowed:
            return jsonify({'error': reason}), 400

        trade = Trade(
            symbol=data.get('symbol', 'NIFTY'),
            instrument=data.get('instrument', ''),
            direction=data.get('direction', 'BUY'),
            strategy=data.get('strategy', 'MANUAL'),
            entry_price=data.get('entry_price', 0),
            sl_price=data.get('sl_price', 0),
            target_price=data.get('target_price', 0),
            qty=data.get('qty', 0),
            fib_level=data.get('fib_level', ''),
            pcr_at_entry=data.get('pcr', None),
            notes=data.get('notes', ''),
        )
        db.session.add(trade)
        stats.trade_count += 1
        db.session.commit()

        socketio.emit('trade_update', trade.to_dict(), namespace='/')
        return jsonify({'status': 'ok', 'trade': trade.to_dict()})


@app.route('/api/trade/<int:trade_id>/close', methods=['POST'])
@require_api_token
def api_close_trade(trade_id):
    data = request.json or {}
    with app.app_context():
        trade = Trade.query.get_or_404(trade_id)
        # Guard against double-close: re-closing would add the P&L to the daily
        # stats a second time and could wrongly trip the trading halt.
        if trade.status != 'OPEN':
            return jsonify({'error': 'trade is not open',
                            'status': trade.status}), 409
        trade.exit_price = data.get('exit_price', trade.entry_price)
        multiplier = 1 if trade.direction == 'BUY' else -1
        trade.pnl = round((trade.exit_price - trade.entry_price) * multiplier * trade.qty, 2)
        trade.status = data.get('status', 'CLOSED')
        trade.updated_at = datetime.utcnow()

        stats = get_today_stats()
        stats.total_pnl += trade.pnl
        stats.cumulative_profit += trade.pnl
        if trade.pnl >= 0:
            stats.win_count += 1
        else:
            stats.loss_count += 1

        loss_limit = signal_engine.risk.daily_loss_limit(stats.cumulative_profit)
        if stats.total_pnl <= -loss_limit:
            stats.trading_halted = True

        db.session.commit()
        socketio.emit('trade_closed', trade.to_dict(), namespace='/')
        return jsonify({'status': 'ok', 'trade': trade.to_dict()})


@app.route('/api/stats/today')
def api_today_stats():
    with app.app_context():
        stats = get_today_stats()
        return jsonify(stats.to_dict())


@app.route('/api/stats/history')
def api_stats_history():
    stats = DailyStats.query.order_by(DailyStats.date.desc()).limit(30).all()
    return jsonify([s.to_dict() for s in stats])


@app.route('/api/signals')
def api_signals():
    signals = Signal.query.order_by(Signal.timestamp.desc()).limit(50).all()
    return jsonify([s.to_dict() for s in signals])


# ── Zerodha OAuth ─────────────────────────────────────────────────────────────

@app.route('/zerodha/login')
def zerodha_login():
    url = zerodha.get_login_url()
    return redirect(url)


@app.route('/zerodha/callback')
def zerodha_callback():
    request_token = request.args.get('request_token')
    if request_token:
        ok = zerodha.set_access_token(request_token)
        if ok:
            return redirect(url_for('dashboard'))
    return redirect(url_for('welcome'))


@app.route('/api/connection-status')
def connection_status():
    return jsonify({'connected': zerodha.is_connected(),
                    'market_open': is_market_open(),
                    'time': ist_now().strftime('%H:%M:%S IST')})


# ── Socket Events ─────────────────────────────────────────────────────────────

@socketio.on('connect')
def on_connect():
    emit('init', {
        'market': _market_data_cache,
        'connected': zerodha.is_connected(),
        'market_open': is_market_open(),
    })


@socketio.on('request_candles')
def on_request_candles(data):
    symbol = data.get('symbol', 'nifty')
    tf = data.get('timeframe', '15m')
    candles = _candles_cache.get(symbol, [])
    payload = [
        {
            'time': int(c['date'].timestamp()) if hasattr(c['date'], 'timestamp') else 0,
            'open': c['open'], 'high': c['high'],
            'low': c['low'], 'close': c['close'],
        }
        for c in candles[-150:]
    ]
    emit('candle_data', {'symbol': symbol, 'timeframe': tf, 'candles': payload})


# ── Startup ───────────────────────────────────────────────────────────────────

def create_app():
    with app.app_context():
        db.create_all()
        log.info('Database tables created.')
        # Seed initial candle cache
        try:
            refresh_market_data()
        except Exception as e:
            log.warning(f'Initial market data fetch: {e}')

    # Start background thread
    t = threading.Thread(target=background_loop, daemon=True)
    t.start()
    log.info('Background data/signal thread started.')

    return app


if __name__ == '__main__':
    create_app()
    socketio.run(app, host=Config.BIND_HOST, port=Config.PORT, debug=False)
