"""OI (Open Interest) and PCR analysis for F&O."""
import requests
import json
import time
from datetime import datetime
from trading.fibonacci import calc_retracements, find_swing_points


NSE_OPTION_CHAIN_URL = "https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY"
BSE_OPTION_CHAIN_URL = "https://api.bseindia.com/BseIndiaAPI/api/Sensex_OptionChain/w"

_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'Accept-Language': 'en-US,en;q=0.9',
    'Referer': 'https://www.nseindia.com/',
}

_session = None
_last_fetch = 0
_cache = {}
_CACHE_TTL = 60  # seconds


def _get_session():
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(_HEADERS)
        try:
            _session.get("https://www.nseindia.com", timeout=5)
        except Exception:
            pass
    return _session


def fetch_nifty_option_chain() -> dict:
    """Fetch Nifty option chain from NSE. Returns parsed OI data."""
    global _last_fetch, _cache
    now = time.time()
    if 'nifty' in _cache and now - _last_fetch < _CACHE_TTL:
        return _cache['nifty']

    try:
        sess = _get_session()
        r = sess.get(NSE_OPTION_CHAIN_URL, timeout=10)
        r.raise_for_status()
        data = r.json()
        result = _parse_nse_option_chain(data)
        _cache['nifty'] = result
        _last_fetch = now
        return result
    except Exception as e:
        return _mock_oi_data('NIFTY')


def _parse_nse_option_chain(raw: dict) -> dict:
    """Parse NSE option chain JSON into usable OI summary."""
    try:
        records = raw['records']['data']
        spot = raw['records']['underlyingValue']
        expiry_dates = raw['records']['expiryDates']
        nearest_expiry = expiry_dates[0] if expiry_dates else None

        call_oi_by_strike = {}
        put_oi_by_strike = {}
        total_call_oi = 0
        total_put_oi = 0
        max_call_oi = 0
        max_put_oi = 0
        max_call_strike = spot
        max_put_strike = spot

        for rec in records:
            strike = rec.get('strikePrice', 0)
            expiry = rec.get('expiryDate', '')

            if expiry != nearest_expiry:
                continue

            if 'CE' in rec:
                oi = rec['CE'].get('openInterest', 0)
                call_oi_by_strike[strike] = oi
                total_call_oi += oi
                if oi > max_call_oi:
                    max_call_oi = oi
                    max_call_strike = strike

            if 'PE' in rec:
                oi = rec['PE'].get('openInterest', 0)
                put_oi_by_strike[strike] = oi
                total_put_oi += oi
                if oi > max_put_oi:
                    max_put_oi = oi
                    max_put_strike = strike

        pcr = round(total_put_oi / total_call_oi, 3) if total_call_oi else 1.0

        # Resistance = highest call OI strike, Support = highest put OI strike
        return {
            'symbol': 'NIFTY',
            'spot': spot,
            'expiry': nearest_expiry,
            'pcr': pcr,
            'total_call_oi': total_call_oi,
            'total_put_oi': total_put_oi,
            'max_call_strike': max_call_strike,   # resistance
            'max_put_strike': max_put_strike,      # support
            'max_call_oi': max_call_oi,
            'max_put_oi': max_put_oi,
            'call_oi_by_strike': call_oi_by_strike,
            'put_oi_by_strike': put_oi_by_strike,
            'timestamp': datetime.utcnow().isoformat(),
        }
    except Exception as e:
        return _mock_oi_data('NIFTY')


def _mock_oi_data(symbol: str) -> dict:
    """Return mock OI data when live fetch fails (demo/offline mode)."""
    import random
    spot = 24500 if symbol == 'NIFTY' else 81000
    return {
        'symbol': symbol,
        'spot': spot,
        'expiry': 'demo',
        'pcr': round(random.uniform(0.7, 1.4), 3),
        'total_call_oi': random.randint(2000000, 5000000),
        'total_put_oi': random.randint(2000000, 5000000),
        'max_call_strike': spot + 100 if symbol == 'NIFTY' else spot + 500,
        'max_put_strike': spot - 100 if symbol == 'NIFTY' else spot - 500,
        'max_call_oi': random.randint(500000, 1000000),
        'max_put_oi': random.randint(500000, 1000000),
        'call_oi_by_strike': {},
        'put_oi_by_strike': {},
        'timestamp': datetime.utcnow().isoformat(),
        'is_mock': True,
    }


def get_oi_fib_levels(oi_data: dict, direction: str) -> dict:
    """
    Strategy: Use high OI option strike as anchor, apply Fibonacci to find
    entry and target within that option's price range.
    """
    if not oi_data:
        return {}

    spot = oi_data.get('spot', 0)
    if direction == 'LONG':
        # Focus on highest put OI (support) strike
        anchor_strike = oi_data.get('max_put_strike', spot)
        swing_high = spot
        swing_low = anchor_strike
    else:
        # Focus on highest call OI (resistance) strike
        anchor_strike = oi_data.get('max_call_strike', spot)
        swing_high = anchor_strike
        swing_low = spot

    retracements = calc_retracements(swing_high, swing_low)
    return {
        'anchor_strike': anchor_strike,
        'direction': direction,
        'fib_levels': retracements,
        'recommended_entry': retracements.get('0.382' if direction == 'LONG' else '0.618'),
        'recommended_sl': retracements.get('0.618' if direction == 'LONG' else '0.382'),
    }


def assess_support_resistance(price: float, oi_data: dict,
                               tolerance: float = 50) -> dict:
    """
    Check if current price is near a strong support or resistance based on OI.
    Returns assessment dict.
    """
    if not oi_data:
        return {'near_support': False, 'near_resistance': False}

    max_put = oi_data.get('max_put_strike', 0)
    max_call = oi_data.get('max_call_strike', 0)
    pcr = oi_data.get('pcr', 1.0)

    near_support = abs(price - max_put) <= tolerance
    near_resistance = abs(price - max_call) <= tolerance

    support_strength = 'strong' if oi_data.get('max_put_oi', 0) > 500000 else 'moderate'
    resistance_strength = 'strong' if oi_data.get('max_call_oi', 0) > 500000 else 'moderate'

    bullish_bias = pcr > 1.0
    bearish_bias = pcr < 0.8

    return {
        'near_support': near_support,
        'near_resistance': near_resistance,
        'support_level': max_put,
        'resistance_level': max_call,
        'support_strength': support_strength,
        'resistance_strength': resistance_strength,
        'pcr': pcr,
        'bullish_bias': bullish_bias,
        'bearish_bias': bearish_bias,
        'trade_favorable_long': near_support and bullish_bias,
        'trade_favorable_short': near_resistance and bearish_bias,
    }
