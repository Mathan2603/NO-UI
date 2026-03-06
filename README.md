# Groww NSE F&O Multi-Index Auto-Trader (Console First)

Upgraded console-first trading engine for NSE index options on the Groww Python SDK.

## What this version adds
- 5-second cycle manager: `NIFTY -> BANKNIFTY -> FINNIFTY`
- 15-minute candle fetch + candle cache (`get_historical_candles`)
- Candle fetch logs with latest timestamp + latest candle OHLC
- Dynamic ATM option universe selection with expiry/contracts validation (`get_expiries`, `get_contracts`)
- Market state engine: `TREND_UP`, `TREND_DOWN`, `RANGE`, `VOLATILE`, `NEWS_RISK`
- Strategy signal hooks using EMA(9), EMA(21), VWAP, volume spike, and break-of-structure checks
- Capital refresh for live mode (`get_available_margin_details`)
- Dynamic position sizing (`1% risk / SL distance`) and volatility scaling
- Risk controls: max open trades, trades/day, trades/index, daily loss limit, per-index cooldown
- Position recovery from database on restart
- API health/guard checks with auto-pause conditions
- Persistent SQLite logging for trades, positions, equity, logs, errors, news, token status, performance
- Daily SQLite backup

## Groww compliance model
- No websocket use (polling only).
- Poll interval default = 5s.
- Index LTP uses `get_ltp()`.
- Option quotes follow SDK wrappers (`get_ltp` batch path and `get_quote` single-symbol path).
- Symbols are never hardcoded blindly; expiry/contracts are fetched and validated.

## Run
```bash
export GROWW_API_TOKEN="your_token"
python paper_trading_bot.py
```

## Environment variables
- `GROWW_API_TOKEN` (required)
- `POLL_INTERVAL_S` (default `5`)
- `CASH_START` (default `1000000`)
- `TRAILING_SL_PCT` (default `0.2`)
- `ENGINE_MODE` (`PAPER` or `LIVE`, default `PAPER`)
- `DB_PATH` (default `autotrader.db`)
- `DB_BACKUP_PATH` (default `/backup/trades_backup.db`)

## Notes
- In `LIVE` mode, capital is refreshed through Groww margin APIs.
- In `PAPER` mode, capital is debited/credited by simulated trade fills.
- The engine is intentionally modular so existing modules can attach to database-backed state.
