"""Console-only paper trading bot for NSE F&O using the Groww Python SDK.

Key constraints enforced:
- CASH segment for index LTPs via get_ltp
- Monthly options via get_ltp (<= 50 symbols per request)
- Weekly options via get_quote (one symbol per request)
- Expiries sourced from get_expiries (never hardcoded)
- Deterministic behavior with explicit logging and no silent exception handling
"""

from __future__ import annotations

import datetime as dt
import math
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from growwapi import GrowwClient

CASH_SEGMENT = "CASH"
NSE_EXCHANGE = "NSE"

INDEX_SYMBOLS = {
    "NIFTY": "NSE_NIFTY",
    "BANKNIFTY": "NSE_BANKNIFTY",
    "FINNIFTY": "NSE_FINNIFTY",
}

STRIKE_STEPS = {
    "NIFTY": 50,
    "BANKNIFTY": 100,
    "FINNIFTY": 50,
}

DEFAULT_LOT_SIZES = {
    "NIFTY": 50,
    "BANKNIFTY": 15,
    "FINNIFTY": 40,
}


@dataclass
class Config:
    api_token: str
    poll_interval_s: int = 5
    strikes_each_side: int = 10
    cash_start: float = 1_000_000.0
    sl_pct: float = 0.25
    target_pct: float = 0.5
    trailing_sl_pct: float = 0.2
    include_finnifty: bool = False
    enable_weekly: bool = True
    enable_monthly: bool = True
    dry_run_only: bool = True


@dataclass
class Position:
    symbol: str
    quantity: int
    entry_price: float
    stop_loss: float
    target: float
    ltp: float = 0.0
    unrealized_pnl: float = 0.0
    opened_at: dt.datetime = field(default_factory=dt.datetime.utcnow)


@dataclass
class Portfolio:
    cash_available: float
    open_positions: Dict[str, Position] = field(default_factory=dict)
    closed_positions: List[Position] = field(default_factory=list)
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0

    def can_open(self, symbol: str, cost: float) -> bool:
        if symbol in self.open_positions:
            return False
        return self.cash_available >= cost

    def open_position(self, position: Position) -> None:
        cost = position.entry_price * position.quantity
        if not self.can_open(position.symbol, cost):
            raise ValueError(
                f"Cannot open position {position.symbol}. "
                f"Open already: {position.symbol in self.open_positions}, "
                f"cash needed: {cost:.2f}, cash available: {self.cash_available:.2f}."
            )
        self.cash_available -= cost
        self.open_positions[position.symbol] = position

    def update_market(self, symbol: str, ltp: float, trailing_sl_pct: float) -> None:
        if symbol not in self.open_positions:
            return
        position = self.open_positions[symbol]
        position.ltp = ltp
        position.unrealized_pnl = (ltp - position.entry_price) * position.quantity
        if ltp > position.entry_price:
            new_sl = ltp * (1 - trailing_sl_pct)
            if new_sl > position.stop_loss:
                position.stop_loss = new_sl

    def close_if_needed(self, symbol: str) -> Optional[Position]:
        if symbol not in self.open_positions:
            return None
        position = self.open_positions[symbol]
        if position.ltp <= position.stop_loss or position.ltp >= position.target:
            pnl = (position.ltp - position.entry_price) * position.quantity
            self.realized_pnl += pnl
            self.cash_available += position.ltp * position.quantity
            self.closed_positions.append(position)
            del self.open_positions[symbol]
            return position
        return None

    def recompute_totals(self) -> None:
        self.unrealized_pnl = sum(pos.unrealized_pnl for pos in self.open_positions.values())


@dataclass(frozen=True)
class ExpiryInfo:
    date: dt.date
    raw: str


class GrowwClientWrapper:
    def __init__(self, api_token: str) -> None:
        self.client = GrowwClient(api_token)

    def get_ltp(self, symbols: Sequence[str], exchange: str, segment: str) -> dict:
        return self._safe_call("get_ltp", self.client.get_ltp, symbols, exchange, segment)

    def get_quote(self, exchange: str, segment: str, symbol: str) -> dict:
        return self._safe_call("get_quote", self.client.get_quote, exchange, segment, symbol)

    def get_expiries(self, exchange: str, underlying: str) -> dict:
        return self._safe_call("get_expiries", self.client.get_expiries, exchange, underlying)

    def get_contracts(self, exchange: str, underlying: str, expiry: str) -> dict:
        return self._safe_call("get_contracts", self.client.get_contracts, exchange, underlying, expiry)

    @staticmethod
    def _safe_call(label: str, func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            print(f"[ERROR] {label} failed: {exc}", file=sys.stderr)
            raise


def chunked(items: Sequence[str], size: int) -> Iterable[List[str]]:
    for index in range(0, len(items), size):
        yield list(items[index : index + size])


def parse_date(value) -> Optional[dt.date]:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if not value:
        return None
    if isinstance(value, (int, float)):
        return dt.date.fromtimestamp(value)
    value_str = str(value)
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d%b%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return dt.datetime.strptime(value_str, fmt).date()
        except ValueError:
            continue
    return None


def is_last_thursday(expiry: dt.date) -> bool:
    if expiry.weekday() != 3:
        return False
    next_week = expiry + dt.timedelta(days=7)
    return next_week.month != expiry.month


def select_expiries(expiry_payload: dict) -> Tuple[Optional[ExpiryInfo], Optional[ExpiryInfo]]:
    raw = expiry_payload.get("data") if isinstance(expiry_payload, dict) else expiry_payload
    if raw is None:
        return None, None
    entries = raw if isinstance(raw, list) else []
    today = dt.date.today()
    parsed_entries = []
    for entry in entries:
        if isinstance(entry, dict):
            expiry_date = parse_date(
                entry.get("expiry")
                or entry.get("expiryDate")
                or entry.get("expiry_date")
                or entry.get("date")
            )
            raw_expiry = (
                entry.get("expiry")
                or entry.get("expiryDate")
                or entry.get("expiry_date")
                or entry.get("date")
            )
            expiry_type = (
                entry.get("expiryType")
                or entry.get("expiry_type")
                or entry.get("type")
            )
        else:
            expiry_date = parse_date(entry)
            raw_expiry = entry
            expiry_type = None
        if expiry_date and expiry_date >= today:
            parsed_entries.append(
                (expiry_date, str(expiry_type).upper() if expiry_type else None, raw_expiry)
            )
    parsed_entries.sort(key=lambda item: item[0])
    monthly = None
    weekly = None
    monthly_candidates = [ExpiryInfo(d, str(r)) for d, t, r in parsed_entries if t == "MONTHLY"]
    weekly_candidates = [ExpiryInfo(d, str(r)) for d, t, r in parsed_entries if t == "WEEKLY"]
    if monthly_candidates:
        monthly = monthly_candidates[0]
    if weekly_candidates:
        weekly = weekly_candidates[0]
    if not monthly:
        for expiry_date, _, raw_expiry in parsed_entries:
            if is_last_thursday(expiry_date):
                monthly = ExpiryInfo(expiry_date, str(raw_expiry))
                break
    if not weekly:
        for expiry_date, _, raw_expiry in parsed_entries:
            if not is_last_thursday(expiry_date):
                weekly = ExpiryInfo(expiry_date, str(raw_expiry))
                break
    return monthly, weekly


def round_to_step(ltp: float, step: int) -> int:
    return int(round(ltp / step) * step)


def build_strikes(ltp: float, step: int, strikes_each_side: int) -> List[int]:
    atm = round_to_step(ltp, step)
    return [atm + (offset * step) for offset in range(-strikes_each_side, strikes_each_side + 1)]


def build_monthly_symbol(underlying: str, expiry: dt.date, strike: int, option_type: str) -> str:
    expiry_str = expiry.strftime("%d%b").upper()
    return f"NSE_{underlying}{expiry_str}{strike}{option_type}"


def build_weekly_symbol(underlying: str, expiry: dt.date, strike: int, option_type: str) -> str:
    expiry_str = expiry.strftime("%y%m%d")
    return f"{underlying}{expiry_str}{strike}{option_type}"


def extract_ltp(data: dict) -> Optional[float]:
    if not isinstance(data, dict):
        return None
    for key in ("ltp", "last_price", "lastPrice", "last_traded_price"):
        if key in data:
            try:
                return float(data[key])
            except (TypeError, ValueError):
                return None
    return None


def fetch_index_ltps(client: GrowwClientWrapper, include_finnifty: bool) -> Dict[str, float]:
    symbols = [INDEX_SYMBOLS["NIFTY"], INDEX_SYMBOLS["BANKNIFTY"]]
    if include_finnifty:
        symbols.append(INDEX_SYMBOLS["FINNIFTY"])
    payload = client.get_ltp(symbols, NSE_EXCHANGE, CASH_SEGMENT)
    output = {}
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    for symbol in symbols:
        ltp = extract_ltp(data.get(symbol, {}))
        if ltp is not None:
            output[symbol] = ltp
    return output


def extract_contract_symbols(payload: dict) -> List[str]:
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    if isinstance(data, dict):
        values = data.values()
    elif isinstance(data, list):
        values = data
    else:
        return []
    symbols = []
    for item in values:
        if isinstance(item, dict):
            symbol = item.get("symbol") or item.get("tradingSymbol") or item.get("tradingsymbol")
            if symbol:
                symbols.append(symbol)
        elif isinstance(item, str):
            symbols.append(item)
    return symbols


def fetch_option_ltps_monthly(
    client: GrowwClientWrapper, symbols: Sequence[str]
) -> Tuple[Dict[str, float], int, int]:
    ltps = {}
    requested = len(symbols)
    fetched = 0
    for batch in chunked(list(symbols), 50):
        payload = client.get_ltp(batch, NSE_EXCHANGE, "FNO")
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        for symbol in batch:
            ltp = extract_ltp(data.get(symbol, {}))
            if ltp is not None:
                ltps[symbol] = ltp
                fetched += 1
    return ltps, requested, fetched


def fetch_option_ltps_weekly(
    client: GrowwClientWrapper, symbols: Sequence[str]
) -> Tuple[Dict[str, float], int, int]:
    ltps = {}
    requested = len(symbols)
    fetched = 0
    for symbol in symbols:
        payload = client.get_quote(NSE_EXCHANGE, "FNO", symbol)
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        ltp = extract_ltp(data)
        if ltp is not None:
            ltps[symbol] = ltp
            fetched += 1
    return ltps, requested, fetched


def format_table(headers: List[str], rows: List[List[str]]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))
    divider = "+" + "+".join("-" * (width + 2) for width in widths) + "+"
    header_row = "|" + "|".join(f" {headers[i].ljust(widths[i])} " for i in range(len(headers))) + "|"
    lines = [divider, header_row, divider]
    for row in rows:
        lines.append("|" + "|".join(f" {row[i].ljust(widths[i])} " for i in range(len(row))) + "|")
    lines.append(divider)
    return "\n".join(lines)


def build_position_rows(positions: Dict[str, Position]) -> List[List[str]]:
    rows = []
    for position in positions.values():
        rows.append(
            [
                position.symbol,
                str(position.quantity),
                f"{position.entry_price:.2f}",
                f"{position.stop_loss:.2f}",
                f"{position.target:.2f}",
                f"{position.ltp:.2f}",
                f"{position.unrealized_pnl:.2f}",
            ]
        )
    return rows


def calculate_stop_target(entry: float, sl_pct: float, target_pct: float) -> Tuple[float, float]:
    stop = entry * (1 - sl_pct)
    target = entry * (1 + target_pct)
    return stop, target


def load_config() -> Config:
    token = os.getenv("GROWW_API_TOKEN")
    if not token:
        raise RuntimeError("Missing GROWW_API_TOKEN in environment.")
    include_finnifty = os.getenv("INCLUDE_FINNIFTY", "false").lower() == "true"
    enable_weekly = os.getenv("ENABLE_WEEKLY", "true").lower() == "true"
    enable_monthly = os.getenv("ENABLE_MONTHLY", "true").lower() == "true"
    poll_interval_s = int(os.getenv("POLL_INTERVAL_S", "5"))
    cash_start = float(os.getenv("CASH_START", "1000000"))
    sl_pct = float(os.getenv("STOP_LOSS_PCT", "0.25"))
    target_pct = float(os.getenv("TARGET_PCT", "0.5"))
    trailing_sl_pct = float(os.getenv("TRAILING_SL_PCT", "0.2"))
    return Config(
        api_token=token,
        poll_interval_s=poll_interval_s,
        cash_start=cash_start,
        sl_pct=sl_pct,
        target_pct=target_pct,
        trailing_sl_pct=trailing_sl_pct,
        include_finnifty=include_finnifty,
        enable_weekly=enable_weekly,
        enable_monthly=enable_monthly,
        dry_run_only=True,
    )


def main() -> None:
    config = load_config()
    client = GrowwClientWrapper(config.api_token)
    portfolio = Portfolio(cash_available=config.cash_start)

    while True:
        try:
            index_ltps = fetch_index_ltps(client, config.include_finnifty)
        except Exception:
            print("[ERROR] Failed to fetch index LTPs.", file=sys.stderr)
            time.sleep(config.poll_interval_s)
            continue

        underlying_list = ["NIFTY", "BANKNIFTY"]
        if config.include_finnifty:
            underlying_list.append("FINNIFTY")

        option_symbols_monthly: List[str] = []
        option_symbols_weekly: List[str] = []

        for underlying in underlying_list:
            try:
                expiries_payload = client.get_expiries(NSE_EXCHANGE, underlying)
            except Exception:
                print(f"[ERROR] Failed to fetch expiries for {underlying}.", file=sys.stderr)
                continue
            monthly_expiry, weekly_expiry = select_expiries(expiries_payload)
            ltp_symbol = INDEX_SYMBOLS[underlying]
            ltp = index_ltps.get(ltp_symbol)
            if ltp is None:
                print(f"[WARN] Missing LTP for {ltp_symbol}.", file=sys.stderr)
                continue
            strikes = build_strikes(ltp, STRIKE_STEPS[underlying], config.strikes_each_side)
            monthly_contracts: List[str] = []
            weekly_contracts: List[str] = []
            if config.enable_monthly and monthly_expiry:
                try:
                    monthly_payload = client.get_contracts(
                        NSE_EXCHANGE, underlying, monthly_expiry.raw
                    )
                    monthly_contracts = extract_contract_symbols(monthly_payload)
                except Exception:
                    print(
                        f\"[WARN] Failed to fetch monthly contracts for {underlying}.\",
                        file=sys.stderr,
                    )
            if config.enable_weekly and weekly_expiry:
                try:
                    weekly_payload = client.get_contracts(NSE_EXCHANGE, underlying, weekly_expiry.raw)
                    weekly_contracts = extract_contract_symbols(weekly_payload)
                except Exception:
                    print(
                        f\"[WARN] Failed to fetch weekly contracts for {underlying}.\",
                        file=sys.stderr,
                    )
            if config.enable_monthly and monthly_expiry and not monthly_contracts:
                print(
                    f\"[WARN] No monthly contracts returned for {underlying}; skipping symbols.\",
                    file=sys.stderr,
                )
            if config.enable_weekly and weekly_expiry and not weekly_contracts:
                print(
                    f\"[WARN] No weekly contracts returned for {underlying}; skipping symbols.\",
                    file=sys.stderr,
                )
            for strike in strikes:
                for opt_type in ("CE", "PE"):
                    if config.enable_monthly and monthly_expiry:
                        symbol = build_monthly_symbol(underlying, monthly_expiry.date, strike, opt_type)
                        if monthly_contracts and symbol in monthly_contracts:
                            option_symbols_monthly.append(symbol)
                    if config.enable_weekly and weekly_expiry:
                        symbol = build_weekly_symbol(underlying, weekly_expiry.date, strike, opt_type)
                        if weekly_contracts and symbol in weekly_contracts:
                            option_symbols_weekly.append(symbol)

        monthly_ltps: Dict[str, float] = {}
        weekly_ltps: Dict[str, float] = {}
        monthly_requested = monthly_fetched = 0
        weekly_requested = weekly_fetched = 0

        if config.enable_monthly and option_symbols_monthly:
            try:
                monthly_ltps, monthly_requested, monthly_fetched = fetch_option_ltps_monthly(
                    client, option_symbols_monthly
                )
            except Exception:
                print("[ERROR] Failed to fetch monthly option LTPs.", file=sys.stderr)

        if config.enable_weekly and option_symbols_weekly:
            try:
                weekly_ltps, weekly_requested, weekly_fetched = fetch_option_ltps_weekly(
                    client, option_symbols_weekly
                )
            except Exception:
                print("[ERROR] Failed to fetch weekly option LTPs.", file=sys.stderr)

        combined_ltps = {**monthly_ltps, **weekly_ltps}
        for symbol, ltp in combined_ltps.items():
            portfolio.update_market(symbol, ltp, config.trailing_sl_pct)
            portfolio.close_if_needed(symbol)
        portfolio.recompute_totals()

        sample_ltps = list(combined_ltps.items())[:5]
        print("\n=== INDEX LTPS ===")
        for symbol, ltp in index_ltps.items():
            print(f"{symbol}: {ltp:.2f}")

        print("\n=== OPTION LTP COUNTS ===")
        print(
            "Monthly requested/fetched: "
            f"{monthly_requested}/{monthly_fetched} | "
            "Weekly requested/fetched: "
            f"{weekly_requested}/{weekly_fetched}"
        )

        print("\n=== SAMPLE OPTION LTPS ===")
        for symbol, ltp in sample_ltps:
            print(f"{symbol}: {ltp:.2f}")

        print("\n=== OPEN POSITIONS ===")
        position_rows = build_position_rows(portfolio.open_positions)
        if position_rows:
            print(
                format_table(
                    ["Symbol", "Qty", "Entry", "Stop", "Target", "LTP", "Unrealized"],
                    position_rows,
                )
            )
        else:
            print("(none)")

        print("\n=== P&L ===")
        print(f"Cash: {portfolio.cash_available:.2f}")
        print(f"Realized: {portfolio.realized_pnl:.2f}")
        print(f"Unrealized: {portfolio.unrealized_pnl:.2f}")
        print(f"Total: {(portfolio.realized_pnl + portfolio.unrealized_pnl):.2f}")

        if config.dry_run_only:
            print("\n[INFO] Dry-run mode: strategy hooks are disabled.")

        time.sleep(config.poll_interval_s)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down.")
