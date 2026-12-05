"""Trading-calendar features. Exchange calendars are published in advance, so using them is not
look-ahead (unlike inferring the last trading day from whether the next bar exists)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import polars as pl


CALENDAR_START = "1990-01-02"


@lru_cache(maxsize=4)
def _sessions(calendar: str) -> np.ndarray:
    import exchange_calendars as xcals
    # Fixed start: the library default is "20 years before today", which silently drops older
    # history and moves every day (found 2026-12-05, D-030).
    cal = xcals.get_calendar(calendar, start=CALENDAR_START)
    return np.array([d.date() for d in cal.sessions], dtype="datetime64[D]")


def session_position(ts: pl.Series, calendar: str = "XNYS") -> tuple[np.ndarray, np.ndarray]:
    """For each date: (trading-day number within its month, 1 = first; trading days remaining
    in the month including this one, 1 = last), from the official exchange calendar."""
    sess = _sessions(calendar)
    months = sess.astype("datetime64[M]")
    first = np.ones(len(sess), dtype=np.int64)
    last = np.ones(len(sess), dtype=np.int64)
    for i in range(1, len(sess)):
        first[i] = first[i - 1] + 1 if months[i] == months[i - 1] else 1
    for i in range(len(sess) - 2, -1, -1):
        last[i] = last[i + 1] + 1 if months[i] == months[i + 1] else 1
    days = ts.dt.date().to_numpy().astype("datetime64[D]")
    idx = np.searchsorted(sess, days)
    idx = np.clip(idx, 0, len(sess) - 1)
    ok = sess[idx] == days
    return np.where(ok, first[idx], -1), np.where(ok, last[idx], -1)


def is_last_session_of_month(ts: pl.Series, calendar: str = "XNYS") -> np.ndarray:
    return session_position(ts, calendar)[1] == 1


@lru_cache(maxsize=4)
def _holidays(calendar: str) -> np.ndarray:
    """Weekday market holidays announced in advance. Unscheduled closures (9/11, storms, days of
    mourning) are left out: nobody knew about them beforehand, so a rule must not use them."""
    import exchange_calendars as xcals
    cal = xcals.get_calendar(calendar, start=CALENDAR_START)
    sess = _sessions(calendar)
    days = np.arange(sess[0], sess[-1] + np.timedelta64(1, "D"), dtype="datetime64[D]")
    weekday = ((days.astype("int64") + 3) % 7) < 5          # 1970-01-01 was a Thursday
    adhoc = np.array([d.date() for d in cal.adhoc_holidays], dtype="datetime64[D]")
    closed = days[weekday & ~np.isin(days, sess) & ~np.isin(days, adhoc)]
    return closed


def sessions_to_holiday(ts: pl.Series, calendar: str = "XNYS") -> np.ndarray:
    """For each date: how many sessions remain before the next scheduled weekday holiday
    (1 = the last session before it). -1 for dates that are not sessions."""
    sess = _sessions(calendar)
    hol = _holidays(calendar)
    nxt = np.searchsorted(hol, sess, side="right")            # index of the next holiday
    nxt_hol = np.where(nxt < len(hol), hol[np.minimum(nxt, len(hol) - 1)], np.datetime64("2100-01-01"))
    # sessions strictly before that holiday, counting from this one
    dist = np.searchsorted(sess, nxt_hol, side="left") - np.arange(len(sess))
    days = ts.dt.date().to_numpy().astype("datetime64[D]")
    idx = np.clip(np.searchsorted(sess, days), 0, len(sess) - 1)
    ok = sess[idx] == days
    return np.where(ok, dist[idx], -1)
