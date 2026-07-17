"""Engine tests on synthetic price series — no DB, no API, fully deterministic."""

from datetime import date

import pandas as pd
import pytest

from backtest.engine import Params, run_backtest
from backtest.expiries import last_thursday, monthly_expiries


def zigzag_series(start: str, days: int, base: float = 1000.0,
                  amplitude: float = 0.0126) -> pd.Series:
    """Flat-on-average series with deterministic +/- `amplitude` daily moves.
    std of alternating +/-a returns is a, so annualized HV = a * sqrt(252):
    0.0126 * 15.87 ~= 20% — a realistic large-cap vol, high enough that a
    5% OTM put has real premium. No randomness anywhere."""
    index = pd.bdate_range(start, periods=days)
    prices, price = [], base
    for i in range(days):
        price *= 1 + amplitude * (1 if i % 2 == 0 else -1)
        prices.append(price)
    return pd.Series(prices, index=index)


PARAMS = Params(otm_distance_pct=5.0, entry_dte=35, profit_exit_pct=50.0,
                lot_size=100, strike_step=10.0, hv_window=30)


def test_last_thursday():
    assert last_thursday(2026, 7) == date(2026, 7, 30)
    assert last_thursday(2024, 2) == date(2024, 2, 29)  # leap-year edge


def test_monthly_expiries_range():
    expiries = monthly_expiries(date(2024, 1, 1), date(2024, 6, 30))
    assert len(expiries) == 6
    assert all(e.weekday() == 3 for e in expiries)


def test_flat_market_hits_profit_target():
    """In a flat market, a 5% OTM short put decays -> profit-target exits dominate.
    (The final trade is force-closed at end of data and may be a tiny loss,
    so we don't demand a 100% win rate.)"""
    result = run_backtest(zigzag_series("2024-01-01", 300), PARAMS)
    assert len(result.trades) >= 5
    assert result.win_rate_pct >= 80.0
    assert all(t.exit_reason in ("PROFIT_TARGET", "EXPIRY", "STOPPED")
               for t in result.trades)
    assert any(t.exit_reason == "PROFIT_TARGET" for t in result.trades)
    assert result.total_return_pct > 0


def test_crash_produces_losing_trade():
    """A -35% single-day crash pushes the short put deep ITM -> a real loss."""
    series = zigzag_series("2024-01-01", 300)
    series.iloc[60:] *= 0.65  # crash on day 60, market stays down
    result = run_backtest(series, PARAMS)
    losers = [t for t in result.trades if t.pnl < 0]
    assert losers, "expected at least one losing trade after the crash"
    assert result.win_rate_pct < 100.0
    assert result.max_drawdown_pct > 0


def test_deterministic():
    series = zigzag_series("2024-01-01", 300)
    a, b = run_backtest(series, PARAMS), run_backtest(series, PARAMS)
    assert [(t.entry_date, t.strike, t.pnl) for t in a.trades] == \
           [(t.entry_date, t.strike, t.pnl) for t in b.trades]
    assert a.equity_curve == b.equity_curve


def test_pnl_consistency():
    """Equity end state must equal capital + sum of trade PnLs once all closed."""
    result = run_backtest(zigzag_series("2024-01-01", 300), PARAMS)
    total_pnl = sum(t.pnl for t in result.trades)
    final_equity = result.equity_curve[-1][1]
    assert final_equity == pytest.approx(result.capital + total_pnl, abs=1.0)
