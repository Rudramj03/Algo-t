"""Unit tests for the Fibonacci retracement/extension calculator."""
import pytest

from trading import fibonacci as fib


# ── retracements ──────────────────────────────────────────────────────────────

def test_retracement_endpoints():
    levels = fib.calc_retracements(swing_high=110, swing_low=100)
    # 0.0 sits at the high, 1.0 at the low.
    assert levels['0.000'] == 110.0
    assert levels['1.000'] == 100.0


def test_retracement_midpoint_and_golden():
    levels = fib.calc_retracements(swing_high=110, swing_low=100)
    assert levels['0.500'] == 105.0
    # 110 - 10*0.618 = 103.82
    assert levels['0.618'] == 103.82


# ── extensions ────────────────────────────────────────────────────────────────

def test_extensions_up_project_above_swing():
    exts = fib.calc_extensions(swing_high=110, swing_low=100, direction='UP')
    # base = low (100), 100 + 10*1.272 = 112.72
    assert exts['1.272'] == 112.72
    assert exts['1.618'] == 116.18


def test_extensions_down_project_below_swing():
    exts = fib.calc_extensions(swing_high=110, swing_low=100, direction='DOWN')
    # base = high (110), 110 - 10*1.272 = 97.28
    assert exts['1.272'] == 97.28


# ── nearest level ─────────────────────────────────────────────────────────────

def test_nearest_fib_level_picks_closest():
    name, price = fib.nearest_fib_level(103.9, swing_high=110, swing_low=100)
    assert name == '0.618'      # 103.82 is the closest level to 103.9
    assert price == 103.82


# ── trade levels ──────────────────────────────────────────────────────────────

def test_long_trade_levels_use_618_entry_786_stop():
    out = fib.get_fib_trade_levels(swing_high=110, swing_low=100,
                                   direction='LONG', sl_pts=12)
    assert out['entry_fib'] == '0.618'
    assert out['entry'] == 103.82           # rets['0.618']
    assert out['sl'] == fib.calc_retracements(110, 100)['0.786']
    # Stop sits below entry for a long.
    assert out['sl'] < out['entry']
    assert len(out['targets']) == 5


def test_short_trade_levels_stop_above_entry():
    out = fib.get_fib_trade_levels(swing_high=110, swing_low=100,
                                   direction='SHORT', sl_pts=12)
    assert out['entry_fib'] == '0.382'
    assert out['sl'] > out['entry']         # stop above entry for a short


# ── swing detection ───────────────────────────────────────────────────────────

def test_find_swing_points_within_lookback():
    highs = [1, 2, 3, 9, 5, 6]
    lows = [1, 0, 3, 2, 5, 4]
    sh, sl = fib.find_swing_points(highs, lows, lookback=4)
    # Only the last 4 elements are considered.
    assert sh == 9     # max(3,9,5,6)
    assert sl == 2     # min(3,2,5,4)
