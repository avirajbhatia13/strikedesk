"""Monthly expiry calendar.

NSE monthly F&O contracts expire on the last Thursday of the month. Exchange
holidays shift the real expiry to the previous trading day — the engine
handles that by snapping each expiry to the last available trading day in
the price series on or before the theoretical date.
"""

import calendar
from datetime import date, timedelta


def last_thursday(year: int, month: int) -> date:
    last_day = date(year, month, calendar.monthrange(year, month)[1])
    return last_day - timedelta(days=(last_day.weekday() - 3) % 7)  # Thursday == 3


def monthly_expiries(start: date, end: date) -> list[date]:
    out = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        expiry = last_thursday(year, month)
        if start <= expiry <= end:
            out.append(expiry)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out
