# Caliper — Stock Behaviour Profiler

A single, self-contained HTML file. Open [`caliper.html`](caliper.html) in any
browser — no server, no build, no dependencies. Your data never leaves the
browser (nothing is uploaded; everything runs in client-side JavaScript).

**Nothing to source to try it:** three real datasets (Reliance, HDFC Bank,
Nifty 50 — daily, Jan 2020 → Jul 2026) are bundled in as one-click buttons, so
anyone can open the file and see a full analysis immediately. To profile your
own ticker there's a built-in guide for pulling free daily OHLC from
Investing.com. Every metric has a hover tooltip (what it is · what it means ·
what it says for option selling), and each section ends with a plain-English
read-through of what the numbers imply for a premium seller.

## What it does

Drop in daily OHLC (CSV or TSV, as much history as you have) and Caliper
profiles how the stock actually moves before you sell premium against it:

- **00 Data integrity** — runs *first*. Detects splits/bonuses and back-adjusts
  them, repairs inconsistent OHLC rows, collapses duplicate dates, infers the
  date format (DD/MM vs MM/DD), and flags anything suspect. This is the part
  that keeps the numbers honest.
- **01 Snapshot** — return, CAGR, period high/low, drawdown-from-high, realised
  annualised vol, typical daily move.
- **02 Strike survival** — the signature panel. For any strike distance and
  holding window, the empirical odds a short call/put touched, ended ITM, or
  expired worthless — plus a full breach table across distances.
- **03 Volatility & expected move** — vol regime vs. its own history, 1-day /
  1-week / 1-month expected moves, ATR, a volatility cone and rolling-vol chart.
- **04 Monthly behaviour**, **05 Daily moves & tails**, **06 Range-bound vs
  trending**, **07 Seasonality**, **08 Drawdowns**.

## Why the integrity layer matters

Indian large-caps have frequent corporate actions (e.g. Reliance's 1:1 bonus in
2024). In an unadjusted file that shows up as a ~−50% single day — a fake return
that can *double or triple* the measured volatility and wreck every downstream
stat. Caliper detects those jumps (any close-to-close move beyond ±28%),
back-adjusts the older prices so the gap doesn't count as a real move, and tells
you it did. Toggle the adjustment off to see the difference for yourself.

## Input format

Needs columns for **date, open, high, low, close** (volume optional). Column
names are auto-detected; if detection fails you get dropdowns to map them by
hand. Export Excel files as CSV first (keeps the tool dependency-free).
