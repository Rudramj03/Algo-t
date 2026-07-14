"""Risk management: position sizing, daily loss limits, trade count enforcement."""
from datetime import date
from config import Config


class RiskManager:
    def __init__(self, capital: float = 50000.0):
        self.capital = capital
        self.base_loss_limit = Config.BASE_DAILY_LOSS_LIMIT
        self.loss_increment = Config.LOSS_LIMIT_INCREMENT
        self.profit_threshold = Config.PROFIT_INCREMENT_THRESHOLD
        self.max_trades = Config.MAX_TRADES_PER_DAY
        self.capital_pct = Config.CAPITAL_USAGE_PCT
        self.nifty_sl = Config.NIFTY_SL_POINTS
        self.sensex_sl = Config.SENSEX_SL_POINTS

    def daily_loss_limit(self, cumulative_profit: float) -> float:
        """Dynamically compute today's loss limit based on cumulative profit."""
        increments = int(cumulative_profit / self.profit_threshold)
        return self.base_loss_limit + increments * self.loss_increment

    def can_trade(self, today_pnl: float, today_trades: int,
                  cumulative_profit: float) -> tuple[bool, str]:
        """Return (allowed, reason). Call before every order."""
        limit = self.daily_loss_limit(cumulative_profit)
        if today_pnl <= -limit:
            return False, f'Daily loss limit ₹{limit:.0f} hit (P&L: ₹{today_pnl:.0f})'
        if today_trades >= self.max_trades:
            return False, f'Max {self.max_trades} trades per day reached'
        return True, 'OK'

    def position_size(self, capital: float, entry: float, sl: float,
                      lot_size: int = 50) -> dict:
        """
        Compute number of lots to trade.
        Risk = sl_points * lot_size * lots <= 2% of capital per trade.
        Returns dict with lots, qty, risk_amt.
        """
        tradeable = capital * self.capital_pct
        sl_pts = abs(entry - sl)
        if sl_pts == 0:
            return {'lots': 1, 'qty': lot_size, 'risk_amt': sl_pts * lot_size}
        max_risk_per_trade = capital * 0.02  # 2% risk per trade
        lots = max(1, int(max_risk_per_trade / (sl_pts * lot_size)))
        qty = lots * lot_size
        risk_amt = sl_pts * qty
        return {'lots': lots, 'qty': qty, 'risk_amt': round(risk_amt, 2),
                'sl_pts': round(sl_pts, 2), 'tradeable_capital': round(tradeable, 2)}

    def sl_for_symbol(self, symbol: str, entry: float, direction: str) -> float:
        """Return absolute SL price for Nifty or Sensex."""
        sl_pts = self.nifty_sl if 'NIFTY' in symbol.upper() else self.sensex_sl
        if direction == 'LONG':
            return round(entry - sl_pts, 2)
        return round(entry + sl_pts, 2)

    def risk_reward_ratio(self, entry: float, sl: float, target: float) -> float:
        risk = abs(entry - sl)
        reward = abs(target - entry)
        return round(reward / risk, 2) if risk else 0

    def is_acceptable_rr(self, entry: float, sl: float, target: float,
                          min_rr: float = 1.5) -> bool:
        return self.risk_reward_ratio(entry, sl, target) >= min_rr
