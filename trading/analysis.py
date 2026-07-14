"""Technical analysis: EMA, pattern detection, consolidation zones."""
import numpy as np
import pandas as pd
from ta.trend import EMAIndicator
from ta.momentum import RSIIndicator
from ta.volatility import BollingerBands, AverageTrueRange


EMA_PERIOD = 7


def compute_ema(closes: pd.Series, period: int = EMA_PERIOD) -> pd.Series:
    return EMAIndicator(close=closes, window=period).ema_indicator()


def compute_rsi(closes: pd.Series, period: int = 14) -> pd.Series:
    return RSIIndicator(close=closes, window=period).rsi()


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    return AverageTrueRange(high=df['high'], low=df['low'],
                            close=df['close'], window=period).average_true_range()


def compute_bollinger(df: pd.DataFrame, period: int = 20) -> dict:
    bb = BollingerBands(close=df['close'], window=period, window_dev=2)
    return {
        'upper': bb.bollinger_hband(),
        'mid': bb.bollinger_mavg(),
        'lower': bb.bollinger_lband(),
        'pct': bb.bollinger_pband(),
    }


# ── EMA Signal Detection ──────────────────────────────────────────────────────

def detect_ema_touch(df: pd.DataFrame, period: int = EMA_PERIOD,
                     tolerance_pct: float = 0.001) -> dict:
    """
    Detect if latest candle's low/high is touching (but not breaking) 7 EMA.
    Returns signal dict or None.
    """
    df = df.copy()
    df['ema'] = compute_ema(df['close'], period)
    latest = df.iloc[-1]
    ema_val = latest['ema']
    tol = ema_val * tolerance_pct

    touch_bull = (latest['low'] <= ema_val + tol) and (latest['close'] > ema_val)
    touch_bear = (latest['high'] >= ema_val - tol) and (latest['close'] < ema_val)

    if touch_bull:
        return {'type': 'EMA_TOUCH', 'direction': 'LONG',
                'ema': ema_val, 'candle': latest.to_dict()}
    if touch_bear:
        return {'type': 'EMA_TOUCH', 'direction': 'SHORT',
                'ema': ema_val, 'candle': latest.to_dict()}
    return None


def detect_ema_break(df: pd.DataFrame, period: int = EMA_PERIOD) -> dict:
    """
    Detect if last candle closed decisively above/below 7 EMA.
    Returns signal dict or None.
    """
    df = df.copy()
    df['ema'] = compute_ema(df['close'], period)
    prev = df.iloc[-2]
    curr = df.iloc[-1]
    ema_curr = curr['ema']
    ema_prev = prev['ema']

    broke_up = prev['close'] < ema_prev and curr['close'] > ema_curr
    broke_dn = prev['close'] > ema_prev and curr['close'] < ema_curr

    if broke_up:
        return {'type': 'EMA_BREAK', 'direction': 'LONG',
                'ema': ema_curr, 'prev_close': prev['close'], 'curr_close': curr['close']}
    if broke_dn:
        return {'type': 'EMA_BREAK', 'direction': 'SHORT',
                'ema': ema_curr, 'prev_close': prev['close'], 'curr_close': curr['close']}
    return None


def detect_ema_retracement(df_15m: pd.DataFrame, df_5m: pd.DataFrame,
                            break_signal: dict) -> dict:
    """After a 15m EMA break, wait for 5m candle to retrace back to 7 EMA entry."""
    df_5m = df_5m.copy()
    df_5m['ema'] = compute_ema(df_5m['close'], EMA_PERIOD)
    latest_5m = df_5m.iloc[-1]
    ema_5m = latest_5m['ema']
    tol = ema_5m * 0.0015

    direction = break_signal['direction']
    if direction == 'LONG':
        # Price pulled back to 5m EMA from above
        retrace = abs(latest_5m['low'] - ema_5m) <= tol and latest_5m['close'] > ema_5m
    else:
        retrace = abs(latest_5m['high'] - ema_5m) <= tol and latest_5m['close'] < ema_5m

    if retrace:
        return {'type': 'EMA_RETRACEMENT', 'direction': direction,
                'ema_5m': ema_5m, 'candle': latest_5m.to_dict()}
    return None


# ── Consolidation & Pattern Detection ─────────────────────────────────────────

def detect_consolidation(df: pd.DataFrame, lookback: int = 20,
                          range_pct_threshold: float = 0.005) -> dict:
    """
    Detect if price has been consolidating in a tight range.
    Returns zone info or None.
    """
    recent = df.tail(lookback)
    zone_high = recent['high'].max()
    zone_low = recent['low'].min()
    zone_range_pct = (zone_high - zone_low) / zone_low

    if zone_range_pct <= range_pct_threshold:
        return {
            'type': 'CONSOLIDATION',
            'zone_high': round(zone_high, 2),
            'zone_low': round(zone_low, 2),
            'range_pct': round(zone_range_pct * 100, 3),
            'candles': lookback,
        }
    return None


def detect_breakout_breakdown(df: pd.DataFrame, zone: dict,
                               ema_1h: float = None) -> dict:
    """
    After consolidation zone identified, check if latest candle breaks out/down.
    If 1h EMA provided, use it as target confirmation.
    """
    if not zone:
        return None
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    zone_high = zone['zone_high']
    zone_low = zone['zone_low']

    breakout = prev['close'] < zone_high and latest['close'] > zone_high
    breakdown = prev['close'] > zone_low and latest['close'] < zone_low

    if breakout:
        target = ema_1h if ema_1h and ema_1h > latest['close'] else zone_high + (zone_high - zone_low) * 1.618
        return {'type': 'BREAKOUT', 'direction': 'LONG',
                'level': zone_high, 'target': round(target, 2)}
    if breakdown:
        target = ema_1h if ema_1h and ema_1h < latest['close'] else zone_low - (zone_high - zone_low) * 1.618
        return {'type': 'BREAKDOWN', 'direction': 'SHORT',
                'level': zone_low, 'target': round(target, 2)}
    return None


def detect_chart_pattern(df: pd.DataFrame) -> dict:
    """Basic chart pattern detection: double top/bottom, triangle."""
    highs = df['high'].values
    lows = df['low'].values
    closes = df['close'].values
    n = len(closes)
    if n < 20:
        return None

    # Double top
    recent_highs = highs[-20:]
    h_max = recent_highs.max()
    h_max_idx = np.argmax(recent_highs)
    left_high = recent_highs[:h_max_idx].max() if h_max_idx > 0 else 0
    if abs(h_max - left_high) / h_max < 0.003 and h_max_idx > 5:
        return {'pattern': 'DOUBLE_TOP', 'direction': 'SHORT',
                'level': round(h_max, 2)}

    # Double bottom
    recent_lows = lows[-20:]
    l_min = recent_lows.min()
    l_min_idx = np.argmin(recent_lows)
    left_low = recent_lows[:l_min_idx].min() if l_min_idx > 0 else float('inf')
    if abs(l_min - left_low) / l_min < 0.003 and l_min_idx > 5:
        return {'pattern': 'DOUBLE_BOTTOM', 'direction': 'LONG',
                'level': round(l_min, 2)}

    return None


# ── Combined Signal Scorer ─────────────────────────────────────────────────────

def score_signal(signal: dict, oi_data: dict, pcr: float,
                 daily_trend: str, weekly_trend: str) -> float:
    """
    Score a signal 0-1 based on confluence of indicators.
    Higher = stronger trade.
    """
    score = 0.5  # baseline

    direction = signal.get('direction', '')

    # PCR alignment
    if pcr:
        if direction == 'LONG' and pcr < 0.8:    # low PCR = bullish
            score += 0.1
        elif direction == 'SHORT' and pcr > 1.2:  # high PCR = bearish
            score += 0.1

    # OI data alignment
    if oi_data:
        call_oi = oi_data.get('call_oi', 0)
        put_oi = oi_data.get('put_oi', 0)
        if call_oi and put_oi:
            if direction == 'LONG' and put_oi > call_oi:
                score += 0.1
            elif direction == 'SHORT' and call_oi > put_oi:
                score += 0.1

    # Trend alignment
    if daily_trend == direction[:4]:  # 'LONG'/'SHOR'
        score += 0.15
    if weekly_trend == direction[:4]:
        score += 0.15

    # Signal type bonus
    if signal.get('type') == 'EMA_RETRACEMENT':
        score += 0.1  # retracements have better R:R

    return min(score, 1.0)
