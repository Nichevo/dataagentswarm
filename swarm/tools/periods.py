"""Periods: months, weeks and quarters, in the many ways that planning systems and Excel write them.

    read_periods(text)          2026-W05, W05 2026, 05.2026, 202605, 2026005, Jan-26, January 2026 or Q1 2026 as the first day of each. None if it is something else
    in_heading("Sales 01.2026") ("01.2026", "Sales"), or None if there is no date in it
    from_parts(years, parts)    a column with years and one with months or weeks as dates
"""
import re

import numpy as np
import pandas as pd

MOST = .98                                      # share of the values that must fit
YEAR, MONTHS = r"((?:19|20)\d\d)", ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
NAME = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
WORD = r"(?:calendar week|week|wk|cw|kw|w|month|period|per|p|m|quarter|qtr|q)"
SIGN = r"[ ._/'’-]*"
PART = rf"{NAME}|{WORD}{SIGN}\d{{1,2}}"      # a month or a week without its year
FORMS = {                                       # what comes first, and what is between the brackets
    "year number": re.compile(rf"{YEAR}{SIGN}({WORD}?)\.?{SIGN}(\d{{1,3}})", re.I),
    "number year": re.compile(rf"({WORD}?)\.?{SIGN}(\d{{1,2}})[ ._/'’,-]+{YEAR}", re.I),
    "year name": re.compile(rf"{YEAR}{SIGN}{NAME}", re.I),
    "name year": re.compile(rf"{NAME}{SIGN}(?:{YEAR}|(\d\d))", re.I),
}
DAYS = r"(?:(?:19|20)\d\d[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/. ](?:\d{1,2}|[A-Za-z]{3,9})[-/. ](?:(?:19|20)\d\d|\d\d)|(?:19|20)\d{6}|[0-3]\d[01]\d(?:19|20)\d\d)(?:[T ]\d{1,2}:\d{2}(?::\d{2})?)?"
IN_HEADING = re.compile(rf"(?<![A-Za-z0-9])(?:{DAYS}|{YEAR}{SIGN}{NAME}|{NAME}{SIGN}(?:{YEAR}|\d\d)|{YEAR}{SIGN}{WORD}?\.?{SIGN}\d{{1,3}}|{WORD}?\.?{SIGN}\d{{1,2}}[ ._/-]+{YEAR})(?![A-Za-z0-9])", re.I)


def first_days(year, number, kind):
    """The first day of each month, week, quarter or day of the year."""
    year, number = pd.Series(year).astype(float), pd.Series(number, index=pd.Series(year).index).astype(float)
    whole = lambda x: x.fillna(0).astype(int).astype(str)
    if kind == "week":
        return pd.to_datetime(whole(year) + "-W" + number.fillna(0).astype(int).map("{:02d}".format) + "-1", format="%G-W%V-%u", errors="coerce")
    if kind == "day":
        return pd.to_datetime(whole(year) + number.fillna(0).astype(int).map("{:03d}".format), format="%Y%j", errors="coerce")
    month = 3 * number - 2 if kind == "quarter" else number
    return pd.to_datetime(whole(year) + "-" + month.fillna(0).astype(int).map("{:02d}".format), format="%Y-%m", errors="coerce")


def month_of(names):
    return names.str[:3].str.lower().map({m: k for k, m in enumerate(MONTHS, 1)})


def kind_of(words, number, short):
    """Are these the numbers of months, weeks, quarters or days? The word next to them says so, and otherwise how far they go. None if they are nothing of the kind."""
    word, top = next((w[:1] for w in words.dropna().str.lower() if w), ""), number.max()
    if word in ("w", "c", "k") and top <= 53:
        return "week"
    if word == "q" and top <= 4:
        return "quarter"
    if number.min() < 1:
        return None
    return "month" if top <= 12 else "week" if top <= 53 else "day" if top <= 366 and not short else None


def in_a_row(dates, kind):
    """Do they follow each other without holes, over more than a year? Then 2026001 is a period, and no number of an item."""
    dates = np.sort(dates.dropna().unique())
    if len(dates) < 8 or pd.Timestamp(dates[0]).year == pd.Timestamp(dates[-1]).year:
        return False
    usual = dict(month=31, week=7, quarter=92, day=1)[kind]
    return float(np.mean(np.diff(dates) <= np.timedelta64(usual, "D"))) >= .95


def like_periods(few):
    """Do these values look like periods? A quick look at some of them saves reading them all."""
    few = few.astype(str).str.strip()
    return any(few.str.fullmatch(pattern.pattern, flags=re.I).mean() >= .5 for pattern in FORMS.values())


def read_periods(text):
    """The first day of each period in a column of different values, or None if they are something else."""
    text = text.astype(str).str.strip()
    for form, pattern in FORMS.items():
        parts = text.str.extract("^" + pattern.pattern + "$", flags=re.I)
        fits = parts[0].notna() if "number" not in form else parts[2].notna()
        if not len(text) or fits.mean() < MOST:
            continue
        if form.endswith("name") or form.startswith("name"):
            year, name = (parts[0], parts[1]) if form == "year name" else (parts[1].fillna("20" + parts[2]), parts[0])
            return first_days(year, month_of(name), "month").set_axis(text.index)
        year, word, number = (parts[0], parts[1], parts[2]) if form == "year number" else (parts[2], parts[0], parts[1])
        odd = text.str.fullmatch(r"\d+") & text.str.len().ne(6)             # 2026001 or 20261 could be the number of an item just as well
        kind = kind_of(word, number.astype(float), not odd.any())
        if kind is None:
            return None
        found = first_days(year, number, kind).set_axis(text.index)
        return found if found.notna().mean() >= MOST and (not odd.any() or in_a_row(found, kind)) else None
    return None


def year_begins(setting):
    """When the year that is called 2026 begins, as (month, years later than 2026), from a setting such as “July” or “FY2026 = July 2025”. A year that begins in July or later is named
    after the year in which it ends, unless the setting says otherwise. None if the setting says nothing that can be used."""
    found = re.search(rf"(?:(\d{{4}}|\d\d)\D+?)??{NAME}\D*((?:19|20)\d\d)?\s*$", setting.strip(), re.I)
    if not setting.strip():
        return 1, 0
    if not found:
        return None
    called, month, year = found[1], MONTHS.index(found[2][:3].lower()) + 1, found[3]
    if called and year:
        return month, int(year) - int(called if len(called) == 4 else "20" + called)
    return month, -1 if month >= 7 else 0


def fiscal(text, begins):
    """The first day of periods of a financial year, such as FY2026 P03, P3 FY26 or FY2025/26 Q2, or None if the values are something else. With 13 periods in a year, each has four weeks."""
    text, word, sign = text.astype(str).str.strip(), r"(p|per|period|m|month|q|qtr|quarter|w|wk|week)\.?", r"[ ._/,-]*"
    year = rf"(?:fy|f\.y\.|fiscal year|financial year){sign}(?:(?:19|20)?\d\d{sign})??((?:19|20)\d\d|\d\d)"
    parts = text.str.extract(rf"^{year}{sign}{word}{sign}(\d{{1,2}})$", flags=re.I)
    if parts[0].isna().all():
        parts = text.str.extract(rf"^{word}{sign}(\d{{1,2}}){sign}{year}$", flags=re.I)[[2, 0, 1]].set_axis([0, 1, 2], axis=1)
    if not len(text) or parts[0].notna().mean() < MOST:
        return None
    kind, number = parts[1].dropna().str[:1].str.lower().iloc[0], parts[2].astype(float)
    start = pd.to_datetime((parts[0].where(parts[0].str.len() == 4, "20" + parts[0]).astype(float) + begins[1]).fillna(0).astype(int).astype(str) + f"-{begins[0]:02d}-01", errors="coerce")
    if kind == "w" or kind in "pm" and number.max() == 13:
        return (start + pd.to_timedelta((7 if kind == "w" else 28) * (number - 1), unit="D")).where(number.between(1, 53 if kind == "w" else 13))
    months = ((3 if kind == "q" else 1) * (number - 1)).where(number.between(1, 4 if kind == "q" else 12))
    return pd.Series([s + pd.DateOffset(months=int(m)) if pd.notna(m) and pd.notna(s) else pd.NaT for s, m in zip(start, months)], text.index)


def in_heading(heading):
    """The date in a heading, and what else it says. The longest one counts."""
    found = max(IN_HEADING.finditer(str(heading)), key=lambda m: len(m[0]), default=None)
    if found is None:
        return None
    rest = re.sub(r"\s+", " ", (str(heading)[:found.start()] + " " + str(heading)[found.end():])).strip(" -_/.,:()[]|")
    return found[0].strip(" -_/.,'’"), rest


def from_parts(years, parts):
    """Years in one column and months, weeks or quarters in another as dates, or None. Months can have names, and weeks a W in front."""
    year, text = pd.to_numeric(years, errors="coerce"), parts.astype(str).str.strip()
    names = month_of(text.str.extract(f"^{NAME}$", flags=re.I)[0])
    if names.notna().mean() >= MOST:
        return first_days(year, names, "month")
    found = text.str.extract(rf"^({WORD}?)\.?{SIGN}(\d{{1,3}})(?:\.0)?$", flags=re.I)
    if found[1].notna().mean() < MOST:
        return None
    kind = kind_of(found[0], found[1].astype(float), True)
    return None if kind is None else first_days(year, found[1], kind)
