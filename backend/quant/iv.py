"""Black-Scholes pricing and implied volatility.

Kite's quote API does not return IV, so we recover it by inverting
Black-Scholes on the option's last traded price. Stated assumptions:
- European exercise (NSE index/stock options are European)
- flat risk-free rate below (~10Y G-sec); 30-DTE OTM put IV is insensitive to it
- no dividends
"""

import math

RISK_FREE_RATE = 0.07


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs_price(spot: float, strike: float, t_years: float, sigma: float,
             option_type: str, r: float = RISK_FREE_RATE) -> float:
    if t_years <= 0 or sigma <= 0:
        intrinsic = (spot - strike) if option_type == "CE" else (strike - spot)
        return max(intrinsic, 0.0)
    d1 = (math.log(spot / strike) + (r + 0.5 * sigma ** 2) * t_years) / (sigma * math.sqrt(t_years))
    d2 = d1 - sigma * math.sqrt(t_years)
    if option_type == "CE":
        return spot * _norm_cdf(d1) - strike * math.exp(-r * t_years) * _norm_cdf(d2)
    return strike * math.exp(-r * t_years) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)


def implied_vol(price: float, spot: float, strike: float, t_years: float,
                option_type: str, r: float = RISK_FREE_RATE) -> float | None:
    """Bisection on sigma over [1%, 300%].

    Bisection over Newton-Raphson deliberately: vega collapses to ~0 on deep
    OTM strikes, which makes Newton divide-by-almost-zero unstable, while
    bisection is guaranteed to converge because BS price is monotonic in sigma.
    Returns None when the price sits outside no-arbitrage bounds — stale or
    illiquid quotes on far strikes do this, and None is more honest than a
    garbage number.
    """
    if t_years <= 0 or price is None or price <= 0:
        return None
    lo, hi = 0.01, 3.0
    if not (bs_price(spot, strike, t_years, lo, option_type, r)
            <= price
            <= bs_price(spot, strike, t_years, hi, option_type, r)):
        return None
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if bs_price(spot, strike, t_years, mid, option_type, r) < price:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2.0, 4)
