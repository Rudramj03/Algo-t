"""Zerodha Kite Connect integration."""
import os
import json
import time
import random
import logging
from datetime import datetime, timedelta
from config import Config

log = logging.getLogger(__name__)

try:
    from kiteconnect import KiteConnect, KiteTicker
    KITE_AVAILABLE = True
except ImportError:
    KITE_AVAILABLE = False
    log.warning('kiteconnect not installed – running in demo mode')

_kite = None
_ticker = None
_connected = False
_tick_callback = None   # set by app.py to forward ticks to Socket.IO

# Live tick cache: token -> latest tick dict
_live_ticks: dict = {}


def get_kite() -> object:
    global _kite, _connected
    if not KITE_AVAILABLE:
        return None
    if _kite is None:
        _kite = KiteConnect(api_key=Config.ZERODHA_API_KEY)
        token = Config.ZERODHA_ACCESS_TOKEN
        if token:
            _kite.set_access_token(token)
            _connected = True
    return _kite


def is_connected() -> bool:
    kite = get_kite()
    if not kite:
        return False
    try:
        kite.profile()
        _connected = True
        return True
    except Exception:
        return False


def get_login_url() -> str:
    kite = get_kite()
    if kite:
        return kite.login_url()
    return '#'


def set_access_token(request_token: str) -> bool:
    """Exchange request_token for access_token after OAuth login."""
    kite = get_kite()
    if not kite:
        return False
    try:
        data = kite.generate_session(request_token,
                                     api_secret=Config.ZERODHA_API_SECRET)
        token = data['access_token']
        kite.set_access_token(token)
        # Persist token to .env
        _update_env_token(token)
        return True
    except Exception as e:
        log.error(f'Token exchange failed: {e}')
        return False


def _update_env_token(token: str):
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
    lines = []
    if os.path.exists(env_path):
        with open(env_path) as f:
            lines = f.readlines()
    updated = False
    for i, line in enumerate(lines):
        if line.startswith('ZERODHA_ACCESS_TOKEN='):
            lines[i] = f'ZERODHA_ACCESS_TOKEN={token}\n'
            updated = True
    if not updated:
        lines.append(f'ZERODHA_ACCESS_TOKEN={token}\n')
    with open(env_path, 'w') as f:
        f.writelines(lines)


# ── Market Data ───────────────────────────────────────────────────────────────

def get_ltp(symbols: list) -> dict:
    """Get last traded price for a list of symbols."""
    kite = get_kite()
    if not kite or not _connected:
        return _mock_ltp(symbols)
    try:
        data = kite.ltp(symbols)
        return {k: v['last_price'] for k, v in data.items()}
    except Exception:
        return _mock_ltp(symbols)


def get_historical_data(instrument_token: int, from_dt: datetime,
                        to_dt: datetime, interval: str) -> list:
    """Fetch OHLCV historical data."""
    kite = get_kite()
    if not kite or not _connected:
        return _mock_candles(interval)
    try:
        return kite.historical_data(instrument_token, from_dt, to_dt,
                                    interval, continuous=False)
    except Exception as e:
        log.error(f'Historical data error: {e}')
        return _mock_candles(interval)


def place_order(symbol: str, exchange: str, transaction_type: str,
                qty: int, order_type: str = 'MARKET',
                price: float = 0, sl: float = 0) -> dict:
    kite = get_kite()
    if not kite or not _connected:
        return _mock_order(symbol, transaction_type, qty, price)
    try:
        direction = KiteConnect.TRANSACTION_TYPE_BUY if transaction_type == 'BUY' \
            else KiteConnect.TRANSACTION_TYPE_SELL
        order_id = kite.place_order(
            tradingsymbol=symbol,
            exchange=exchange,
            transaction_type=direction,
            quantity=qty,
            order_type=KiteConnect.ORDER_TYPE_MARKET if order_type == 'MARKET'
                       else KiteConnect.ORDER_TYPE_LIMIT,
            price=price if order_type == 'LIMIT' else None,
            product=KiteConnect.PRODUCT_MIS,
            variety=KiteConnect.VARIETY_REGULAR,
        )
        return {'order_id': order_id, 'status': 'PLACED', 'symbol': symbol}
    except Exception as e:
        log.error(f'Order placement failed: {e}')
        return {'error': str(e)}


def place_sl_order(symbol: str, exchange: str, transaction_type: str,
                   qty: int, trigger_price: float, price: float) -> dict:
    kite = get_kite()
    if not kite or not _connected:
        return _mock_order(symbol, transaction_type, qty, trigger_price)
    try:
        direction = KiteConnect.TRANSACTION_TYPE_SELL if transaction_type == 'BUY' \
            else KiteConnect.TRANSACTION_TYPE_BUY
        order_id = kite.place_order(
            tradingsymbol=symbol,
            exchange=exchange,
            transaction_type=direction,
            quantity=qty,
            order_type=KiteConnect.ORDER_TYPE_SL,
            price=price,
            trigger_price=trigger_price,
            product=KiteConnect.PRODUCT_MIS,
            variety=KiteConnect.VARIETY_REGULAR,
        )
        return {'order_id': order_id, 'status': 'SL_PLACED'}
    except Exception as e:
        log.error(f'SL order failed: {e}')
        return {'error': str(e)}


def get_positions() -> list:
    kite = get_kite()
    if not kite or not _connected:
        return []
    try:
        pos = kite.positions()
        return pos.get('day', [])
    except Exception:
        return []


def get_orders() -> list:
    kite = get_kite()
    if not kite or not _connected:
        return []
    try:
        return kite.orders()
    except Exception:
        return []


# ── KiteTicker (live streaming) ───────────────────────────────────────────────

def start_ticker(on_tick_fn):
    """Start KiteTicker WebSocket streaming for Nifty and Sensex tokens."""
    global _ticker, _tick_callback
    _tick_callback = on_tick_fn

    if not KITE_AVAILABLE or not _connected:
        log.info('Ticker skipped – not connected to Zerodha')
        return

    tokens = list(set(INSTRUMENT_TOKENS.values()))  # unique token list

    def _on_ticks(ws, ticks):
        for tick in ticks:
            token = tick.get('instrument_token')
            _live_ticks[token] = tick
            if _tick_callback:
                try:
                    _tick_callback(tick)
                except Exception as e:
                    log.error(f'Tick callback error: {e}')

    def _on_connect(ws, response):
        log.info('KiteTicker connected')
        ws.subscribe(tokens)
        ws.set_mode(ws.MODE_FULL, tokens)

    def _on_error(ws, code, reason):
        log.error(f'KiteTicker error {code}: {reason}')

    def _on_close(ws, code, reason):
        log.warning(f'KiteTicker closed {code}: {reason}')

    kite = get_kite()
    if not kite:
        return

    _ticker = KiteTicker(Config.ZERODHA_API_KEY, Config.ZERODHA_ACCESS_TOKEN)
    _ticker.on_ticks = _on_ticks
    _ticker.on_connect = _on_connect
    _ticker.on_error = _on_error
    _ticker.on_close = _on_close
    _ticker.connect(threaded=True)
    log.info(f'KiteTicker started for tokens: {tokens}')


def stop_ticker():
    global _ticker
    if _ticker:
        try:
            _ticker.close()
        except Exception:
            pass
        _ticker = None


def get_live_tick(token: int) -> dict:
    return _live_ticks.get(token, {})


# ── Mock Data (offline/demo mode) ─────────────────────────────────────────────

_BASE_PRICES = {'NSE:NIFTY 50': 24500.0, 'BSE:SENSEX': 81000.0}
_mock_tick = 0

def _mock_ltp(symbols: list) -> dict:
    global _mock_tick
    _mock_tick += 1
    result = {}
    for s in symbols:
        base = _BASE_PRICES.get(s, 100.0)
        noise = random.uniform(-0.002, 0.002)
        intraday = 50 * (0.5 - abs(0.5 - (_mock_tick % 200) / 200))
        result[s] = round(base + base * noise + intraday, 2)
    return result


def _mock_candles(interval: str, bars: int = 100) -> list:
    """Generate synthetic OHLCV candles for demo."""
    candles = []
    now = datetime.now()
    mins = {'minute': 1, '5minute': 5, '15minute': 15, '60minute': 60,
            'day': 1440, 'week': 10080}.get(interval, 15)
    price = 24500.0
    for i in range(bars, 0, -1):
        dt = now - timedelta(minutes=mins * i)
        change = random.uniform(-0.008, 0.008)
        open_ = price
        close = round(price * (1 + change), 2)
        high = round(max(open_, close) * (1 + random.uniform(0, 0.003)), 2)
        low = round(min(open_, close) * (1 - random.uniform(0, 0.003)), 2)
        volume = random.randint(5000, 50000)
        candles.append({'date': dt, 'open': open_, 'high': high,
                        'low': low, 'close': close, 'volume': volume})
        price = close
    return candles


def _mock_order(symbol, transaction_type, qty, price) -> dict:
    return {
        'order_id': f'DEMO{int(time.time()*1000)}',
        'status': 'DEMO_PLACED',
        'symbol': symbol,
        'transaction_type': transaction_type,
        'qty': qty,
        'price': price,
    }


# Instrument token lookup (hardcoded for demo)
INSTRUMENT_TOKENS = {
    'NIFTY_15MIN': 256265,
    'NIFTY_5MIN': 256265,
    'NIFTY_1H': 256265,
    'NIFTY_DAY': 256265,
    'SENSEX_15MIN': 265,
    'SENSEX_5MIN': 265,
}
