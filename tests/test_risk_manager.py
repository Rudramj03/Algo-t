"""Unit tests for the risk-management money-path logic.

These are the calculations that gate real orders and enforce the daily
loss limit, so they are tested directly and exhaustively at the boundaries.
"""
import pytest

from trading.risk_manager import RiskManager
from config import Config


@pytest.fixture
def rm():
    return RiskManager(capital=50000.0)


# ── daily_loss_limit ──────────────────────────────────────────────────────────

def test_loss_limit_base_when_flat(rm):
    # No cumulative profit -> base limit, no increments.
    assert rm.daily_loss_limit(0) == Config.BASE_DAILY_LOSS_LIMIT  # 1750


def test_loss_limit_grows_one_increment_per_threshold(rm):
    # 5000 profit -> +1 increment (500) -> 2250.
    assert rm.daily_loss_limit(5000) == 1750 + 500
    # Just under the second threshold still only one increment.
    assert rm.daily_loss_limit(9999) == 1750 + 500
    # Exactly two thresholds -> +1000.
    assert rm.daily_loss_limit(10000) == 1750 + 1000


def test_loss_limit_shrinks_when_cumulative_negative(rm):
    # Being in the red past a full threshold tightens the allowance.
    # int(-6000/5000) == -1  ->  1750 - 500 == 1250
    assert rm.daily_loss_limit(-6000) == 1250
    # Small negative truncates toward zero -> no change.
    assert rm.daily_loss_limit(-2500) == 1750


# ── can_trade ─────────────────────────────────────────────────────────────────

def test_can_trade_allows_when_within_limits(rm):
    ok, reason = rm.can_trade(today_pnl=-1000, today_trades=0, cumulative_profit=0)
    assert ok is True
    assert reason == 'OK'


def test_can_trade_blocks_exactly_at_loss_limit(rm):
    # Boundary: today_pnl == -limit must block (<=).
    ok, reason = rm.can_trade(today_pnl=-1750, today_trades=0, cumulative_profit=0)
    assert ok is False
    assert 'loss limit' in reason.lower()


def test_can_trade_allows_one_rupee_above_limit(rm):
    ok, _ = rm.can_trade(today_pnl=-1749, today_trades=0, cumulative_profit=0)
    assert ok is True


def test_can_trade_blocks_at_max_trades(rm):
    ok, reason = rm.can_trade(today_pnl=0, today_trades=Config.MAX_TRADES_PER_DAY,
                              cumulative_profit=0)
    assert ok is False
    assert 'trades per day' in reason.lower()


def test_can_trade_loss_limit_takes_priority_over_trade_count(rm):
    # Both conditions fail; loss limit is checked first.
    ok, reason = rm.can_trade(today_pnl=-5000, today_trades=99, cumulative_profit=0)
    assert ok is False
    assert 'loss limit' in reason.lower()


# ── position_size ─────────────────────────────────────────────────────────────

def test_position_size_normal(rm):
    # capital 50000, 2% risk = 1000; sl 10 pts * lot 50 = 500/lot -> 2 lots.
    res = rm.position_size(capital=50000, entry=100, sl=90, lot_size=50)
    assert res['lots'] == 2
    assert res['qty'] == 100
    assert res['risk_amt'] == 1000
    assert res['sl_pts'] == 10


def test_position_size_always_at_least_one_lot(rm):
    # A wide stop that exceeds the risk budget still returns one lot, never zero.
    res = rm.position_size(capital=50000, entry=100, sl=0, lot_size=50)
    assert res['lots'] == 1
    assert res['qty'] == 50


def test_position_size_zero_stop_distance_is_safe(rm):
    # entry == sl must not divide by zero.
    res = rm.position_size(capital=50000, entry=100, sl=100, lot_size=50)
    assert res['qty'] == 50
    assert res['risk_amt'] == 0


# ── sl_for_symbol ─────────────────────────────────────────────────────────────

def test_sl_nifty_long_subtracts_points(rm):
    assert rm.sl_for_symbol('NSE:NIFTY 50', entry=20000, direction='LONG') == \
        20000 - Config.NIFTY_SL_POINTS


def test_sl_nifty_short_adds_points(rm):
    assert rm.sl_for_symbol('NSE:NIFTY 50', entry=20000, direction='SHORT') == \
        20000 + Config.NIFTY_SL_POINTS


def test_sl_sensex_uses_sensex_points(rm):
    assert rm.sl_for_symbol('BSE:SENSEX', entry=75000, direction='LONG') == \
        75000 - Config.SENSEX_SL_POINTS


# ── risk / reward ─────────────────────────────────────────────────────────────

def test_risk_reward_ratio(rm):
    # risk 10, reward 30 -> 3.0
    assert rm.risk_reward_ratio(entry=100, sl=90, target=130) == 3.0


def test_risk_reward_ratio_zero_risk_is_zero(rm):
    assert rm.risk_reward_ratio(entry=100, sl=100, target=130) == 0


def test_is_acceptable_rr_threshold(rm):
    assert rm.is_acceptable_rr(entry=100, sl=90, target=115, min_rr=1.5) is True
    assert rm.is_acceptable_rr(entry=100, sl=90, target=114, min_rr=1.5) is False
