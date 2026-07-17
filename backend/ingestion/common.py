"""Shared ingestion helpers: Kite client, retry wrapper, instrument sync.

Run these scripts from backend/ as modules, e.g. `python3 -m ingestion.ingest_ohlc`
(the Makefile does this), so `app.*` imports resolve.
"""

import time

from kiteconnect import KiteConnect

from app.config import get_settings

# Symbols we track. EQUITY/INDEX rows get daily OHLC; OPTION_UNDERLYINGS
# additionally get option-chain snapshots.
EQUITY_SYMBOLS = ["HDFCBANK", "RELIANCE"]
INDEX_SYMBOLS = ["NIFTY 50"]
OPTION_UNDERLYINGS = ["HDFCBANK", "RELIANCE"]


def get_kite() -> KiteConnect:
    settings = get_settings()
    kite = KiteConnect(api_key=settings.kite_api_key)
    kite.set_access_token(settings.kite_access_token)
    return kite


def api_call(fn, *args, retries: int = 3, **kwargs):
    """Call a Kite API function with simple exponential backoff.

    Kite rate-limits (historical API: ~3 req/s) and occasionally times out;
    three attempts with 1s/2s/4s waits covers both without hiding real errors.
    """
    delay = 1.0
    for attempt in range(retries):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            if attempt == retries - 1:
                raise
            print(f"  API error: {exc!r} — retrying in {delay:.0f}s")
            time.sleep(delay)
            delay *= 2


def sync_instruments(conn, kite: KiteConnect) -> int:
    """Refresh the instruments table from Kite's daily instrument dump.

    Upserts equity/index rows for our symbols plus every CE/PE contract on our
    option underlyings. Expired contracts drop out of Kite's dump but stay in
    our table — their history remains referenced by ohlc/snapshot rows.
    """
    rows = []

    for inst in api_call(kite.instruments, "NSE"):
        symbol = inst["tradingsymbol"]
        if symbol in EQUITY_SYMBOLS and inst["segment"] == "NSE":
            rows.append((inst["instrument_token"], symbol, symbol, "EQ", None, None, 1))
        elif symbol in INDEX_SYMBOLS and inst["segment"] == "INDICES":
            rows.append((inst["instrument_token"], symbol, symbol, "INDEX", None, None, 1))

    for inst in api_call(kite.instruments, "NFO"):
        if inst["name"] in OPTION_UNDERLYINGS and inst["instrument_type"] in ("CE", "PE"):
            rows.append((
                inst["instrument_token"],
                inst["tradingsymbol"],
                inst["name"],
                inst["instrument_type"],
                inst["strike"],
                inst["expiry"],
                inst["lot_size"],
            ))

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO instruments
                (instrument_token, tradingsymbol, underlying, instrument_type,
                 strike, expiry, lot_size)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (instrument_token) DO UPDATE SET
                tradingsymbol   = EXCLUDED.tradingsymbol,
                underlying      = EXCLUDED.underlying,
                instrument_type = EXCLUDED.instrument_type,
                strike          = EXCLUDED.strike,
                expiry          = EXCLUDED.expiry,
                lot_size        = EXCLUDED.lot_size
            """,
            rows,
        )
    return len(rows)
