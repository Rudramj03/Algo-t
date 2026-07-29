import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv('FLASK_SECRET_KEY', 'dev-secret-key')
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', 'sqlite:///algo_trading.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    ZERODHA_API_KEY = os.getenv('ZERODHA_API_KEY', '')
    ZERODHA_API_SECRET = os.getenv('ZERODHA_API_SECRET', '')
    ZERODHA_ACCESS_TOKEN = os.getenv('ZERODHA_ACCESS_TOKEN', '')
    PORT = int(os.getenv('PORT', 5002))
    # Loopback by default: nginx is the only thing that should reach the app.
    # Binding 0.0.0.0 publishes it directly on the host's public interface,
    # bypassing the reverse proxy and its TLS.
    BIND_HOST = os.getenv('BIND_HOST', '127.0.0.1')
    # Shared secret guarding order-placing endpoints (/api/trade, /close).
    # Required: those endpoints return 503 until it is set.
    API_TOKEN = os.getenv('API_TOKEN', '')

    # Trading config
    MAX_TRADES_PER_DAY = 3
    CAPITAL_USAGE_PCT = 0.90
    BASE_DAILY_LOSS_LIMIT = 1750       # midpoint of 1500-2000
    LOSS_LIMIT_INCREMENT = 500         # increase per 5000 profit
    PROFIT_INCREMENT_THRESHOLD = 5000
    NIFTY_SL_POINTS = 12              # midpoint of 10-15
    SENSEX_SL_POINTS = 50
    EMA_PERIOD = 7

    # Instruments
    NIFTY_SYMBOL = 'NSE:NIFTY 50'
    SENSEX_SYMBOL = 'BSE:SENSEX'
    NIFTY_FUT = 'NFO:NIFTY'
    SENSEX_FUT = 'BFO:SENSEX'
