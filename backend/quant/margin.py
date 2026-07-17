"""Approximate margin for a short option position on NSE.

STATED APPROXIMATION (also labeled in the UI): real margin is SPAN — a
portfolio risk simulation run by the exchange — plus an exposure margin.
We approximate the standard structure for a single short put:

    margin_per_share = max(20% of spot - OTM amount, 10% of strike) + premium

- "20% of spot minus OTM amount" mirrors how SPAN charges less as the strike
  moves further from spot.
- The "10% of strike" floor mirrors the exchange minimum charge.
- The premium received is blocked alongside (Zerodha blocks it on entry and
  credits it against the position).

Constants live here so the formula can be tuned in one place against
Zerodha's margin calculator (https://zerodha.com/margin-calculator/SPAN/).
"""

SPAN_RATE = 0.20
FLOOR_RATE = 0.10


def short_put_margin(spot: float, strike: float, premium: float, lot_size: int) -> float:
    otm_amount = max(spot - strike, 0.0)
    per_share = max(SPAN_RATE * spot - otm_amount, FLOOR_RATE * strike) + premium
    return per_share * lot_size
