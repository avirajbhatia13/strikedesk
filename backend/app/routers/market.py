"""Market data endpoints: underlyings, option chain with IV percentile,
and the strike-selector table. All reads come from our DB — never the
Kite API directly (the ingestion pipeline is the only writer).
"""

from datetime import date

from fastapi import APIRouter, HTTPException

from app.db import get_conn
from quant.margin import short_put_margin

router = APIRouter()


@router.get("/underlyings")
def underlyings() -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT underlying, max(lot_size) AS lot_size
            FROM instruments
            WHERE instrument_type = 'PE' AND expiry >= CURRENT_DATE
            GROUP BY underlying
            ORDER BY underlying
            """
        )
        return [{"underlying": u, "lot_size": lot} for u, lot in cur.fetchall()]


def _latest_snapshot_time(cur, underlying: str):
    cur.execute(
        "SELECT max(snapshot_time) FROM option_chain_snapshots WHERE underlying = %s",
        (underlying,),
    )
    ts = cur.fetchone()[0]
    if ts is None:
        raise HTTPException(404, f"No snapshots for {underlying} — run `make ingest` first.")
    return ts


@router.get("/chain/{underlying}")
def chain(underlying: str) -> dict:
    """Latest snapshot plus ATM IV and its percentile vs. our own history.

    ATM IV per snapshot = median IV of PE strikes within ±5% of that
    snapshot's spot. The percentile is the fraction of historical snapshots
    with ATM IV below today's — computed against data *we* collected, which
    is the whole point of the snapshot table.
    """
    with get_conn() as conn, conn.cursor() as cur:
        ts = _latest_snapshot_time(cur, underlying)

        cur.execute(
            """
            SELECT spot_price, expiry, strike, option_type, last_price, iv, oi, volume
            FROM option_chain_snapshots
            WHERE underlying = %s AND snapshot_time = %s
            ORDER BY strike, option_type
            """,
            (underlying, ts),
        )
        rows = cur.fetchall()
        spot = float(rows[0][0])
        expiry = rows[0][1]

        # One ATM-IV value per historical snapshot (includes the latest).
        cur.execute(
            """
            SELECT snapshot_time,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY iv) AS atm_iv
            FROM option_chain_snapshots
            WHERE underlying = %s
              AND option_type = 'PE'
              AND iv IS NOT NULL
              AND strike BETWEEN spot_price * 0.95 AND spot_price * 1.05
            GROUP BY snapshot_time
            ORDER BY snapshot_time
            """,
            (underlying,),
        )
        history = cur.fetchall()

    atm_by_time = {t: float(v) for t, v in history}
    atm_iv = atm_by_time.get(ts)
    iv_percentile = None
    if atm_iv is not None and len(history) > 1:
        below = sum(1 for t, v in atm_by_time.items() if t != ts and v < atm_iv)
        iv_percentile = round(100.0 * below / (len(history) - 1), 1)

    return {
        "underlying": underlying,
        "snapshot_time": ts,
        "spot": spot,
        "expiry": expiry,
        "atm_iv": atm_iv,
        "iv_percentile": iv_percentile,
        "history_snapshots": len(history),
        "chain": [
            {
                "strike": float(strike), "option_type": ot,
                "last_price": float(lp) if lp is not None else None,
                "iv": float(iv) if iv is not None else None,
                "oi": oi, "volume": vol,
            }
            for _, _, strike, ot, lp, iv, oi, vol in rows
        ],
    }


@router.get("/strikes/{underlying}")
def strikes(underlying: str) -> dict:
    """The strike-selector table: OTM puts for the current monthly expiry with
    premium, distance from spot, approximate margin, return on margin, and
    annualized yield. Mirrors the pre-trade mental calculation exactly.
    """
    with get_conn() as conn, conn.cursor() as cur:
        ts = _latest_snapshot_time(cur, underlying)

        cur.execute(
            """
            SELECT s.spot_price, s.expiry, s.strike, s.last_price, s.iv, s.oi,
                   (SELECT max(lot_size) FROM instruments
                    WHERE underlying = %s AND instrument_type = 'PE'
                      AND expiry = s.expiry) AS lot_size
            FROM option_chain_snapshots s
            WHERE s.underlying = %s AND s.snapshot_time = %s
              AND s.option_type = 'PE'
              AND s.strike <= s.spot_price       -- OTM puts only
              AND s.last_price > 0
            ORDER BY s.strike DESC
            """,
            (underlying, underlying, ts),
        )
        rows = cur.fetchall()
        if not rows:
            raise HTTPException(404, f"No OTM put quotes in the latest {underlying} snapshot.")

    spot = float(rows[0][0])
    expiry = rows[0][1]
    lot_size = int(rows[0][6] or 1)
    dte = max((expiry - date.today()).days, 1)

    table = []
    for _, _, strike, premium, iv, oi, _ in rows:
        strike, premium = float(strike), float(premium)
        margin = short_put_margin(spot, strike, premium, lot_size)
        rom_pct = 100.0 * premium * lot_size / margin
        table.append({
            "strike": strike,
            "premium": premium,
            "distance_pct": round(100.0 * (spot - strike) / spot, 2),
            "iv": float(iv) if iv is not None else None,
            "oi": oi,
            "margin_approx": round(margin, 0),
            "premium_per_lot": round(premium * lot_size, 0),
            "return_on_margin_pct": round(rom_pct, 2),
            "annualized_pct": round(rom_pct * 365.0 / dte, 1),
        })

    return {
        "underlying": underlying,
        "snapshot_time": ts,
        "spot": spot,
        "expiry": expiry,
        "dte": dte,
        "lot_size": lot_size,
        "margin_note": "Margin is an approximation of SPAN+exposure; see quant/margin.py.",
        "strikes": table,
    }


@router.get("/status")
def status() -> dict:
    """Pipeline health for the dashboard: what data do we actually have."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT i.tradingsymbol, count(o.date), max(o.date)
            FROM instruments i
            LEFT JOIN ohlc_daily o USING (instrument_token)
            WHERE i.instrument_type IN ('EQ', 'INDEX')
            GROUP BY i.tradingsymbol ORDER BY i.tradingsymbol
            """
        )
        ohlc = [
            {"symbol": s, "candles": n, "last_date": d} for s, n, d in cur.fetchall()
        ]
        cur.execute(
            """
            SELECT underlying, count(DISTINCT snapshot_time), max(snapshot_time)
            FROM option_chain_snapshots
            GROUP BY underlying ORDER BY underlying
            """
        )
        chains = [
            {"underlying": u, "snapshots": n, "last_snapshot": t} for u, n, t in cur.fetchall()
        ]
    return {"ohlc": ohlc, "chain_snapshots": chains}
