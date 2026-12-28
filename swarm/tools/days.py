"""Days: the many ways to write one day, and which number is the month if two of them could be.

    take_apart(text)            the parts of each date in a column of different values, whatever is around them, or None if most of it is something else
    order_of(parts)             "day first", "month first" or "year first", and whether that is sure. Nobody can tell with nothing but 01/02/2026
    put_together(parts, order)  the days. What cannot be a day, such as 31/02/2026, stays empty
    with_year(text, clock)      5-Jan as 2026-01-05, or None if there is a year already
"""
import re

import numpy as np
import pandas as pd

FIRST, LAST = 1950, 2090                        # years. What is written as 01/01/1900 or 31/12/9999 means that there is no date
MOST = .98                                      # share of the values that must fit
TASTE = 500                                     # values that are tried first
SPACES = r"[\u00a0\u2007\u202f\s]+"
WEEKDAY = r"(?:mon|tue|tues|wed|wednes|thu|thur|thurs|fri|sat|satur|sun)(?:day)?"
BEFORE = rf"^(?:{WEEKDAY}\.?,?|w/?[ec]:?|week (?:ending|commencing|starting|beginning|of):?) +(?=\w)|^['\"]"                   # Mon 05 Jan 2026, or WE 05/01/2026
AFTER = rf",? *\(?{WEEKDAY}\)?\.?$|['\"]$"
CLOCK = r"(?<=\d)(?:T| *,? +)\d{1,2}[:.]\d{2}(?:[:.]\d{2})?(?:[.,]\d+)?(?: ?[ap]\.? ?m\b\.?)?(?: ?(?:Z|UTC|GMT|[+-]\d\d:?\d\d))?$"       # the time of day
NIGHT = r"T(\d\d):00(?::00(?:\.0+)?)?Z$"
NAMES = {m: k for k, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
NAME = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
S, TH = r" ?[-/. ] ?", r"(?:st|nd|rd|th)?"
WAYS = {                                        # what the three parts are: y, m, d and n for a name of a month. With a, b and c it is not known yet
    "ymd": rf"(\d{{4}}){S}(\d{{1,2}}){S}(\d{{1,2}})",
    "aby": rf"(\d{{1,2}}){S}(\d{{1,2}}){S}(\d{{4}})",
    "abc": rf"(\d{{1,2}}){S}(\d{{1,2}}){S}'?(\d\d)",
    "ymd together": r"([12]\d{3})(0\d|1[0-2])([0-3]\d)(?:\.0+|[T ]?\d{4}(?:\d\d)?(?:\.\d+)?)?",
    "aby together": r"([0-3]?\d)([0-3]\d)((?:19|20)\d\d)(?:\.0+)?",
    "dny": rf"(\d{{1,2}}){TH}[-/., ]*(?:of )?{NAME}[-/., ]*'?(\d{{4}}|\d\d)",
    "ndy": rf"{NAME}[-/. ]*(\d{{1,2}}){TH}(?:, *|[-/. ]+)'?(\d{{4}}|\d\d)",
    "ynd": rf"(\d{{4}})[-/., ]*{NAME}[-/. ]*(\d{{1,2}}){TH}",
}
NAMED = r"date|day|week|when|time|due|eta|etd|(ed|from|until|start|end)$"                   # what a column with dates is called, and what one with codes
CODED = r"(?<![a-z])(code|sku|id|item|article|material|no|nr|number|batch|lot|serial|ref)(?![a-z])"
SHORT = {"dn": rf"(\d{{1,2}}){TH}[-/. ]*{NAME}", "nd": rf"{NAME}[-/. ]*(\d{{1,2}}){TH}", "dm": r"(\d{1,2})[-/.](\d{1,2})"}          # without a year
YEAR, HOLE = 366, 30                            # days in a year with a 29th of February, and days without a date that show where such a list begins
ORDERS = {"day first": "dmy", "month first": "mdy", "year first": "ymd"}


def bare(text):
    """Dates without the time, the day of the week, and signs around them."""
    text = text.str.replace(SPACES, " ", regex=True).str.strip().str.replace(BEFORE, "", regex=True, flags=re.I).str.replace(AFTER, "", regex=True, flags=re.I)
    return text.str.replace(CLOCK, "", regex=True, flags=re.I)


def century(year, short):
    """26 is 2026, and 87 is 1987."""
    return year.where(~short, year + np.where(year < 70, 2000, 1900))


def without_time(value):
    if len(value) in (12, 14) and value.isdigit():                      # 20260105143000
        return value[:8]
    day, _, time = value.partition("T" if value[10:11] == "T" else " ")
    return day if len(day) >= 6 and day[0].isdigit() and time[:1].isdigit() else value


def take_apart(text, share=MOST, name="", some=TASTE):
    """A table with the way that each value is written in, and its parts x, y and z as numbers. None if less than this share is written as a date. `name` is that of the column."""
    if not len(text) or len(text) > some and take_apart(text.iloc[np.linspace(0, len(text) - 1, some).astype(int)], min(.5, share), name) is None:
        return None
    if re.search(NAMED, str(name), re.I) and text.str.fullmatch(r"\d{6}").all() and not text.str.fullmatch(r"(19|20)\d\d(0[1-9]|[1-4]\d|5[0-3])").all():
        text = text.str.replace(r"(..)(..)(..)", r"\1-\2-\3", regex=True)             # 260105 or 050126. In a column with another name it is a number
    if len(text) > 10 * some:                                           # so many must have a time too, and without it only a few are left
        place, few = pd.factorize(np.array([without_time(v) for v in text], object))
        if len(few) < len(text) / 2:
            parts = take_apart(pd.Series(few), share, name)
            return None if parts is None else parts.iloc[place].set_axis(text.index)
    left, out = bare(text), pd.DataFrame(dict(way="", x=np.nan, y=np.nan, z=np.nan), text.index)
    for way, pattern in WAYS.items():
        found = left.str.extract(rf"^(?:{pattern})$", flags=re.I) if len(left) else left.to_frame(0)
        found = found[found[0].notna()]
        if len(found):
            left = left.drop(found.index)
            parts = [v.str[:3].str.lower().map(NAMES) if letter == "n" else century(pd.to_numeric(v), v.str.len() == 2) if letter == "y" else pd.to_numeric(v) for letter, (_, v) in zip(way, found.items())]
            out.loc[found.index, ["x", "y", "z"]] = np.column_stack(parts).astype(float)
            out.loc[found.index, "way"] = way
    codes = out.way == "aby together"                                   # 10012001 to 10012050 are codes. In dates the day changes more often than the year
    if codes.any() and len(out[codes].drop_duplicates(["x", "y"])) < out.z[codes].nunique():
        out.loc[codes, "way"] = ""
    short = out[out.way == "abc"]                                       # 04-11-02 is a place in a warehouse. As a date, all of them would be from before 2013
    if len(short) and short.z.max() <= 12 and short.z.nunique() > 1 and short.x.nunique() > 3 or re.search(CODED, str(name).replace("_", " "), re.I) and out.way.str.endswith("together").any():
        return None
    if (out.way != "").mean() < share:
        return None
    night = text.str.extract(NIGHT)[0]                                  # the middle of the night here is 11:00 or 12:00 of the day before in Greenwich
    out["more"] = int(night.notna().all() and night.nunique() <= 2 and night.min() >= "11")
    return out


def put_together(parts, order="day first"):
    """The day of each value. NaT for what is no day, and for a year that nobody can mean."""
    out = pd.DataFrame(np.nan, parts.index, ["y", "m", "d"])
    for way in set(parts.way) - {""}:
        letters = way[:3].replace("n", "m") if way[0] != "a" else ORDERS[order] if way == "abc" or order != "year first" else ORDERS["day first"]
        mine = parts.way == way
        out.loc[mine, list(letters)] = parts.loc[mine, ["x", "y", "z"]].to_numpy()
    out["y"] = century(out.y, parts.way == "abc")
    out = out[out.y.between(FIRST, LAST) & out.m.between(1, 12) & out.d.between(1, 31)].rename(columns=dict(y="year", m="month", d="day"))
    return (pd.to_datetime(out, errors="coerce") + pd.to_timedelta(parts.more[out.index], unit="D")).reindex(parts.index).astype("datetime64[ns]")


def with_year(text, clock, order="day first", sure=True):
    """Days without a year as text with one: all of them within a year, and that year as close to today as it gets. None if they are something else.

    Empty if there is no hole of a month in the year, because then nobody can tell where it begins. If it is not `sure` that they are dates, 5/1 only counts as one if the steps are even.
    """
    if len(text) > 3 * YEAR:                                            # so many different ones have a year, or are something else
        return None
    left = bare(text)
    for way, pattern in SHORT.items():
        found = left.str.extract(rf"^(?:{pattern})$", flags=re.I)
        if found[0].notna().mean() < MOST:
            continue
        a, b = (found[k].str[:3].str.lower().map(NAMES) if letter == "n" else pd.to_numeric(found[k]) for k, letter in enumerate(way))
        day, month = (b, a) if way == "nd" or way == "dm" and order != "day first" else (a, b)
        if way == "dm" and (day.max() > 31 or month.max() > 12):
            day, month = month, day
        if day.nunique() <= month.nunique() and not (day == 1).all() or day.nunique() + month.nunique() < 4:              # Jan 26 to Dec 26 are months
            return None
        days = pd.to_datetime(pd.DataFrame(dict(year=2024, month=month, day=day)).dropna(), errors="coerce").reindex(text.index)
        seen = np.sort(days.dropna().dt.dayofyear.unique())
        if days.notna().mean() < MOST or len(seen) < 3:
            return None
        holes = np.diff(np.append(seen, seen[0] + YEAR))
        if holes.max() < HOLE:
            return text.iloc[:0]
        begin = seen[(holes.argmax() + 1) % len(seen)]
        later = (days.dt.dayofyear < begin).astype(int)
        there = [pd.to_datetime(pd.DataFrame(dict(year=year + later, month=month, day=day)).dropna(), errors="coerce").reindex(text.index) for year in range(clock.year - 2, clock.year + 2)]
        best = min(there, key=lambda d: 0 if d.min() <= clock <= d.max() else min(abs(d.min() - clock), abs(d.max() - clock)) / pd.Timedelta(days=1))
        return best.dt.strftime("%Y-%m-%d").where(best.notna(), text) if sure or way != "dm" or uneven(best) < .5 else None
    return None


def uneven(days):
    """How much the steps between the days differ. 0 if there is a day a week, or a day a month."""
    days = np.sort(days.dropna().unique())
    if len(days) and (pd.DatetimeIndex(days).day == 1).all():
        return 0.
    gaps = np.diff(days) / np.timedelta64(1, "D")
    return gaps.std() / gaps.mean() if len(gaps) > 1 else 0.


def order_of(parts):
    """Which part is the day, and is that sure? The order that makes real days of the most values. If they all do, the one that is much steadier, and otherwise the day first."""
    open_ = parts[parts.way.isin(["aby", "aby together", "abc"])]
    days = {order: put_together(open_, order) for order in ORDERS}
    if len(open_) and (open_.way == "abc").all():                       # 26-01-05: read in the wrong way, the days of the month become years
        span = {order: (x.max() - x.min()).days + 30 if x.notna().mean() >= .8 else np.inf for order, x in days.items()}
        if 3 * span["year first"] < min(span["day first"], span["month first"]):
            return "year first", True
    day, month = days["day first"], days["month first"]
    if day.notna().sum() != month.notna().sum():
        return ("day first" if day.notna().sum() > month.notna().sum() else "month first"), True
    a, b = uneven(day), uneven(month)
    return ("month first" if b < .2 and a > 1 else "day first"), min(a, b) < .2 and max(a, b) > 1
