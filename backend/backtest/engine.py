"""Deterministic short-put backtest engine. Pure functions, no I/O — the API
layer loads prices from the DB and persists results; this module only computes.

Modeling assumptions (also documented in the README):
- Option premiums are MODELED with Black-Scholes, using rolling historical
  volatility (hv_window trading days, annualized) as the IV input, because
  historical option prices for NSE aren't freely available. Our snapshot
  table will let us validate modeled vs. real premiums over time.
- One position at a time, one lot. No transaction costs or slippage.
- Exit rules: profit target (mark <= entry * (1 - profit_exit_pct/100)),
  else intrinsic value at expiry. An open position at the end of data is
  closed at its last mark with reason STOPPED.
- Capital base = margin of the first trade; equity = capital + realized PnL
  + open-position mark-to-market.
"""

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd

from backtest.expiries import monthly_expiries
from quant.iv import bs_price
from quant.margin import short_put_margin

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True)
class Params:
    otm_distance_pct: float      # strike this % below spot at entry
    entry_dte: int               # enter when nearest monthly expiry is <= this many days away
    profit_exit_pct: float = 50.0
    lot_size: int = 1
    strike_step: float = 10.0    # strikes rounded down to this step
    hv_window: int = 30


@dataclass
class Trade:
    entry_date: date
    expiry: date
    strike: float
    entry_premium: float
    margin: float
    exit_date: date | None = None
    exit_premium: float | None = None
    exit_reason: str | None = None
    pnl: float | None = None


@dataclass
class Result:
    trades: list[Trade]
    equity_curve: list[tuple[date, float]]
    capital: float
    total_return_pct: float
    max_drawdown_pct: float
    win_rate_pct: float


def _historical_vol(closes: pd.Series, window: int) -> pd.Series:
    log_returns = (closes / closes.shift(1)).apply(math.log)
    return log_returns.rolling(window).std() * math.sqrt(TRADING_DAYS_PER_YEAR)


def run_backtest(closes: pd.Series, params: Params) -> Result:
    """closes: daily close prices indexed by DatetimeIndex, ascending."""
    closes = closes.sort_index()
    hv = _historical_vol(closes, params.hv_window)
    trading_days = [ts.date() for ts in closes.index]

    # Snap each theoretical expiry (last Thursday) to the last trading day on
    # or before it — this absorbs exchange holidays without a holiday table.
    snapped = []
    for expiry in monthly_expiries(trading_days[0], trading_days[-1]):
        candidates = [d for d in trading_days if d <= expiry]
        if candidates:
            snapped.append(candidates[-1])

    trades: list[Trade] = []
    equity_curve: list[tuple[date, float]] = []
    open_trade: Trade | None = None
    capital: float | None = None
    realized = 0.0

    def close(trade: Trade, on: date, premium: float, reason: str) -> None:
        nonlocal realized, open_trade
        trade.exit_date = on
        trade.exit_premium = round(premium, 2)
        trade.exit_reason = reason
        trade.pnl = round((trade.entry_premium - premium) * params.lot_size, 2)
        realized += trade.pnl
        trades.append(trade)
        open_trade = None

    for ts, spot in closes.items():
        today = ts.date()
        sigma = hv.loc[ts]
        if not (sigma and sigma > 0) or math.isnan(sigma):
            continue

        # 1. Manage the open position.
        if open_trade is not None:
            dte = (open_trade.expiry - today).days
            if dte <= 0:
                close(open_trade, today, max(open_trade.strike - spot, 0.0), "EXPIRY")
            else:
                mark = bs_price(spot, open_trade.strike, dte / 365.0, sigma, "PE")
                if mark <= open_trade.entry_premium * (1 - params.profit_exit_pct / 100.0):
                    close(open_trade, today, mark, "PROFIT_TARGET")

        # 2. Enter a new position when flat and the nearest expiry is close enough.
        if open_trade is None:
            upcoming = [e for e in snapped if 0 < (e - today).days <= params.entry_dte]
            if upcoming:
                expiry = upcoming[0]
                dte = (expiry - today).days
                strike = math.floor(spot * (1 - params.otm_distance_pct / 100.0)
                                    / params.strike_step) * params.strike_step
                premium = bs_price(spot, strike, dte / 365.0, sigma, "PE")
                if premium > 0.05:  # skip strikes so far OTM the model prices them at ~0
                    open_trade = Trade(
                        entry_date=today, expiry=expiry, strike=strike,
                        entry_premium=round(premium, 2),
                        margin=round(short_put_margin(spot, strike, premium,
                                                      params.lot_size), 2),
                    )
                    if capital is None:
                        capital = open_trade.margin

        # 3. Daily equity mark.
        if capital is not None:
            open_mtm = 0.0
            if open_trade is not None:
                dte = max((open_trade.expiry - today).days, 0)
                mark = bs_price(spot, open_trade.strike, dte / 365.0, sigma, "PE")
                open_mtm = (open_trade.entry_premium - mark) * params.lot_size
            equity_curve.append((today, round(capital + realized + open_mtm, 2)))

    if open_trade is not None:
        last_day, last_equity_spot = trading_days[-1], float(closes.iloc[-1])
        dte = max((open_trade.expiry - last_day).days, 0)
        sigma = hv.iloc[-1]
        mark = bs_price(last_equity_spot, open_trade.strike, dte / 365.0, sigma, "PE")
        close(open_trade, last_day, mark, "STOPPED")

    if capital is None or not equity_curve:
        return Result(trades=[], equity_curve=[], capital=0.0,
                      total_return_pct=0.0, max_drawdown_pct=0.0, win_rate_pct=0.0)

    equity = pd.Series([e for _, e in equity_curve],
                       index=[d for d, _ in equity_curve])
    drawdown = (equity.cummax() - equity) / equity.cummax()
    wins = sum(1 for t in trades if t.pnl is not None and t.pnl > 0)

    return Result(
        trades=trades,
        equity_curve=equity_curve,
        capital=capital,
        total_return_pct=round(100.0 * (equity.iloc[-1] - capital) / capital, 2),
        max_drawdown_pct=round(100.0 * float(drawdown.max()), 2),
        win_rate_pct=round(100.0 * wins / len(trades), 1) if trades else 0.0,
    )
