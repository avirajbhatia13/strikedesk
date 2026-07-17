"""Caliper: statistics engine over uploaded 1-minute OHLC data.

Purpose: quantify the "feel" a trader has for a stock they track daily, so the
same option-selling framework can be applied to one they don't. Pure pandas/
numpy — no I/O, no DB. The router owns upload parsing concerns.

Input contract: a DataFrame with a DatetimeIndex (1-minute bars, one NSE
session 09:15-15:30 per trading day) and columns open/high/low/close/volume.

Cycle model: enter at `entry_time` on `entry_weekday`, hold until the close of
the next `expiry_weekday` (e.g. Tuesday 09:15 -> next Tuesday). For each cycle
we record the worst excursion in BOTH directions using intraday highs/lows —
a short strike is busted by a touch, not by where the week closes.
"""

import io
import math
from dataclasses import dataclass
from datetime import time

import numpy as np
import pandas as pd

DISTANCES_PCT = [3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0]

_DATETIME_CANDIDATES = ["datetime", "date_time", "timestamp", "date"]
_REQUIRED = ["open", "high", "low", "close"]


def load_ohlc(raw: bytes, filename: str) -> pd.DataFrame:
    """Parse a CSV/Excel of 1-minute bars into the canonical frame.

    Accepts either a single datetime column (any of {datetime, date_time,
    timestamp, date}) or separate `date` + `time` columns. Column names are
    matched case-insensitively.
    """
    buf = io.BytesIO(raw)
    if filename.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(buf)
    else:
        df = pd.read_csv(buf)

    df.columns = [str(c).strip().lower() for c in df.columns]

    if "date" in df.columns and "time" in df.columns:
        dt = pd.to_datetime(df["date"].astype(str) + " " + df["time"].astype(str))
    else:
        col = next((c for c in _DATETIME_CANDIDATES if c in df.columns), None)
        if col is None:
            raise ValueError(
                f"No datetime column found. Expected one of {_DATETIME_CANDIDATES} "
                f"or separate 'date'+'time' columns; got {list(df.columns)}"
            )
        dt = pd.to_datetime(df[col])

    missing = [c for c in _REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing OHLC columns: {missing}; got {list(df.columns)}")

    out = df[_REQUIRED].copy()
    out["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0) \
        if "volume" in df.columns else 0
    out.index = pd.DatetimeIndex(dt)
    out = out.sort_index().dropna(subset=_REQUIRED)
    if len(out) < 500:
        raise ValueError(f"Only {len(out)} usable rows — expected weeks of 1-minute data.")
    return out


def to_daily(df: pd.DataFrame) -> pd.DataFrame:
    daily = df.resample("D").agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"),
        close=("close", "last"), volume=("volume", "sum"),
    ).dropna(subset=["open", "close"])
    return daily


def daily_stats(daily: pd.DataFrame) -> dict:
    range_pct = (daily["high"] - daily["low"]) / daily["open"] * 100
    oc_move_pct = (daily["close"] - daily["open"]).abs() / daily["open"] * 100
    ret_pct = daily["close"].pct_change().dropna() * 100
    return {
        "trading_days": int(len(daily)),
        "mean_range_pct": round(float(range_pct.mean()), 2),
        "median_range_pct": round(float(range_pct.median()), 2),
        "p95_range_pct": round(float(range_pct.quantile(0.95)), 2),
        "mean_abs_oc_move_pct": round(float(oc_move_pct.mean()), 2),
        "mean_daily_ret_pct": round(float(ret_pct.mean()), 3),
        "std_daily_ret_pct": round(float(ret_pct.std()), 2),
        "annualized_vol_pct": round(float(ret_pct.std() * math.sqrt(252)), 1),
        "mean_daily_volume": int(daily["volume"].mean()),
    }


@dataclass
class Cycle:
    entry_date: str
    expiry_date: str
    days: int
    entry_price: float
    max_up_pct: float      # worst excursion against a short call (intraday high)
    max_down_pct: float    # worst excursion against a short put (intraday low)
    close_ret_pct: float   # where the cycle actually settled


def build_cycles(df: pd.DataFrame, entry_weekday: int, expiry_weekday: int,
                 entry_time_str: str) -> list[Cycle]:
    hh, mm = (int(x) for x in entry_time_str.split(":"))
    entry_t = time(hh, mm)

    session_dates = sorted({ts.date() for ts in df.index})
    entry_days = [d for d in session_dates if d.weekday() == entry_weekday]
    expiry_days = [d for d in session_dates if d.weekday() == expiry_weekday]

    index = df.index
    highs = df["high"].to_numpy()
    lows = df["low"].to_numpy()
    opens = df["open"].to_numpy()
    closes = df["close"].to_numpy()

    cycles: list[Cycle] = []
    for entry_day in entry_days:
        expiry_day = next((d for d in expiry_days if d > entry_day), None)
        if expiry_day is None:
            break  # ran off the end of the dataset

        entry_ts = pd.Timestamp.combine(entry_day, entry_t)
        start = index.searchsorted(entry_ts)
        end = index.searchsorted(pd.Timestamp(expiry_day) + pd.Timedelta(days=1))
        if end - start < 2:
            continue  # e.g. entry_time after that session's last bar

        entry_price = float(opens[start])
        window_high = float(highs[start:end].max())
        window_low = float(lows[start:end].min())
        cycles.append(Cycle(
            entry_date=str(entry_day),
            expiry_date=str(expiry_day),
            days=(expiry_day - entry_day).days,
            entry_price=round(entry_price, 2),
            max_up_pct=round((window_high / entry_price - 1) * 100, 2),
            max_down_pct=round((1 - window_low / entry_price) * 100, 2),
            close_ret_pct=round((float(closes[end - 1]) / entry_price - 1) * 100, 2),
        ))
    return cycles


def win_table(cycles: list[Cycle]) -> list[dict]:
    """For each strike distance: how often each side (and both) survived.
    'Safe' means the intraday extreme never touched the strike."""
    n = len(cycles)
    out = []
    for d in DISTANCES_PCT:
        call_safe = sum(1 for c in cycles if c.max_up_pct < d)
        put_safe = sum(1 for c in cycles if c.max_down_pct < d)
        both_safe = sum(1 for c in cycles if c.max_up_pct < d and c.max_down_pct < d)
        out.append({
            "distance_pct": d,
            "call_side_win_pct": round(100 * call_safe / n, 1),
            "put_side_win_pct": round(100 * put_safe / n, 1),
            "strangle_win_pct": round(100 * both_safe / n, 1),
            "call_busts": n - call_safe,
            "put_busts": n - put_safe,
        })
    return out


def outlier_analysis(cycles: list[Cycle], coverage_pct: float) -> dict:
    """Percentile-boundary outliers on cycle close returns (the screenshot-style
    scatter): with 90% coverage, boundaries sit at the 5th/95th percentiles."""
    rets = np.array([c.close_ret_pct for c in cycles])
    tail = (100.0 - coverage_pct) / 2.0
    lower = float(np.percentile(rets, tail))
    upper = float(np.percentile(rets, 100.0 - tail))

    outliers = []
    for c in cycles:
        if c.close_ret_pct < lower or c.close_ret_pct > upper:
            outliers.append({
                "entry_date": c.entry_date,
                "expiry_date": c.expiry_date,
                "close_ret_pct": c.close_ret_pct,
                "side": "downside" if c.close_ret_pct < lower else "upside",
            })
    outliers.sort(key=lambda o: abs(o["close_ret_pct"]), reverse=True)

    return {
        "coverage_pct": coverage_pct,
        "lower_bound_pct": round(lower, 2),
        "upper_bound_pct": round(upper, 2),
        "n_outliers": len(outliers),
        "outlier_rate_pct": round(100 * len(outliers) / len(cycles), 1),
        "downside": sum(1 for o in outliers if o["side"] == "downside"),
        "upside": sum(1 for o in outliers if o["side"] == "upside"),
        "outliers": outliers,
    }


def monthly_returns(daily: pd.DataFrame) -> dict:
    """Intra-month move (first close -> last close) per calendar month."""
    grouped = daily["close"].groupby([daily.index.year, daily.index.month])
    rows: dict[int, dict[int, float]] = {}
    values = []
    for (year, month), series in grouped:
        ret = round((float(series.iloc[-1]) / float(series.iloc[0]) - 1) * 100, 2)
        rows.setdefault(int(year), {})[int(month)] = ret
        values.append(ret)
    values_arr = np.array(values)
    return {
        "grid": [{"year": y, "months": m} for y, m in sorted(rows.items())],
        "mean_monthly_ret_pct": round(float(values_arr.mean()), 2),
        "mean_abs_monthly_move_pct": round(float(np.abs(values_arr).mean()), 2),
        "pct_positive_months": round(100 * float((values_arr > 0).mean()), 1),
    }


def volume_profile(df: pd.DataFrame) -> list[dict]:
    by_hour = df["volume"].groupby(df.index.hour).mean()
    return [{"hour": f"{int(h):02d}:00", "avg_volume": int(v)} for h, v in by_hour.items()]


def analyze(df: pd.DataFrame, entry_weekday: int, expiry_weekday: int,
            entry_time_str: str, coverage_pct: float) -> dict:
    daily = to_daily(df)
    cycles = build_cycles(df, entry_weekday, expiry_weekday, entry_time_str)
    if len(cycles) < 5:
        raise ValueError(
            f"Only {len(cycles)} complete cycles in the data — "
            f"need more history for meaningful statistics."
        )
    return {
        "meta": {
            "rows": int(len(df)),
            "start": str(df.index[0]),
            "end": str(df.index[-1]),
            "entry": f"weekday {entry_weekday} at {entry_time_str}",
            "expiry": f"next weekday {expiry_weekday} close",
        },
        "daily": daily_stats(daily),
        "cycles": {
            "n": len(cycles),
            "mean_days": round(float(np.mean([c.days for c in cycles])), 1),
            "records": [vars(c) for c in cycles],
        },
        "win_table": win_table(cycles),
        "outliers": outlier_analysis(cycles, coverage_pct),
        "monthly": monthly_returns(daily),
        "volume_by_hour": volume_profile(df),
    }
