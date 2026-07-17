"""Option-chain snapshot ingestion. Run once per trading day (market hours).

For each underlying: find the nearest monthly expiry, quote every strike in
one or two batched calls, invert Black-Scholes for IV, and insert one batch
of rows sharing a single snapshot_time. Append-only — this table is our
self-built historical IV dataset.
"""

from datetime import date, datetime, timezone

from app.db import get_conn
from ingestion.common import OPTION_UNDERLYINGS, api_call, get_kite, sync_instruments
from quant.iv import implied_vol

QUOTE_BATCH_SIZE = 400  # kite.quote() accepts up to 500 instruments per call


def snapshot_underlying(conn, kite, underlying: str, snapshot_time: datetime) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT min(expiry) FROM instruments
            WHERE underlying = %s AND instrument_type = 'PE' AND expiry >= CURRENT_DATE
            """,
            (underlying,),
        )
        expiry = cur.fetchone()[0]
        if expiry is None:
            raise RuntimeError(f"{underlying}: no live expiries in instruments table")

        cur.execute(
            """
            SELECT tradingsymbol, strike, instrument_type FROM instruments
            WHERE underlying = %s AND expiry = %s AND instrument_type IN ('CE', 'PE')
            ORDER BY strike
            """,
            (underlying, expiry),
        )
        contracts = cur.fetchall()

    spot = api_call(kite.ltp, [f"NSE:{underlying}"])[f"NSE:{underlying}"]["last_price"]
    t_years = max((expiry - date.today()).days, 0) / 365.0

    quotes = {}
    keys = [f"NFO:{symbol}" for symbol, _, _ in contracts]
    for i in range(0, len(keys), QUOTE_BATCH_SIZE):
        quotes.update(api_call(kite.quote, keys[i:i + QUOTE_BATCH_SIZE]))

    rows = []
    for symbol, strike, option_type in contracts:
        quote = quotes.get(f"NFO:{symbol}")
        if quote is None:
            continue
        last_price = quote["last_price"]
        iv = implied_vol(last_price, spot, float(strike), t_years, option_type)
        rows.append((
            snapshot_time, underlying, spot, expiry, strike, option_type,
            last_price, iv, quote.get("oi"), quote.get("volume"),
        ))

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO option_chain_snapshots
                (snapshot_time, underlying, spot_price, expiry, strike, option_type,
                 last_price, iv, oi, volume)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT ON CONSTRAINT uq_chain_snapshot DO NOTHING
            """,
            rows,
        )

    with_iv = sum(1 for r in rows if r[6] is not None)
    print(f"{underlying}: expiry {expiry}, spot {spot}, "
          f"{len(rows)} strikes snapshotted ({with_iv} with IV)")
    return len(rows)


def main() -> None:
    kite = get_kite()
    snapshot_time = datetime.now(timezone.utc)
    with get_conn() as conn:
        sync_instruments(conn, kite)
        for underlying in OPTION_UNDERLYINGS:
            snapshot_underlying(conn, kite, underlying, snapshot_time)


if __name__ == "__main__":
    main()
