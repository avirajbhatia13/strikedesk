-- StrikeDesk schema. Applied once via Supabase SQL editor (or psql).
-- Subsequent changes go in db/migrations/ as numbered files.

-- 1. instruments: reference table. One row per tradable contract or underlying.
--    instrument_token is Kite's own unique numeric ID — adopted as the PK so every
--    join back to API data is a direct lookup, no surrogate mapping layer.
CREATE TABLE instruments (
    instrument_token  BIGINT PRIMARY KEY,
    tradingsymbol     TEXT NOT NULL,            -- e.g. HDFCBANK26JUL1450PE
    underlying        TEXT NOT NULL,            -- e.g. HDFCBANK, RELIANCE, NIFTY 50
    instrument_type   TEXT NOT NULL,            -- EQ | CE | PE | INDEX
    strike            NUMERIC(10,2),            -- NULL for equity/index rows
    expiry            DATE,                     -- NULL for equity/index rows
    lot_size          INT NOT NULL DEFAULT 1,   -- contract lot size (1 for EQ/INDEX)
    CONSTRAINT chk_instrument_type CHECK (instrument_type IN ('EQ','CE','PE','INDEX'))
);

-- Lookup path used by ingestion & strike selector:
-- "all PEs for HDFCBANK expiring 2026-07-30"
CREATE INDEX idx_instruments_underlying_expiry
    ON instruments (underlying, expiry, instrument_type);

-- 2. ohlc_daily: fact table for daily candles.
--    Natural composite PK (instrument_token, date):
--    (a) dedup for free — re-running ingestion cannot create duplicates,
--    (b) the PK's B-tree already serves the #1 query pattern
--        ("all rows for token X ordered by date") — no extra index needed.
CREATE TABLE ohlc_daily (
    instrument_token  BIGINT NOT NULL REFERENCES instruments(instrument_token),
    date              DATE   NOT NULL,
    open              NUMERIC(12,2) NOT NULL,
    high              NUMERIC(12,2) NOT NULL,
    low               NUMERIC(12,2) NOT NULL,
    close             NUMERIC(12,2) NOT NULL,
    volume            BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (instrument_token, date)
);

-- 3. option_chain_snapshots: append-only. One batch of rows per daily run, all
--    sharing one snapshot_time. This table builds our own historical IV dataset
--    (otherwise paid data) — it is never updated, only inserted into.
--    Surrogate PK because the natural key is 5 columns wide; the natural key is
--    still enforced with UNIQUE so a re-run cannot double-insert a batch.
CREATE TABLE option_chain_snapshots (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_time  TIMESTAMPTZ NOT NULL,
    underlying     TEXT NOT NULL,
    spot_price     NUMERIC(12,2) NOT NULL,      -- underlying LTP at snapshot time;
                                                -- makes each snapshot self-contained
                                                -- (ATM detection, distance-from-spot)
    expiry         DATE NOT NULL,
    strike         NUMERIC(10,2) NOT NULL,
    option_type    TEXT NOT NULL CHECK (option_type IN ('CE','PE')),
    last_price     NUMERIC(12,2),
    iv             NUMERIC(8,4),               -- annualized, e.g. 0.1850 = 18.5%
    oi             BIGINT,
    volume         BIGINT,
    CONSTRAINT uq_chain_snapshot UNIQUE (snapshot_time, underlying, expiry, strike, option_type)
);

-- Serves both hot queries: "latest snapshot for X" (strike selector) and
-- "historical IV for X" (IV percentile).
CREATE INDEX idx_chain_underlying_time
    ON option_chain_snapshots (underlying, snapshot_time DESC);

-- 4. backtest_runs: one row per backtest — parameters in, summary metrics out.
--    Explicit columns rather than a JSON params blob: there is exactly ONE
--    strategy template, so columns are self-documenting and queryable.
CREATE TABLE backtest_runs (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    underlying       TEXT NOT NULL,
    otm_distance_pct NUMERIC(5,2),             -- entry rule: % below spot (one of these two set)
    delta_proxy      NUMERIC(4,3),             -- entry rule alternative
    entry_dte        INT NOT NULL,             -- days to expiry at entry
    profit_exit_pct  NUMERIC(5,2) NOT NULL DEFAULT 50.0,
    start_date       DATE NOT NULL,
    end_date         DATE NOT NULL,
    -- results (NULL until the run completes)
    total_return_pct NUMERIC(8,2),
    max_drawdown_pct NUMERIC(8,2),
    win_rate_pct     NUMERIC(5,2),
    n_trades         INT
);

-- 5. backtest_trades: per-trade log, child of a run. Cascade delete because a
--    run's trades are meaningless without the run.
CREATE TABLE backtest_trades (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         BIGINT NOT NULL REFERENCES backtest_runs(id) ON DELETE CASCADE,
    entry_date     DATE NOT NULL,
    exit_date      DATE,
    expiry         DATE NOT NULL,
    strike         NUMERIC(10,2) NOT NULL,
    entry_premium  NUMERIC(12,2) NOT NULL,     -- Black-Scholes modeled (documented assumption)
    exit_premium   NUMERIC(12,2),
    pnl            NUMERIC(14,2),
    exit_reason    TEXT CHECK (exit_reason IN ('PROFIT_TARGET','EXPIRY','STOPPED'))
);

CREATE INDEX idx_trades_run ON backtest_trades (run_id);

-- Lock down Supabase's auto-generated REST API: RLS with no policies denies
-- everything to the anon/authenticated roles. Our backend is unaffected — it
-- connects directly as the table owner (postgres), which bypasses RLS.
ALTER TABLE instruments            ENABLE ROW LEVEL SECURITY;
ALTER TABLE ohlc_daily             ENABLE ROW LEVEL SECURITY;
ALTER TABLE option_chain_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE backtest_runs          ENABLE ROW LEVEL SECURITY;
ALTER TABLE backtest_trades        ENABLE ROW LEVEL SECURITY;
