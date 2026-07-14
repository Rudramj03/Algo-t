"""Fibonacci retracement and extension calculator."""
import numpy as np


FIB_RETRACEMENT_LEVELS = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
FIB_EXTENSION_LEVELS = [1.272, 1.414, 1.618, 2.0, 2.618]


def calc_retracements(swing_high: float, swing_low: float) -> dict:
    """Return price levels for each Fibonacci retracement."""
    diff = swing_high - swing_low
    levels = {}
    for lvl in FIB_RETRACEMENT_LEVELS:
        levels[f'{lvl:.3f}'] = round(swing_high - diff * lvl, 2)
    return levels


def calc_extensions(swing_high: float, swing_low: float, direction: str = 'UP') -> dict:
    """Return Fibonacci extension targets."""
    diff = swing_high - swing_low
    levels = {}
    base = swing_low if direction == 'UP' else swing_high
    sign = 1 if direction == 'UP' else -1
    for lvl in FIB_EXTENSION_LEVELS:
        levels[f'{lvl:.3f}'] = round(base + sign * diff * lvl, 2)
    return levels


def nearest_fib_level(price: float, swing_high: float, swing_low: float) -> tuple:
    """Return (level_name, level_price) of the nearest Fibonacci retracement."""
    levels = calc_retracements(swing_high, swing_low)
    nearest = min(levels.items(), key=lambda x: abs(x[1] - price))
    return nearest


def get_fib_trade_levels(swing_high: float, swing_low: float,
                          direction: str, sl_pts: float) -> dict:
    """
    Given a swing and direction, return recommended entry, SL, and targets.
    direction: 'LONG' or 'SHORT'
    """
    rets = calc_retracements(swing_high, swing_low)
    exts = calc_extensions(swing_high, swing_low, 'UP' if direction == 'LONG' else 'DOWN')

    if direction == 'LONG':
        entry_key = '0.618'
        sl_key = '0.786'
        entry = rets[entry_key]
        sl = rets[sl_key]
        targets = [rets['0.382'], rets['0.236'], rets['0.000'],
                   exts['1.272'], exts['1.618']]
    else:
        entry_key = '0.382'
        sl_key = '0.236'
        entry = rets[entry_key]
        sl = rets[sl_key]
        targets = [rets['0.618'], rets['0.786'], rets['1.000']]

    return {
        'entry': entry,
        'sl': sl,
        'targets': targets,
        'entry_fib': entry_key,
        'all_retracements': rets,
        'all_extensions': exts,
    }


def find_swing_points(highs: list, lows: list, lookback: int = 20) -> tuple:
    """Find recent swing high and swing low from price arrays."""
    recent_highs = highs[-lookback:]
    recent_lows = lows[-lookback:]
    swing_high = max(recent_highs)
    swing_low = min(recent_lows)
    return swing_high, swing_low
