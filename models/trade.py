from datetime import datetime
from . import db


class Trade(db.Model):
    __tablename__ = 'trades'
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, default=datetime.utcnow().date)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    symbol = db.Column(db.String(50), nullable=False)          # NIFTY / SENSEX
    instrument = db.Column(db.String(100))                     # option/future symbol
    direction = db.Column(db.String(10))                       # BUY / SELL
    strategy = db.Column(db.String(50))                        # which signal triggered
    entry_price = db.Column(db.Float)
    sl_price = db.Column(db.Float)
    target_price = db.Column(db.Float)
    exit_price = db.Column(db.Float)
    qty = db.Column(db.Integer, default=0)
    pnl = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='OPEN')          # OPEN / CLOSED / SL_HIT / TARGET_HIT
    zerodha_order_id = db.Column(db.String(50))
    notes = db.Column(db.Text)
    fib_level = db.Column(db.String(20))                       # Fibonacci level used
    pcr_at_entry = db.Column(db.Float)
    oi_at_entry = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'date': self.date.isoformat() if self.date else None,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'symbol': self.symbol,
            'instrument': self.instrument,
            'direction': self.direction,
            'strategy': self.strategy,
            'entry_price': self.entry_price,
            'sl_price': self.sl_price,
            'target_price': self.target_price,
            'exit_price': self.exit_price,
            'qty': self.qty,
            'pnl': self.pnl,
            'status': self.status,
            'fib_level': self.fib_level,
            'pcr_at_entry': self.pcr_at_entry,
            'oi_at_entry': self.oi_at_entry,
        }


class DailyStats(db.Model):
    __tablename__ = 'daily_stats'
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, unique=True, default=datetime.utcnow().date)
    total_pnl = db.Column(db.Float, default=0.0)
    trade_count = db.Column(db.Integer, default=0)
    win_count = db.Column(db.Integer, default=0)
    loss_count = db.Column(db.Integer, default=0)
    cumulative_profit = db.Column(db.Float, default=0.0)  # running total since start
    daily_loss_limit = db.Column(db.Float, default=1750.0)
    trading_halted = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {
            'date': self.date.isoformat() if self.date else None,
            'total_pnl': self.total_pnl,
            'trade_count': self.trade_count,
            'win_count': self.win_count,
            'loss_count': self.loss_count,
            'cumulative_profit': self.cumulative_profit,
            'daily_loss_limit': self.daily_loss_limit,
            'trading_halted': self.trading_halted,
        }


class Signal(db.Model):
    __tablename__ = 'signals'
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    symbol = db.Column(db.String(50))
    signal_type = db.Column(db.String(50))   # EMA_TOUCH / EMA_BREAK / CONSOLIDATION / OI_FIB
    timeframe = db.Column(db.String(10))
    direction = db.Column(db.String(10))
    strength = db.Column(db.Float)           # 0-1 confidence score
    acted_on = db.Column(db.Boolean, default=False)
    details = db.Column(db.Text)             # JSON blob

    def to_dict(self):
        return {
            'id': self.id,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'symbol': self.symbol,
            'signal_type': self.signal_type,
            'timeframe': self.timeframe,
            'direction': self.direction,
            'strength': self.strength,
            'acted_on': self.acted_on,
            'details': self.details,
        }
