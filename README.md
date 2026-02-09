# Groww NSE F&O Paper Trading Bot (Console Only)

A deterministic, console-only paper trading bot for NSE index options using the Groww Python SDK. It is explicitly designed to comply with Groww API constraints (no websockets, no UI frameworks, and strict separation of monthly vs. weekly option LTP calls).

## Key Compliance Points
- **Index LTPs** use `get_ltp()` with `exchange=NSE` and `segment=CASH`.
- **Monthly options** use `get_ltp()` in batches of 50 symbols max.
- **Weekly options** use `get_quote()` one symbol at a time.
- **Expiries** always come from `get_expiries()` (no hardcoded dates).
- **Contracts** are validated via `get_contracts()` to avoid guessing symbols.
- **Symbol formats** follow Groww's strict index and option naming conventions.
- **Console-only output** (no UI frameworks, no web servers).

## Quick Start
1. Install the Groww Python SDK (per Groww docs).  
2. Export your token:
   ```bash
   export GROWW_API_TOKEN="your_token_here"
   ```
3. Run the bot:
   ```bash
   python paper_trading_bot.py
   ```

## Environment Variables
| Variable | Default | Description |
| --- | --- | --- |
| `GROWW_API_TOKEN` | (required) | Groww API token |
| `POLL_INTERVAL_S` | `5` | Polling interval in seconds |
| `CASH_START` | `1000000` | Starting virtual cash |
| `STOP_LOSS_PCT` | `0.25` | Stop-loss percent from entry |
| `TARGET_PCT` | `0.5` | Target percent from entry |
| `TRAILING_SL_PCT` | `0.2` | Trailing SL percent when in profit |
| `INCLUDE_FINNIFTY` | `false` | Include FINNIFTY index |
| `ENABLE_WEEKLY` | `true` | Enable weekly option quotes |
| `ENABLE_MONTHLY` | `true` | Enable monthly option LTPs |

## What It Prints
- Index LTPs
- Option LTP request counts (requested/fetched)
- Sample option LTPs
- Open positions (ASCII table)
- Cash, realized, unrealized, total P&L

## Strategy Hooks
The bot runs in **dry-run mode** and does not open trades automatically. Use the provided `Portfolio` and `Position` primitives to add your deterministic strategy logic while preserving the risk management safeguards.

## Important Note on Documentation Access
The Groww documentation URLs provided in the prompt are protected by a 403 response from the environment. A reference summary can be maintained locally once the docs are accessible.
