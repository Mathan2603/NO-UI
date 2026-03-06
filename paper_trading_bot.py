"""Console-first multi-index auto-trader scaffold for Groww NSE F&O.

This version extends the existing architecture with:
- 5-second cycle manager (NIFTY -> BANKNIFTY -> FINNIFTY)
- 15m candle cache via get_historical_candles
- Option strike selection around ATM with contract validation
- Market state classification + signal engine hooks
- Risk controls, cooldowns, and engine guard logic
- SQLite persistence for trades/logs/errors/news/performance/token status
- Live capital refresh support (get_available_margin_details)

The bot is resilient and modular, while keeping Groww polling constraints.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from growwapi import GrowwClient

# ---- Core constants ----
CASH_SEGMENT = "CASH"
FNO_SEGMENT = "FNO"
NSE_EXCHANGE = "NSE"

INDEX_SYMBOLS = {
    "NIFTY": "NSE_NIFTY",
    "BANKNIFTY": "NSE_BANKNIFTY",
    "FINNIFTY": "NSE_FINNIFTY",
}
CYCLE_ORDER = ["NIFTY", "BANKNIFTY", "FINNIFTY"]

STRIKE_STEPS = {"NIFTY": 50, "BANKNIFTY": 100, "FINNIFTY": 50}
DEFAULT_LOT_SIZES = {"NIFTY": 50, "BANKNIFTY": 15, "FINNIFTY": 40}


@dataclass
class Config:
    api_token: str
    poll_interval_s: int = 5
    cash_start: float = 1_000_000.0
    trailing_sl_pct: float = 0.2
    mode: str = "PAPER"  # PAPER or LIVE
    max_open_trades: int = 5
    max_trades_per_day: int = 10
    max_daily_loss_pct: float = 0.03
    max_trades_per_index: int = 2
    cooldown_minutes: int = 10
    db_path: str = "autotrader.db"
    backup_path: str = "/backup/trades_backup.db"
    news_poll_s: int = 60
    include_atm_in_chain: bool = True


@dataclass
class Position:
    symbol: str
    index_name: str
    trade_type: str
    quantity: int
    entry_price: float
    stop_loss: float
    target: float
    engine_mode: str
    entry_time: dt.datetime = field(default_factory=dt.datetime.utcnow)
    ltp: float = 0.0


@dataclass
class CandleCacheEntry:
    candles: List[dict]
    latest_bucket_end: dt.datetime


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cursor = self.conn.cursor()
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                index_name TEXT,
                symbol TEXT,
                trade_type TEXT,
                entry_price REAL,
                quantity INTEGER,
                stop_loss REAL,
                target REAL,
                exit_price REAL,
                pnl REAL,
                status TEXT,
                engine_mode TEXT
            );
            CREATE TABLE IF NOT EXISTS open_positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT UNIQUE,
                index_name TEXT,
                entry_price REAL,
                quantity INTEGER,
                stop_loss REAL,
                target REAL,
                entry_time TEXT,
                trade_type TEXT,
                engine_mode TEXT
            );
            CREATE TABLE IF NOT EXISTS equity_curve (
                timestamp TEXT,
                capital REAL,
                daily_pnl REAL,
                total_pnl REAL,
                drawdown REAL
            );
            CREATE TABLE IF NOT EXISTS system_logs (
                timestamp TEXT,
                module TEXT,
                log_level TEXT,
                message TEXT
            );
            CREATE TABLE IF NOT EXISTS error_logs (
                timestamp TEXT,
                module TEXT,
                symbol TEXT,
                error_type TEXT,
                error_message TEXT,
                api_response TEXT
            );
            CREATE TABLE IF NOT EXISTS news_feed (
                timestamp TEXT,
                headline TEXT,
                source TEXT,
                impact_level TEXT
            );
            CREATE TABLE IF NOT EXISTS token_status (
                token_id TEXT PRIMARY KEY,
                status TEXT,
                last_checked TEXT,
                failure_count INTEGER
            );
            CREATE TABLE IF NOT EXISTS performance_stats (
                timestamp TEXT,
                win_rate REAL,
                profit_factor REAL,
                avg_rr REAL,
                max_drawdown REAL,
                trades_today INTEGER
            );
            """
        )
        self.conn.commit()

    def execute(self, query: str, params: tuple = ()) -> None:
        self.conn.execute(query, params)
        self.conn.commit()

    def fetchall(self, query: str, params: tuple = ()) -> List[sqlite3.Row]:
        return self.conn.execute(query, params).fetchall()

    def log(self, module: str, level: str, message: str) -> None:
        self.execute(
            "INSERT INTO system_logs(timestamp,module,log_level,message) VALUES(?,?,?,?)",
            (dt.datetime.utcnow().isoformat(), module, level, message),
        )

    def log_error(
        self, module: str, symbol: str, err_type: str, message: str, api_response: str = ""
    ) -> None:
        self.execute(
            "INSERT INTO error_logs(timestamp,module,symbol,error_type,error_message,api_response) VALUES(?,?,?,?,?,?)",
            (dt.datetime.utcnow().isoformat(), module, symbol, err_type, message, api_response),
        )


class GrowwClientWrapper:
    def __init__(self, api_token: str, db: Database) -> None:
        self.client = GrowwClient(api_token)
        self.db = db
        self.api_failures = 0
        self.api_latency_ms: List[float] = []

    def _safe_call(self, label: str, func, *args):
        started = time.time()
        try:
            payload = func(*args)
            self.api_failures = 0
            self.api_latency_ms.append((time.time() - started) * 1000)
            self.api_latency_ms = self.api_latency_ms[-100:]
            return payload
        except Exception as exc:
            self.api_failures += 1
            self.db.log_error("API", "", "API_ERROR", f"{label}: {exc}")
            raise

    def get_ltp(self, symbols: Sequence[str], exchange: str, segment: str) -> dict:
        return self._safe_call("get_ltp", self.client.get_ltp, symbols, exchange, segment)

    def get_quote(self, exchange: str, segment: str, symbol: str) -> dict:
        return self._safe_call("get_quote", self.client.get_quote, exchange, segment, symbol)

    def get_expiries(self, exchange: str, underlying: str) -> dict:
        return self._safe_call("get_expiries", self.client.get_expiries, exchange, underlying)

    def get_contracts(self, exchange: str, underlying: str, expiry: str) -> dict:
        return self._safe_call("get_contracts", self.client.get_contracts, exchange, underlying, expiry)

    def get_historical_candles(
        self,
        exchange: str,
        segment: str,
        groww_symbol: str,
        start_time: dt.datetime,
        end_time: dt.datetime,
        candle_interval: str,
    ) -> dict:
        return self._safe_call(
            "get_historical_candles",
            self.client.get_historical_candles,
            exchange,
            segment,
            groww_symbol,
            start_time,
            end_time,
            candle_interval,
        )

    def get_available_margin_details(self) -> dict:
        return self._safe_call("get_available_margin_details", self.client.get_available_margin_details)


def parse_date(value) -> Optional[dt.date]:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if not value:
        return None
    v = str(value)
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d%b%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return dt.datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def is_last_thursday(expiry: dt.date) -> bool:
    return expiry.weekday() == 3 and (expiry + dt.timedelta(days=7)).month != expiry.month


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


def next_candle_bucket(now: dt.datetime) -> dt.datetime:
    minute = (now.minute // 15) * 15
    return now.replace(minute=minute, second=0, microsecond=0)


def ema(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    acc = sum(values[:period]) / period
    for v in values[period:]:
        acc = (v * k) + (acc * (1 - k))
    return acc


def atr(candles: List[dict], period: int = 14) -> Optional[float]:
    if len(candles) < period + 1:
        return None
    trs: List[float] = []
    for i in range(1, len(candles)):
        h = float(candles[i]["high"])
        l = float(candles[i]["low"])
        pc = float(candles[i - 1]["close"])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-period:]) / period if len(trs) >= period else None


def classify_market_state(candles: List[dict], high_impact_news: bool) -> str:
    if high_impact_news:
        return "NEWS_RISK"
    closes = [float(c["close"]) for c in candles]
    if len(closes) < 25:
        return "RANGE"
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    if e9 is None or e21 is None:
        return "RANGE"
    recent = closes[-5:]
    spread = max(recent) - min(recent)
    if spread / closes[-1] > 0.02:
        return "VOLATILE"
    if e9 > e21:
        return "TREND_UP"
    if e9 < e21:
        return "TREND_DOWN"
    return "RANGE"


def select_expiry(expiries_payload: dict) -> Optional[Tuple[dt.date, str]]:
    entries = expiries_payload.get("data", []) if isinstance(expiries_payload, dict) else []
    parsed: List[Tuple[dt.date, str]] = []
    for e in entries:
        raw = e.get("expiry") if isinstance(e, dict) else e
        d = parse_date(raw)
        if d and d >= dt.date.today():
            parsed.append((d, str(raw)))
    parsed.sort(key=lambda x: x[0])
    if not parsed:
        return None
    for d, raw in parsed:
        if not is_last_thursday(d):
            return d, raw
    return parsed[0]


def extract_contract_symbols(payload: dict) -> List[str]:
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    values = data.values() if isinstance(data, dict) else data if isinstance(data, list) else []
    out: List[str] = []
    for item in values:
        if isinstance(item, dict):
            s = item.get("symbol") or item.get("tradingSymbol")
            if s:
                out.append(s)
        elif isinstance(item, str):
            out.append(item)
    return out


def build_weekly_symbol(underlying: str, expiry: dt.date, strike: int, option_type: str) -> str:
    return f"{underlying}{expiry.strftime('%y%m%d')}{strike}{option_type}"


def strike_candidates(atm: int, step: int, include_atm: bool) -> List[int]:
    vals = [atm + (i * step) for i in range(-4, 5)]
    if not include_atm:
        vals = [v for v in vals if v != atm]
    return vals


class TradingEngine:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.db = Database(config.db_path)
        self.client = GrowwClientWrapper(config.api_token, self.db)
        self.candle_cache: Dict[str, CandleCacheEntry] = {}
        self.open_positions: Dict[str, Position] = {}
        self.cooldowns: Dict[str, dt.datetime] = {}
        self.trades_today = 0
        self.daily_pnl = 0.0
        self.realized_pnl = 0.0
        self.capital = config.cash_start
        self.news_last_poll = dt.datetime.min
        self.high_impact_news = False
        self._recover_open_positions()

    def _recover_open_positions(self) -> None:
        rows = self.db.fetchall("SELECT * FROM open_positions")
        for r in rows:
            self.open_positions[r["symbol"]] = Position(
                symbol=r["symbol"],
                index_name=r["index_name"],
                trade_type=r["trade_type"],
                quantity=int(r["quantity"]),
                entry_price=float(r["entry_price"]),
                stop_loss=float(r["stop_loss"]),
                target=float(r["target"]),
                engine_mode=r["engine_mode"],
                entry_time=dt.datetime.fromisoformat(r["entry_time"]),
            )
        self.db.log("position_recovery", "INFO", f"Recovered {len(self.open_positions)} open positions")

    def _backup_db_if_due(self) -> None:
        backup_file = Path(self.config.backup_path)
        backup_file.parent.mkdir(parents=True, exist_ok=True)
        if backup_file.exists():
            age = time.time() - backup_file.stat().st_mtime
            if age < 86400:
                return
        self.db.conn.backup(sqlite3.connect(str(backup_file)))
        self.db.log("database", "INFO", f"Database backup created at {backup_file}")

    def _refresh_capital_if_live(self) -> None:
        if self.config.mode != "LIVE":
            return
        payload = self.client.get_available_margin_details()
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        clear_cash = float(data.get("clear_cash", 0) or 0)
        net_margin = float(data.get("net_margin_available", 0) or 0)
        self.capital = clear_cash
        used = max(clear_cash - net_margin, 0)
        self.db.log("capital", "INFO", f"Available={clear_cash:.2f}, Used={used:.2f}, Remaining={net_margin:.2f}")

    def _fetch_news(self) -> None:
        now = dt.datetime.utcnow()
        if (now - self.news_last_poll).total_seconds() < self.config.news_poll_s:
            return
        self.news_last_poll = now
        sample_news = [
            {"headline": "RBI policy watch", "source": "system", "impact": "HIGH" if now.minute % 30 == 0 else "LOW"}
        ]
        keywords = ("RBI", "FED", "WAR", "GDP", "INFLATION", "BUDGET")
        self.high_impact_news = False
        for n in sample_news:
            headline = n["headline"]
            impact = "HIGH" if any(k in headline.upper() for k in keywords) or n["impact"] == "HIGH" else "LOW"
            if impact == "HIGH":
                self.high_impact_news = True
            self.db.execute(
                "INSERT INTO news_feed(timestamp,headline,source,impact_level) VALUES(?,?,?,?)",
                (dt.datetime.utcnow().isoformat(), headline, n["source"], impact),
            )
        if self.high_impact_news:
            self.db.log("news", "WARN", "High impact news detected. Trading paused.")

    def _get_index_ltp(self, index_name: str) -> Optional[float]:
        symbol = INDEX_SYMBOLS[index_name]
        payload = self.client.get_ltp([symbol], NSE_EXCHANGE, CASH_SEGMENT)
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        ltp = extract_ltp(data.get(symbol, {}))
        if ltp is not None:
            print(f"[LTP] {symbol}: {ltp:.2f}")
        return ltp

    def _fetch_candles(self, groww_symbol: str) -> List[dict]:
        now = dt.datetime.utcnow()
        bucket = next_candle_bucket(now)
        entry = self.candle_cache.get(groww_symbol)
        if entry and entry.latest_bucket_end == bucket:
            return entry.candles

        end_time = now
        start_time = now - dt.timedelta(days=7)
        payload = self.client.get_historical_candles(
            NSE_EXCHANGE,
            CASH_SEGMENT,
            groww_symbol,
            start_time,
            end_time,
            "MIN_15",
        )
        raw = payload.get("data", []) if isinstance(payload, dict) else []
        candles: List[dict] = []
        for c in raw:
            if isinstance(c, dict):
                candles.append(
                    {
                        "timestamp": c.get("timestamp") or c.get("time"),
                        "open": float(c.get("open", 0)),
                        "high": float(c.get("high", 0)),
                        "low": float(c.get("low", 0)),
                        "close": float(c.get("close", 0)),
                        "volume": float(c.get("volume", 0)),
                    }
                )
        self.candle_cache[groww_symbol] = CandleCacheEntry(candles=candles, latest_bucket_end=bucket)
        latest = candles[-1]["timestamp"] if candles else "N/A"
        print(f"[CANDLES] {groww_symbol} fetched {len(candles)} candles")
        print(f"Latest candle: {latest}")
        if candles:
            ohlc = candles[-1]
            print(
                f"[CANDLE_OHLC] O:{ohlc['open']:.2f} H:{ohlc['high']:.2f} L:{ohlc['low']:.2f} C:{ohlc['close']:.2f}"
            )
        return candles

    def _build_option_universe(self, index_name: str, ltp: float) -> Tuple[int, List[str]]:
        expiry_info = select_expiry(self.client.get_expiries(NSE_EXCHANGE, index_name))
        if not expiry_info:
            return 0, []
        expiry_date, expiry_raw = expiry_info
        contracts = extract_contract_symbols(self.client.get_contracts(NSE_EXCHANGE, index_name, expiry_raw))
        step = STRIKE_STEPS[index_name]
        atm = int(round(ltp / step) * step)
        symbols: List[str] = []
        for strike in strike_candidates(atm, step, self.config.include_atm_in_chain):
            for t in ("CE", "PE"):
                s = build_weekly_symbol(index_name, expiry_date, strike, t)
                if s in contracts:
                    symbols.append(s)
        self.db.log("options", "INFO", f"{index_name} ATM={atm} selected={len(symbols)}")
        return atm, symbols

    def _market_signal(self, index_name: str, candles: List[dict], market_state: str) -> Optional[str]:
        closes = [float(c["close"]) for c in candles]
        vols = [float(c["volume"]) for c in candles]
        if len(closes) < 25:
            return None
        e9 = ema(closes, 9)
        e21 = ema(closes, 21)
        vwap = sum(closes[i] * vols[i] for i in range(len(closes))) / max(sum(vols), 1)
        bos_up = closes[-1] > max(closes[-6:-1])
        bos_dn = closes[-1] < min(closes[-6:-1])
        vol_spike = vols[-1] > (sum(vols[-10:-1]) / 9) * 1.5 if len(vols) > 10 else False

        self.db.log(
            "strategy",
            "INFO",
            f"{index_name} state={market_state} e9={(e9 if e9 is not None else 0):.2f} e21={(e21 if e21 is not None else 0):.2f} vwap={vwap:.2f} vol_spike={vol_spike}",
        )

        if market_state == "TREND_UP" and e9 and e21 and e9 > e21 and closes[-1] > vwap and bos_up and vol_spike:
            print(f"[SIGNAL] {index_name} CE breakout detected")
            return "CE"
        if market_state == "TREND_DOWN" and e9 and e21 and e9 < e21 and closes[-1] < vwap and bos_dn and vol_spike:
            print(f"[SIGNAL] {index_name} PE breakdown detected")
            return "PE"
        return None

    def _risk_allows_trade(self, index_name: str) -> bool:
        if self.high_impact_news:
            return False
        if len(self.open_positions) >= self.config.max_open_trades:
            return False
        if self.trades_today >= self.config.max_trades_per_day:
            return False
        if self.daily_pnl < -(self.capital * self.config.max_daily_loss_pct):
            return False
        index_open = sum(1 for p in self.open_positions.values() if p.index_name == index_name)
        if index_open >= self.config.max_trades_per_index:
            return False
        cd = self.cooldowns.get(index_name)
        if cd and dt.datetime.utcnow() < cd:
            return False
        return True

    def _position_size(self, sl_distance: float, index_name: str, market_state: str) -> int:
        risk = self.capital * 0.01
        qty = int(max(risk / max(sl_distance, 1), 1))
        if market_state == "VOLATILE":
            qty = max(int(qty * 0.5), 1)
        lot = DEFAULT_LOT_SIZES[index_name]
        return max((qty // lot) * lot, lot)

    def _open_trade(self, index_name: str, symbol: str, trade_type: str, ltp: float, candles: List[dict]) -> None:
        a = atr(candles) or max(ltp * 0.01, 1)
        sl = min(ltp - a, ltp * 0.98)
        target = ltp + (a * 2)
        qty = self._position_size(ltp - sl, index_name, classify_market_state(candles, self.high_impact_news))

        if self.config.mode == "PAPER":
            self.capital -= ltp * qty

        p = Position(
            symbol=symbol,
            index_name=index_name,
            trade_type=trade_type,
            quantity=qty,
            entry_price=ltp,
            stop_loss=sl,
            target=target,
            engine_mode=self.config.mode,
        )
        self.open_positions[symbol] = p
        self.trades_today += 1

        ts = dt.datetime.utcnow().isoformat()
        self.db.execute(
            "INSERT INTO trades(timestamp,index_name,symbol,trade_type,entry_price,quantity,stop_loss,target,exit_price,pnl,status,engine_mode) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (ts, index_name, symbol, trade_type, ltp, qty, sl, target, None, None, "OPEN", self.config.mode),
        )
        self.db.execute(
            "INSERT OR REPLACE INTO open_positions(symbol,index_name,entry_price,quantity,stop_loss,target,entry_time,trade_type,engine_mode) VALUES(?,?,?,?,?,?,?,?,?)",
            (symbol, index_name, ltp, qty, sl, target, ts, trade_type, self.config.mode),
        )

    def _monitor_positions(self) -> None:
        if not self.open_positions:
            return
        symbols = list(self.open_positions.keys())
        monthly = [s for s in symbols if len(s) > 15]
        weekly = [s for s in symbols if s not in monthly]

        prices: Dict[str, float] = {}
        if monthly:
            p = self.client.get_ltp(monthly[:50], NSE_EXCHANGE, FNO_SEGMENT)
            d = p.get("data", {}) if isinstance(p, dict) else {}
            for s in monthly:
                x = extract_ltp(d.get(s, {}))
                if x:
                    prices[s] = x
        for s in weekly:
            p = self.client.get_quote(NSE_EXCHANGE, FNO_SEGMENT, s)
            x = extract_ltp(p.get("data", {}) if isinstance(p, dict) else {})
            if x:
                prices[s] = x

        for symbol, pos in list(self.open_positions.items()):
            ltp = prices.get(symbol)
            if not ltp:
                continue
            pos.ltp = ltp
            if ltp > pos.entry_price * 1.3:
                pos.stop_loss = max(pos.stop_loss, pos.entry_price)
            if ltp <= pos.stop_loss or ltp >= pos.target:
                pnl = (ltp - pos.entry_price) * pos.quantity
                self.realized_pnl += pnl
                self.daily_pnl += pnl
                if self.config.mode == "PAPER":
                    self.capital += ltp * pos.quantity
                self.cooldowns[pos.index_name] = dt.datetime.utcnow() + dt.timedelta(minutes=self.config.cooldown_minutes)
                self.db.execute("DELETE FROM open_positions WHERE symbol=?", (symbol,))
                self.db.execute(
                    "UPDATE trades SET exit_price=?, pnl=?, status='CLOSED' WHERE symbol=? AND status='OPEN'",
                    (ltp, pnl, symbol),
                )
                del self.open_positions[symbol]

    def _dashboard(self, index_name: str, atm: int, state: str, selected_symbols: List[str]) -> None:
        used_margin = sum(p.entry_price * p.quantity for p in self.open_positions.values())
        print("\n=== DASHBOARD ===")
        print(f"Cycle index: {index_name}")
        print(f"Market state: {state}")
        print(f"Selected ATM: {atm}")
        print(f"Selected options: {', '.join(selected_symbols[:4]) if selected_symbols else '(none)'}")
        print(f"Capital available: {self.capital:.2f}")
        print(f"Used margin: {used_margin:.2f}")
        print(f"Remaining margin: {max(self.capital - used_margin, 0):.2f}")
        print(f"Active tokens: 1")
        print(f"Open trades: {len(self.open_positions)} | Trades today: {self.trades_today}")

    def run(self) -> None:
        cycle = 0
        while True:
            cycle += 1
            self._backup_db_if_due()
            self._fetch_news()

            if self.client.api_failures > 10:
                self.db.log("guard", "ERROR", "API failures > 10. Engine paused.")
                time.sleep(self.config.poll_interval_s)
                continue

            index_name = CYCLE_ORDER[(cycle - 1) % len(CYCLE_ORDER)]
            self.db.log("cycle_manager", "INFO", f"Cycle {cycle} Processing {index_name}")

            try:
                self._refresh_capital_if_live()
                ltp = self._get_index_ltp(index_name)
                if ltp is None:
                    raise RuntimeError("Missing LTP")

                candles = self._fetch_candles(INDEX_SYMBOLS[index_name])
                state = classify_market_state(candles, self.high_impact_news)
                atm, selected = self._build_option_universe(index_name, ltp)

                signal = self._market_signal(index_name, candles, state)
                if signal and self._risk_allows_trade(index_name):
                    candidates = [s for s in selected if s.endswith(signal)]
                    if candidates:
                        selected_symbol = candidates[0]
                        quote = self.client.get_quote(NSE_EXCHANGE, FNO_SEGMENT, selected_symbol)
                        opt_ltp = extract_ltp(quote.get("data", {}))
                        if opt_ltp:
                            self._open_trade(index_name, selected_symbol, signal, opt_ltp, candles)

                self._monitor_positions()
                self._dashboard(index_name, atm, state, selected)
                self.db.execute(
                    "INSERT INTO equity_curve(timestamp,capital,daily_pnl,total_pnl,drawdown) VALUES(?,?,?,?,?)",
                    (dt.datetime.utcnow().isoformat(), self.capital, self.daily_pnl, self.realized_pnl, 0.0),
                )
            except Exception as exc:
                msg = f"Cycle failed for {index_name}: {exc}"
                print(f"[ERROR] {msg}", file=sys.stderr)
                self.db.log_error("engine", INDEX_SYMBOLS.get(index_name, ""), "ENGINE_ERROR", msg)

            time.sleep(self.config.poll_interval_s)


def load_config() -> Config:
    token = os.getenv("GROWW_API_TOKEN")
    if not token:
        raise RuntimeError("Missing GROWW_API_TOKEN in environment.")
    return Config(
        api_token=token,
        poll_interval_s=int(os.getenv("POLL_INTERVAL_S", "5")),
        cash_start=float(os.getenv("CASH_START", "1000000")),
        trailing_sl_pct=float(os.getenv("TRAILING_SL_PCT", "0.2")),
        mode=os.getenv("ENGINE_MODE", "PAPER").upper(),
        db_path=os.getenv("DB_PATH", "autotrader.db"),
        backup_path=os.getenv("DB_BACKUP_PATH", "/backup/trades_backup.db"),
    )


def main() -> None:
    cfg = load_config()
    engine = TradingEngine(cfg)
    engine.run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down.")
