"""Backtest endpoints: run a backtest (persisting run + trades) and list
past runs. The engine itself is pure — this router owns all I/O.
"""

from datetime import date

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_conn
from backtest.engine import Params, run_backtest

router = APIRouter(prefix="/backtest")


class BacktestRequest(BaseModel):
    underlying: str
    otm_distance_pct: float = Field(gt=0, le=30)
    entry_dte: int = Field(gt=0, le=60)
    profit_exit_pct: float = Field(default=50.0, gt=0, le=100)
    start_date: date
    end_date: date
    strike_step: float = Field(default=10.0, gt=0)


def _load_closes(cur, underlying: str, start: date, end: date) -> pd.Series:
    cur.execute(
        """
        SELECT o.date, o.close
        FROM ohlc_daily o
        JOIN instruments i USING (instrument_token)
        WHERE i.tradingsymbol = %s AND i.instrument_type IN ('EQ', 'INDEX')
          AND o.date BETWEEN %s AND %s
        ORDER BY o.date
        """,
        (underlying, start, end),
    )
    rows = cur.fetchall()
    if len(rows) < 60:  # need at least hv_window + a couple of expiry cycles
        raise HTTPException(
            422,
            f"Only {len(rows)} candles for {underlying} in range — "
            f"run `make ingest` or widen the date range.",
        )
    return pd.Series(
        [float(close) for _, close in rows],
        index=pd.DatetimeIndex([d for d, _ in rows]),
    )


@router.post("/run")
def run(req: BacktestRequest) -> dict:
    with get_conn() as conn, conn.cursor() as cur:
        closes = _load_closes(cur, req.underlying, req.start_date, req.end_date)

        cur.execute(
            "SELECT max(lot_size) FROM instruments WHERE underlying = %s AND instrument_type = 'PE'",
            (req.underlying,),
        )
        lot_size = cur.fetchone()[0] or 1  # 1 until the NFO dump has been synced

        params = Params(
            otm_distance_pct=req.otm_distance_pct,
            entry_dte=req.entry_dte,
            profit_exit_pct=req.profit_exit_pct,
            lot_size=lot_size,
            strike_step=req.strike_step,
        )
        result = run_backtest(closes, params)

        cur.execute(
            """
            INSERT INTO backtest_runs
                (underlying, otm_distance_pct, entry_dte, profit_exit_pct,
                 start_date, end_date, total_return_pct, max_drawdown_pct,
                 win_rate_pct, n_trades)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (req.underlying, req.otm_distance_pct, req.entry_dte,
             req.profit_exit_pct, req.start_date, req.end_date,
             result.total_return_pct, result.max_drawdown_pct,
             result.win_rate_pct, len(result.trades)),
        )
        run_id = cur.fetchone()[0]

        cur.executemany(
            """
            INSERT INTO backtest_trades
                (run_id, entry_date, exit_date, expiry, strike,
                 entry_premium, exit_premium, pnl, exit_reason)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (run_id, t.entry_date, t.exit_date, t.expiry, t.strike,
                 t.entry_premium, t.exit_premium, t.pnl, t.exit_reason)
                for t in result.trades
            ],
        )

    return {
        "run_id": run_id,
        "underlying": req.underlying,
        "lot_size": lot_size,
        "capital": result.capital,
        "total_return_pct": result.total_return_pct,
        "max_drawdown_pct": result.max_drawdown_pct,
        "win_rate_pct": result.win_rate_pct,
        "n_trades": len(result.trades),
        "equity_curve": [{"date": d, "equity": e} for d, e in result.equity_curve],
        "trades": [
            {
                "entry_date": t.entry_date, "exit_date": t.exit_date,
                "expiry": t.expiry, "strike": t.strike,
                "entry_premium": t.entry_premium, "exit_premium": t.exit_premium,
                "pnl": t.pnl, "exit_reason": t.exit_reason,
            }
            for t in result.trades
        ],
    }


@router.get("/runs")
def runs() -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, created_at, underlying, otm_distance_pct, entry_dte,
                   profit_exit_pct, start_date, end_date, total_return_pct,
                   max_drawdown_pct, win_rate_pct, n_trades
            FROM backtest_runs ORDER BY created_at DESC LIMIT 50
            """
        )
        columns = [d.name for d in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
