"""Daily OHLC ingestion. Idempotent — safe to re-run any time.

First run backfills from BACKFILL_START (as far back as we care to model);
subsequent runs resume from each instrument's last stored date. Kite's
historical API caps one request at 2000 daily candles, so backfill is chunked.
"""

import time
from datetime import date, timedelta

from app.db import get_conn
from ingestion.common import EQUITY_SYMBOLS, INDEX_SYMBOLS, api_call, get_kite, sync_instruments

BACKFILL_START = date(2015, 1, 1)
CHUNK_DAYS = 1800          # under Kite's 2000-candle cap per request
REQUEST_GAP_SECONDS = 0.4  # historical API allows ~3 req/s


def ingest_symbol(conn, kite, symbol: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT instrument_token FROM instruments
            WHERE tradingsymbol = %s AND instrument_type IN ('EQ', 'INDEX')
            """,
            (symbol,),
        )
        row = cur.fetchone()
        if row is None:
            raise RuntimeError(f"{symbol}: not found in instruments — did sync_instruments run?")
        token = row[0]

        cur.execute("SELECT max(date) FROM ohlc_daily WHERE instrument_token = %s", (token,))
        last_date = cur.fetchone()[0]

    start = (last_date + timedelta(days=1)) if last_date else BACKFILL_START
    today = date.today()
    total = 0

    while start <= today:
        end = min(start + timedelta(days=CHUNK_DAYS - 1), today)
        candles = api_call(kite.historical_data, token, start, end, "day")
        records = [
            (token, c["date"].date(), c["open"], c["high"], c["low"], c["close"], c["volume"])
            for c in candles
        ]
        if records:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO ohlc_daily
                        (instrument_token, date, open, high, low, close, volume)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (instrument_token, date) DO UPDATE SET
                        open = EXCLUDED.open, high = EXCLUDED.high,
                        low = EXCLUDED.low, close = EXCLUDED.close,
                        volume = EXCLUDED.volume
                    """,
                    records,
                )
            total += len(records)
        start = end + timedelta(days=1)
        time.sleep(REQUEST_GAP_SECONDS)

    return total


def main() -> None:
    kite = get_kite()
    with get_conn() as conn:
        n = sync_instruments(conn, kite)
        print(f"instruments: upserted {n} rows")
        for symbol in EQUITY_SYMBOLS + INDEX_SYMBOLS:
            count = ingest_symbol(conn, kite, symbol)
            print(f"{symbol}: upserted {count} candles")


if __name__ == "__main__":
    main()
