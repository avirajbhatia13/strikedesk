# StrikeDesk

A personal options-selling platform for NSE: market data pipeline, IV tracker +
strike selector, and a short-put backtester. Built around one real strategy —
selling deep OTM monthly puts on large-cap stocks, exiting at 50% of max profit.

## Modules

1. **Market Data Pipeline** — daily OHLC and option-chain snapshots ingested
   from the Kite Connect API into Supabase Postgres. Every other module reads
   from the DB, never from the API directly.
2. **IV Tracker + Strike Selector** — current IV vs. its own historical
   percentile, plus a strike table (premium, distance from spot, margin,
   return on margin, annualized yield) for the current monthly expiry.
3. **Backtester** — exactly one strategy template: short put, parameterized by
   OTM distance / DTE at entry / 50% profit exit, hold-to-expiry fallback.

*Architecture diagram, setup instructions, design decisions, and known
limitations will be completed in Phase 4.*

## Quick start

```bash
cp .env.example .env        # fill in Kite + Supabase credentials
cd backend && pip install -r requirements.txt
make token                  # daily Kite login -> writes KITE_ACCESS_TOKEN to .env
make ingest                 # pull OHLC + option chain snapshot into the DB
```
