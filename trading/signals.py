"""Signal engine: orchestrates all strategies and emits trade signals."""
import json
import logging
import pandas as pd
from datetime import datetime, timedelta

from trading.analysis import (
    compute_ema, detect_ema_touch, detect_ema_break,
    detect_ema_retracement, detect_consolidation,
    detect_breakout_breakdown, detect_chart_pattern, score_signal
)
from trading.fibonacci import (
    get_fib_trade_levels, find_swing_points, calc_retracements
)
from trading.oi_analysis import (
    fetch_nifty_option_chain, assess_support_resistance, get_oi_fib_levels
)
from trading.risk_manager import RiskManager
from trading import zerodha

log = logging.getLogger(__name__)


class SignalEngine:
    def __init__(self, capital: float = 50000.0):
        self.risk = RiskManager(capital)
        self._last_signals: dict = {}

    def candles_to_df(self, candles: list) -> pd.DataFrame:
        if not candles:
            return pd.DataFrame()
        df = pd.DataFrame(candles)
        df.columns = [c.lower() for c in df.columns]
        df['close'] = df['close'].astype(float)
        df['high'] = df['high'].astype(float)
        df['low'] = df['low'].astype(float)
        df['open'] = df['open'].astype(float)
        return df

    def fetch_all_candles(self, symbol: str) -> dict:
        """Fetch 5m, 15m, 1h, daily, weekly candles for a symbol."""
        now = datetime.now()
        token_key = 'NIFTY' if 'NIFTY' in symbol.upper() else 'SENSEX'
        token = zerodha.INSTRUMENT_TOKENS.get(f'{token_key}_15MIN', 256265)

        intervals = {
            '5m':  ('5minute',  now - timedelta(days=1)),
            '15m': ('15minute', now - timedelta(days=5)),
            '1h':  ('60minute', now - timedelta(days=30)),
            'day': ('day',      now - timedelta(days=365)),
            'week':('week',     now - timedelta(days=365*3)),
        }
        dfs = {}
        for key, (interval, from_dt) in intervals.items():
            raw = zerodha.get_historical_data(token, from_dt, now, interval)
            dfs[key] = self.candles_to_df(raw)
        return dfs

    def get_trend(self, df: pd.DataFrame, period: int = 7) -> str:
        """Return 'LONG' or 'SHORT' based on EMA slope."""
        if df.empty or len(df) < period + 2:
            return 'NEUTRAL'
        ema = compute_ema(df['close'], period)
        if ema.iloc[-1] > ema.iloc[-3]:
            return 'LONG'
        return 'SHORT'

    def run(self, symbol: str, today_pnl: float, today_trades: int,
            cumulative_profit: float) -> list:
        """
        Run all strategies for a symbol. Returns list of signal dicts.
        Each signal includes: type, direction, entry, sl, target, strength, strategy.
        """
        allowed, reason = self.risk.can_trade(today_pnl, today_trades, cumulative_profit)
        if not allowed:
            log.info(f'Trading halted: {reason}')
            return []

        signals = []
        try:
            dfs = self.fetch_all_candles(symbol)
            df_5m = dfs.get('5m', pd.DataFrame())
            df_15m = dfs.get('15m', pd.DataFrame())
            df_1h = dfs.get('1h', pd.DataFrame())
            df_day = dfs.get('day', pd.DataFrame())
            df_week = dfs.get('week', pd.DataFrame())

            if df_15m.empty:
                return []

            oi_data = fetch_nifty_option_chain() if 'NIFTY' in symbol.upper() else {}
            pcr = oi_data.get('pcr', 1.0)
            spot = oi_data.get('spot') or (df_15m['close'].iloc[-1] if not df_15m.empty else 0)

            daily_trend = self.get_trend(df_day)
            weekly_trend = self.get_trend(df_week)
            ema_1h = compute_ema(df_1h['close'], 7).iloc[-1] if not df_1h.empty else None

            # ── Strategy 1: 15m 7 EMA Touch ──────────────────────────────────
            touch_sig = detect_ema_touch(df_15m)
            if touch_sig:
                direction = touch_sig['direction']
                sr_assess = assess_support_resistance(spot, oi_data)
                favorable = (direction == 'LONG' and sr_assess.get('trade_favorable_long')) or \
                            (direction == 'SHORT' and sr_assess.get('trade_favorable_short'))
                if favorable:
                    sw_high, sw_low = find_swing_points(
                        df_15m['high'].tolist(), df_15m['low'].tolist())
                    fib = get_fib_trade_levels(sw_high, sw_low, direction,
                                              self.risk.nifty_sl)
                    entry = fib['entry']
                    sl = self.risk.sl_for_symbol(symbol, entry, direction)
                    targets = fib['targets']
                    target1 = targets[0] if targets else entry
                    if self.risk.is_acceptable_rr(entry, sl, target1):
                        strength = score_signal(touch_sig, oi_data, pcr,
                                                daily_trend, weekly_trend)
                        signals.append({
                            'strategy': 'EMA_TOUCH_15M',
                            'type': 'EMA_TOUCH',
                            'direction': direction,
                            'entry': entry,
                            'sl': sl,
                            'targets': targets[:3],
                            'strength': strength,
                            'fib_level': fib['entry_fib'],
                            'pcr': pcr,
                            'oi_data': oi_data,
                            'timeframe': '15m',
                        })

            # ── Strategy 2: 15m EMA Break → 5m Retracement ───────────────────
            break_sig = detect_ema_break(df_15m)
            if break_sig and not df_5m.empty:
                retrace_sig = detect_ema_retracement(df_15m, df_5m, break_sig)
                if retrace_sig:
                    direction = retrace_sig['direction']
                    ema_entry = retrace_sig['ema_5m']
                    sl = self.risk.sl_for_symbol(symbol, ema_entry, direction)
                    sw_high, sw_low = find_swing_points(
                        df_15m['high'].tolist(), df_15m['low'].tolist())
                    rets = calc_retracements(sw_high, sw_low)
                    target = rets.get('0.000') if direction == 'LONG' else rets.get('1.000')
                    target = target or ema_entry
                    if self.risk.is_acceptable_rr(ema_entry, sl, target):
                        strength = score_signal(retrace_sig, oi_data, pcr,
                                                daily_trend, weekly_trend)
                        signals.append({
                            'strategy': 'EMA_BREAK_RETRACE_5M',
                            'type': 'EMA_RETRACEMENT',
                            'direction': direction,
                            'entry': ema_entry,
                            'sl': sl,
                            'targets': [target],
                            'strength': strength,
                            'timeframe': '5m',
                            'pcr': pcr,
                        })

            # ── Strategy 3: Consolidation Breakout/Breakdown (1h EMA target) ──
            consolidation = detect_consolidation(df_15m, lookback=24)
            if consolidation:
                bo_sig = detect_breakout_breakdown(df_15m, consolidation,
                                                   ema_1h=float(ema_1h) if ema_1h is not None else None)
                if bo_sig:
                    direction = bo_sig['direction']
                    entry = df_15m['close'].iloc[-1]
                    sl = self.risk.sl_for_symbol(symbol, entry, direction)
                    target = bo_sig['target']
                    if self.risk.is_acceptable_rr(entry, sl, target):
                        strength = score_signal(bo_sig, oi_data, pcr,
                                                daily_trend, weekly_trend)
                        signals.append({
                            'strategy': 'CONSOLIDATION_BREAKOUT',
                            'type': bo_sig['type'],
                            'direction': direction,
                            'entry': entry,
                            'sl': sl,
                            'targets': [target],
                            'strength': strength,
                            'zone': consolidation,
                            'timeframe': '15m',
                            'pcr': pcr,
                        })

            # ── Strategy 4: OI Fibonacci (high OI option fib) ─────────────────
            if oi_data and not df_15m.empty:
                curr_price = df_15m['close'].iloc[-1]
                sr = assess_support_resistance(curr_price, oi_data)
                for direction in ['LONG', 'SHORT']:
                    if (direction == 'LONG' and sr.get('trade_favorable_long')) or \
                       (direction == 'SHORT' and sr.get('trade_favorable_short')):
                        oi_fib = get_oi_fib_levels(oi_data, direction)
                        entry = oi_fib.get('recommended_entry', curr_price)
                        sl = self.risk.sl_for_symbol(symbol, entry, direction)
                        target_fib = calc_retracements(
                            oi_data.get('max_call_strike', curr_price + 200),
                            oi_data.get('max_put_strike', curr_price - 200)
                        )
                        target = target_fib.get('0.000') if direction == 'LONG' \
                            else target_fib.get('1.000')
                        if target and self.risk.is_acceptable_rr(entry, sl, target):
                            strength = score_signal({'type': 'OI_FIB', 'direction': direction},
                                                    oi_data, pcr, daily_trend, weekly_trend)
                            signals.append({
                                'strategy': 'OI_FIB',
                                'type': 'OI_FIB',
                                'direction': direction,
                                'entry': entry,
                                'sl': sl,
                                'targets': [target],
                                'strength': strength,
                                'oi_fib': oi_fib,
                                'timeframe': '15m',
                                'pcr': pcr,
                            })
                        break  # only one OI fib signal per cycle

        except Exception as e:
            log.error(f'Signal engine error: {e}', exc_info=True)

        # Sort by strength, return best signal(s)
        signals.sort(key=lambda x: x.get('strength', 0), reverse=True)
        return signals[:2]  # max 2 signals per run, trade engine picks best
