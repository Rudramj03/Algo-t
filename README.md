# Algo-t — Algo Trading Dashboard

A Flask-based intraday algo-trading dashboard for NIFTY 50 and SENSEX, integrated with the Zerodha Kite Connect API. Live market data, EMA/Fibonacci signal generation, open-interest analysis, risk-managed trade tracking, and a realtime WebSocket UI.

## Features

- **Live market data** — LTP and candle streaming for NIFTY 50 (NSE) and SENSEX (BSE) via Kite Connect, pushed to the browser over Socket.IO.
- **Signal engine** — EMA(7) crossover and Fibonacci retracement based signals (`trading/signals.py`, `trading/fibonacci.py`).
- **Open-interest analysis** — NIFTY option-chain OI view with mock-data fallback when the market is closed (`trading/oi_analysis.py`).
- **Risk management** — max 3 trades/day, dynamic daily loss limit (₹1,750 base, +₹500 per ₹5,000 cumulative profit), fixed stop-losses (NIFTY 12 pts, SENSEX 50 pts) (`trading/risk_manager.py`).
- **Trade & P&L tracking** — trades, daily stats, and signals persisted via SQLAlchemy (SQLite by default).
- **Dashboard UI** — realtime charts, trade log, and analysis pages (`templates/`, `static/js/charts.js`).

## Stack

Flask 3 · Flask-SocketIO (gevent) · Flask-SQLAlchemy · kiteconnect · pandas/numpy · ta

## Getting started

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env   # then fill in your keys
python run.py          # serves on PORT (default 5002)
```

### Environment variables (`.env`)

| Variable | Purpose |
|---|---|
| `FLASK_SECRET_KEY` | Flask session secret |
| `ZERODHA_API_KEY` / `ZERODHA_API_SECRET` | Kite Connect app credentials |
| `ZERODHA_ACCESS_TOKEN` | Daily access token (or use the `/zerodha/login` flow) |
| `DATABASE_URL` | SQLAlchemy URL (default `sqlite:///algo_trading.db`) |
| `PORT` | Server port (default 5002) |
| `API_TOKEN` | Shared secret for order endpoints, sent as `X-API-Token`. **Leave empty and they are unauthenticated — always set in production.** |

### Securing `.env`

`env-crypt.sh` encrypts the plaintext `.env` into `.env.enc` (AES-256-CBC, PBKDF2 250k iterations) and shreds the original:

```bash
./env-crypt.sh encrypt   # .env -> .env.enc, prompts for passphrase
./env-crypt.sh decrypt   # restore .env before starting the app
```

## API overview

| Endpoint | Description |
|---|---|
| `GET /api/market` | Live LTPs for both indices |
| `GET /api/candles/<symbol>/<timeframe>` | Candle data |
| `GET /api/oi` | Option-chain open interest |
| `POST /api/trade` | Place/record a trade *(requires `X-API-Token`)* |
| `POST /api/trade/<id>/close` | Close a trade *(requires `X-API-Token`)* |
| `GET /api/stats/today` / `GET /api/stats/history` | Daily P&L stats |
| `GET /api/signals` | Recent signals |
| `GET /zerodha/login` → `/zerodha/callback` | Kite Connect login flow |

Socket.IO events: `connect`, `request_candles`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Covers the Fibonacci engine, risk manager, P&L API, and auth (`tests/`).

## Deployment

- `deploy/algo-t.nginx.conf` — nginx reverse proxy with WebSocket upgrade
- `ecosystem.config.js` — pm2 process config (gevent worker)

## Disclaimer

This software places real orders against a live brokerage account when configured with valid Zerodha credentials. Use at your own risk; nothing here is financial advice.
