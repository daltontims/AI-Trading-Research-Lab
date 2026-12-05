"""Rule templates for the discovery engine (Phase 5).

A discovery strategy is assembled from three building blocks:

    entry condition (1 parameter x)  +  trend filter (fixed per hypothesis)  +  exit rule (1 parameter y)

so every generated hypothesis has at most two tunable parameters (protocol §6 allows four).
All conditions use completed bars only; the engine fills at the next bar's open, and every
generated strategy is checked for look-ahead by the evaluation pipeline.

Long-only by design: the $5,000 account trades ETFs and spot crypto without leverage or shorting.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from lab.engine.strategy import ContextStrategy, asof_daily
from lab.features import calendar as cal
from lab.features import indicators as ind


# ----------------------------------------------------------------------- entry conditions
def _streak_down(c: np.ndarray) -> np.ndarray:
    """Number of consecutive closes below the previous close, ending at each bar."""
    out = np.zeros(len(c))
    for t in range(1, len(c)):
        out[t] = out[t - 1] + 1 if c[t] < c[t - 1] else 0
    return out


def _ibs(df) -> np.ndarray:
    h, lo, c = (df[k].to_numpy() for k in ("high", "low", "close"))
    rng = h - lo
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(rng > 0, (c - lo) / rng, 0.5)


def entry_signal(kind: str, df, x: float, ctx: dict | None = None) -> np.ndarray:
    """ctx: daily context series (e.g. {"IDX_VIX": bars}) for entries that need them."""
    c = df["close"].to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        if kind == "vix_spike":                      # VIX jumps x times above its prior 10-day average
            vix = asof_daily(df["ts"], ctx["IDX_VIX"])
            return vix / ind.shift(ind.sma(vix, 10), 1) > x
        if kind == "narrow_range":                   # today's high-low range is the narrowest of x bars
            rng = df["high"].to_numpy() - df["low"].to_numpy()
            return rng <= ind.rolling_min(rng, int(x))
        if kind == "gap_down":                       # opened more than x ATRs below yesterday's close
            h, lo = df["high"].to_numpy(), df["low"].to_numpy()
            a = ind.shift(ind.atr(h, lo, c, 20), 1)
            return (df["open"].to_numpy() - ind.shift(c, 1)) / a < -x
        if kind == "yield_drop":                     # 10-year Treasury yield fell more than x% in 5 days
            y = asof_daily(df["ts"], ctx["IDX_TNX"])
            return y / ind.shift(y, 5) - 1 < -x / 100
        if kind == "dollar_drop":                    # US dollar index fell more than x% in 5 days
            d = asof_daily(df["ts"], ctx["DXY"])
            return d / ind.shift(d, 5) - 1 < -x / 100
        if kind == "month_end":                      # one of the last x sessions of the month
            left = cal.session_position(df["ts"])[1]
            return (left >= 1) & (left <= x)
        if kind == "pre_holiday":                    # one of the last x sessions before a market holiday
            d = cal.sessions_to_holiday(df["ts"])
            return (d >= 1) & (d <= x)
        if kind == "vix_calm":                       # VIX below x times its prior 50-day average
            vix = asof_daily(df["ts"], ctx["IDX_VIX"])
            return vix / ind.shift(ind.sma(vix, 50), 1) < x
        if kind == "yield_rise":                     # 10-year Treasury yield rose more than x% in 5 days
            y = asof_daily(df["ts"], ctx["IDX_TNX"])
            return y / ind.shift(y, 5) - 1 > x / 100
        if kind == "vix_backwardation":              # short-term fear above 3-month fear (VIX / VIX3M > x)
            return asof_daily(df["ts"], ctx["IDX_VIX"]) / asof_daily(df["ts"], ctx["IDX_VIX3M"]) > x
        if kind == "rsi2_low":                       # short-term oversold
            return ind.rsi(c, 2) < x
        if kind == "n_day_low":                      # lowest close of the last x bars
            return c <= ind.rolling_min(c, int(x))
        if kind == "down_streak":                    # x or more consecutive down closes
            return _streak_down(c) >= x
        if kind == "drop_z":                         # one-bar drop beyond x standard deviations
            r = ind.log_returns(c)
            return r / ind.shift(ind.rolling_std(r, 60), 1) < -x
        if kind == "ibs_low":                        # close near the bar's low
            return _ibs(df) < x
        if kind == "n_day_high":                     # breakout: highest close of the last x bars
            return c >= ind.rolling_max(c, int(x))
        if kind == "ma_cross_up":                    # close crosses above its x-bar average
            return ind.cross_above(c, ind.sma(c, int(x)))
    raise ValueError(f"unknown entry {kind}")


def trend_filter(kind: str, df) -> np.ndarray:
    c = df["close"].to_numpy()
    if kind == "none":
        return np.ones(len(c), dtype=bool)
    ma = ind.sma(c, 200)
    with np.errstate(invalid="ignore"):
        if kind == "up":
            return c > ma
        if kind == "down":
            return c < ma
    raise ValueError(f"unknown filter {kind}")


def exit_signal(kind: str, df, y: float, entry: np.ndarray) -> np.ndarray:
    c = df["close"].to_numpy()
    with np.errstate(invalid="ignore"):
        if kind == "hold_bars":                      # y bars after the most recent entry trigger
            idx = np.where(entry, np.arange(len(c)), -1)
            last = np.maximum.accumulate(idx)
            return (last >= 0) & (np.arange(len(c)) - last >= y)
        if kind == "close_above_ma":                 # mean reverted: close back above its y-bar average
            return c > ind.sma(c, int(y))
        if kind == "rsi2_high":
            return ind.rsi(c, 2) > y
        if kind == "close_below_ma":                 # trend over: close below its y-bar average
            return c < ind.sma(c, int(y))
        if kind == "n_day_low_exit":                 # trailing channel: lowest close of y bars
            return c <= ind.rolling_min(c, int(y))
    raise ValueError(f"unknown exit {kind}")


# ----------------------------------------------------------------------- catalogue
@dataclass(frozen=True)
class EntryKind:
    name: str
    grid: tuple
    style: str
    exits: tuple          # exit kinds that make sense for this entry
    describe: str
    context: tuple = ()   # daily context series the entry reads (VIX ...)


@dataclass(frozen=True)
class ExitKind:
    name: str
    grid: tuple
    describe: str


ENTRIES = {
    "rsi2_low": EntryKind("rsi2_low", (5.0, 10.0, 20.0), "mean_reversion", ("hold_bars", "close_above_ma"),
                          "2-bar RSI below x (short-term oversold)"),
    "n_day_low": EntryKind("n_day_low", (5, 10, 20), "mean_reversion", ("hold_bars", "close_above_ma"),
                           "close is the lowest of the last x bars"),
    "down_streak": EntryKind("down_streak", (2, 3, 4), "mean_reversion", ("hold_bars", "close_above_ma"),
                             "x or more consecutive down closes"),
    "drop_z": EntryKind("drop_z", (1.5, 2.0, 2.5), "mean_reversion", ("hold_bars", "close_above_ma"),
                        "one-bar drop larger than x standard deviations (60-bar volatility)"),
    "ibs_low": EntryKind("ibs_low", (0.1, 0.2, 0.3), "mean_reversion", ("hold_bars", "close_above_ma"),
                         "close in the bottom x of the bar's high-low range"),
    "n_day_high": EntryKind("n_day_high", (20, 55, 120), "trend", ("close_below_ma", "n_day_low_exit"),
                            "close is the highest of the last x bars (breakout)"),
    "ma_cross_up": EntryKind("ma_cross_up", (20, 50, 100), "trend", ("close_below_ma", "n_day_low_exit"),
                             "close crosses above its x-bar average"),
    # Batch D5-03 onward (US equity ETFs, daily): fear-index entries.
    "vix_spike": EntryKind("vix_spike", (1.15, 1.3, 1.5), "mean_reversion", ("hold_bars", "close_above_ma"),
                           "the VIX jumps x times above its prior 10-day average", ("IDX_VIX",)),
    "vix_backwardation": EntryKind("vix_backwardation", (1.0, 1.05, 1.1), "mean_reversion",
                                   ("hold_bars", "close_above_ma"),
                                   "the VIX is above x times the 3-month VIX (acute fear)", ("IDX_VIX", "IDX_VIX3M")),
}

# Batch D5-04 onward: volatility-pattern and cross-asset (rates, dollar) entries.
ENTRIES.update({
    "narrow_range": EntryKind("narrow_range", (4, 7, 10), "volatility", ("hold_bars", "close_above_ma"),
                              "today's high-low range is the narrowest of the last x bars"),
    "gap_down": EntryKind("gap_down", (0.5, 1.0, 1.5), "mean_reversion", ("hold_bars", "close_above_ma"),
                          "the bar opened more than x ATRs below the previous close"),
    "yield_drop": EntryKind("yield_drop", (3.0, 5.0, 8.0), "macro", ("hold_bars", "close_above_ma"),
                            "the 10-year Treasury yield fell more than x% over 5 days", ("IDX_TNX",)),
    "dollar_drop": EntryKind("dollar_drop", (1.0, 1.5, 2.0), "macro", ("hold_bars", "close_above_ma"),
                             "the US dollar index fell more than x% over 5 days", ("DXY",)),
})
VOL_MACRO_ENTRIES = ("narrow_range", "gap_down", "yield_drop", "dollar_drop")

# Batch D5-05 onward: calendar (scheduled, known in advance) and regime entries.
ENTRIES.update({
    "month_end": EntryKind("month_end", (1, 2, 3), "calendar", ("hold_bars",),
                           "it is one of the last x trading days of the month"),
    "pre_holiday": EntryKind("pre_holiday", (1, 2, 3), "calendar", ("hold_bars",),
                             "it is one of the last x trading days before a market holiday"),
    "vix_calm": EntryKind("vix_calm", (0.8, 0.85, 0.9), "trend", ("close_below_ma", "n_day_low_exit"),
                          "the VIX is below x times its prior 50-day average (fear fading)", ("IDX_VIX",)),
    "yield_rise": EntryKind("yield_rise", (3.0, 5.0, 8.0), "macro", ("hold_bars", "close_above_ma"),
                            "the 10-year Treasury yield rose more than x% over 5 days", ("IDX_TNX",)),
})
CALENDAR_REGIME_ENTRIES = ("month_end", "pre_holiday", "vix_calm", "yield_rise")

# The entries of the first batches (D5-01, D5-02); later batches choose their own.
CORE_ENTRIES = ("rsi2_low", "n_day_low", "down_streak", "drop_z", "ibs_low", "n_day_high", "ma_cross_up")
VIX_ENTRIES = ("vix_spike", "vix_backwardation")

EXITS = {
    "hold_bars": ExitKind("hold_bars", (3, 5, 10), "exit y bars after the last entry trigger"),
    "close_above_ma": ExitKind("close_above_ma", (5, 10), "exit when the close is back above its y-bar average"),
    "close_below_ma": ExitKind("close_below_ma", (20, 50), "exit when the close falls below its y-bar average"),
    "n_day_low_exit": ExitKind("n_day_low_exit", (10, 20), "exit at the lowest close of the last y bars"),
}

FILTERS = {"none": "no trend filter", "up": "only above the 200-bar average",
           "down": "only below the 200-bar average"}

# Event-study horizon (bars) used to screen each entry family before any backtest.
HORIZON = {"mean_reversion": 5, "trend": 20, "volatility": 5, "macro": 5, "calendar": 5}

_CLASSES: dict[tuple, type] = {}


class RuleStrategy(ContextStrategy):
    """Base of generated rule strategies. Their code is this module, so the version hash covers it."""

    @property
    def code_hash(self) -> str:
        import hashlib
        import inspect
        import sys
        src = inspect.getsource(sys.modules[__name__]) + self.name
        return hashlib.sha256(src.encode()).hexdigest()[:12]


def rule_strategy(entry: str, filt: str, exit_: str) -> type:
    """A Strategy class for one (entry, filter, exit) combination, with parameters x and y."""
    key = (entry, filt, exit_)
    if key in _CLASSES:
        return _CLASSES[key]
    e, x = ENTRIES[entry], EXITS[exit_]

    def signals(self, df, symbol):
        en = entry_signal(entry, df, self.params["x"], getattr(self, "context", None)) & trend_filter(filt, df)
        en = np.nan_to_num(en.astype(float), nan=0.0).astype(bool)
        ex = exit_signal(exit_, df, self.params["y"], en)
        return {"entry_long": en, "exit_long": np.nan_to_num(ex.astype(float), nan=0.0).astype(bool)}

    cls = type(f"Rule_{entry}_{filt}_{exit_}", (RuleStrategy,), {
        "name": f"rule:{entry}:{filt}:{exit_}", "version": "1", "style": e.style,
        "default_params": {"x": e.grid[1], "y": x.grid[0]}, "signals": signals, "context_symbols": e.context,
        "__doc__": f"Long when {e.describe} ({FILTERS[filt]}); {x.describe}.",
        "__module__": __name__})
    _CLASSES[key] = cls
    return cls


def strategy_from_name(name: str) -> type:
    """Inverse of rule_strategy(...).name, used by the paper runner and reports."""
    _, entry, filt, exit_ = name.split(":")
    return rule_strategy(entry, filt, exit_)
