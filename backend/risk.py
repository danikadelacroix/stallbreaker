"""Shortage risk for a store that lends a part, from real demand history.

Each part in the demo is tied to one series from the Monash Car Parts dataset: 51 months of
real monthly sales of one car part. A store that lends a part is not short for a month: a
replacement is ordered for it the same day and is back on its shelf within one working day.
So the risk is the lending store's own, and it covers that one day only:

    risk = chance that, before the replacement lands, the lending store is asked for more
           units than it has left

For each past month, the units sold are spread evenly over the month's working days, which
gives the chance that more than `left` of them fall on one given day. The risk is the average
of that chance over all 51 months. This is an empirical frequency, not a forecast model.
"""
import functools
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSF = os.path.join(ROOT, "data", "car_parts_dataset_without_missing_values.tsf")
from math import comb

RISK_LIMIT = 0.10  # a lending store above this is marked risky
WORKING_DAYS = 26  # in a month
RESTOCK_DAYS = 1  # working days until the replacement is on the lending store's shelf


@functools.lru_cache(maxsize=1)
def _all_series():
    out, in_data = {}, False
    for line in open(TSF, encoding="latin-1"):
        line = line.strip()
        if line.lower() == "@data":
            in_data = True
            continue
        if in_data and line:
            name, _start, vals = line.split(":")
            out[name] = tuple(float(v) for v in vals.split(","))
    return out


def history(series_id):
    return _all_series().get(series_id, ())


def _more_than(left, units, p):
    """Chance that more than `left` of `units` fall in the restock window, each with chance p."""
    return 1 - sum(comb(units, k) * p ** k * (1 - p) ** (units - k) for k in range(min(left, units) + 1))


def shortage_risk(series_id, left_after_lending):
    """Returns (risk between 0 and 1, average units sold a month, months of history).
    The risk is None when the part has no demand history."""
    months = history(series_id)
    if not months:
        return None, 0, 0  # no history: the risk is unknown, which is not the same as safe
    p = RESTOCK_DAYS / WORKING_DAYS
    risk = sum(_more_than(left_after_lending, int(round(d)), p) for d in months) / len(months)
    return risk, sum(months) / len(months), len(months)
