"""Utility helpers: market hours, formatting, quotes."""
from datetime import datetime, time as dtime
import pytz

IST = pytz.timezone('Asia/Kolkata')
MARKET_OPEN = dtime(9, 15)
MARKET_CLOSE = dtime(15, 30)
MIS_SQUAREOFF = dtime(15, 15)


def ist_now() -> datetime:
    return datetime.now(IST)


def is_market_open() -> bool:
    now = ist_now()
    if now.weekday() >= 5:  # Saturday/Sunday
        return False
    t = now.time()
    return MARKET_OPEN <= t <= MARKET_CLOSE


def is_near_squareoff() -> bool:
    now = ist_now()
    t = now.time()
    return t >= MIS_SQUAREOFF


def format_pnl(pnl: float) -> str:
    sign = '+' if pnl >= 0 else ''
    return f'{sign}₹{pnl:,.2f}'


TRADER_QUOTES = [
    {"quote": "The stock market is filled with individuals who know the price of everything, but the value of nothing.", "author": "Philip Fisher"},
    {"quote": "In investing, what is comfortable is rarely profitable.", "author": "Robert Arnott"},
    {"quote": "The market can remain irrational longer than you can remain solvent.", "author": "John Maynard Keynes"},
    {"quote": "Risk comes from not knowing what you are doing.", "author": "Warren Buffett"},
    {"quote": "The four most dangerous words in investing are: 'This time it's different.'", "author": "Sir John Templeton"},
    {"quote": "It's not whether you're right or wrong, but how much money you make when you're right and how much you lose when you're wrong.", "author": "George Soros"},
    {"quote": "The trend is your friend until it ends.", "author": "Ed Seykota"},
    {"quote": "Cut your losses short and let your profits run.", "author": "Jesse Livermore"},
    {"quote": "Don't fight the tape.", "author": "Jesse Livermore"},
    {"quote": "Markets are never wrong – opinions often are.", "author": "Jesse Livermore"},
    {"quote": "Every battle is won before it is fought.", "author": "Sun Tzu"},
    {"quote": "An investment in knowledge pays the best interest.", "author": "Benjamin Franklin"},
    {"quote": "The goal of a successful trader is to make the best trades. Money is secondary.", "author": "Alexander Elder"},
    {"quote": "Accepting losses is the most important single investment device to insure safety of capital.", "author": "Gerald M. Loeb"},
    {"quote": "The most important organ in the body as far as the stock market is concerned is the guts, not the head.", "author": "Peter Lynch"},
    {"quote": "Wide diversification is only required when investors do not understand what they are doing.", "author": "Warren Buffett"},
    {"quote": "In the short run, the market is a voting machine, but in the long run it is a weighing machine.", "author": "Benjamin Graham"},
    {"quote": "Be fearful when others are greedy, and greedy when others are fearful.", "author": "Warren Buffett"},
    {"quote": "Know what you own, and know why you own it.", "author": "Peter Lynch"},
    {"quote": "A peak performance trader is totally committed to being the best and doing whatever it takes to be the best.", "author": "Van K. Tharp"},
]


def get_daily_quote() -> dict:
    day = ist_now().timetuple().tm_yday
    return TRADER_QUOTES[day % len(TRADER_QUOTES)]
