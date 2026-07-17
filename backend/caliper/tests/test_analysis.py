"""Caliper tests on synthetic 1-minute data — deterministic, no I/O."""

import numpy as np
import pandas as pd
import pytest

from caliper.analysis import analyze, build_cycles, load_ohlc, to_daily


def minute_frame(weeks: int = 8, base: float = 1000.0) -> pd.DataFrame:
    """Flat 1-minute series over `weeks` of Mon-Fri sessions (09:15-15:30)."""
    days = pd.bdate_range("2024-01-01", periods=weeks * 5)
    frames = []
    for day in days:
        idx = pd.date_range(day + pd.Timedelta(hours=9, minutes=15),
                            day + pd.Timedelta(hours=15, minutes=30), freq="1min")
        frames.append(pd.DataFrame(
            {"open": base, "high": base * 1.001, "low": base * 0.999,
             "close": base, "volume": 100},
            index=idx,
        ))
    return pd.concat(frames)


def spike_day(df: pd.DataFrame, date: str, factor: float) -> pd.DataFrame:
    """Multiply one session's high (or low if factor<1) to simulate a shock."""
    mask = df.index.normalize() == pd.Timestamp(date)
    col = "high" if factor > 1 else "low"
    df.loc[mask, col] = df.loc[mask, col] * factor
    return df


def test_cycles_tuesday_to_tuesday():
    df = minute_frame(weeks=6)
    cycles = build_cycles(df, entry_weekday=1, expiry_weekday=1, entry_time_str="09:15")
    # 6 Tuesdays in the data; the last has no following Tuesday -> 5 cycles
    assert len(cycles) == 5
    assert all(c.days == 7 for c in cycles)
    assert all(c.entry_price == pytest.approx(1000.0) for c in cycles)


def test_intraday_touch_busts_the_side():
    """A single-day +8% spike must bust the 7% call side of that cycle even
    though the cycle CLOSES flat — touch-based accounting, not close-based."""
    df = spike_day(minute_frame(weeks=6), "2024-01-10", 1.08)  # a Wednesday
    cycles = build_cycles(df, 1, 1, "09:15")
    hit = [c for c in cycles if c.entry_date < "2024-01-10" <= c.expiry_date]
    assert len(hit) == 1
    assert hit[0].max_up_pct >= 7.0
    assert hit[0].close_ret_pct == pytest.approx(0.0, abs=0.01)

    result = analyze(df, 1, 1, "09:15", coverage_pct=90.0)
    row7 = next(r for r in result["win_table"] if r["distance_pct"] == 7.0)
    assert row7["call_busts"] == 1
    assert row7["put_busts"] == 0
    assert row7["strangle_win_pct"] < 100.0


def test_analyze_shape_and_determinism():
    df = minute_frame(weeks=10)
    a = analyze(df, 1, 1, "09:15", 90.0)
    b = analyze(df, 1, 1, "09:15", 90.0)
    assert a == b
    assert a["cycles"]["n"] == 9
    assert a["daily"]["trading_days"] == 50
    assert len(a["win_table"]) == 8
    assert a["monthly"]["grid"]  # at least one month present
    assert a["volume_by_hour"][0]["hour"] == "09:00"


def test_load_ohlc_column_flexibility():
    df = minute_frame(weeks=2)
    csv = df.rename_axis("Timestamp").reset_index().to_csv(index=False).encode()
    loaded = load_ohlc(csv, "sample.csv")
    assert list(loaded.columns) == ["open", "high", "low", "close", "volume"]
    assert len(loaded) == len(df)

    with pytest.raises(ValueError, match="No datetime column"):
        load_ohlc(b"a,b\n1,2\n" * 300, "bad.csv")


def test_to_daily_aggregation():
    daily = to_daily(minute_frame(weeks=2))
    assert len(daily) == 10  # weekends dropped
    assert daily["volume"].iloc[0] == 100 * 376  # 09:15..15:30 inclusive
