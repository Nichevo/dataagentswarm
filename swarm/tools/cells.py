"""Cells: what a column of text holds. Dates, numbers, or labels. A column is judged by nearly all of its values, so a few odd ones do no harm."""
import re

import numpy as np
import pandas as pd

from .periods import like_periods, read_periods

FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%y", "%m/%d/%y", "%d.%m.%y", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %b %y", "%d %B %Y", "%b %d, %Y",
           "%B %d, %Y", "%b %Y", "%b-%y", "%Y-%m", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d")
BEFORE = r"^(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?|w/?[ec]|week (?:ending|commencing|starting|of)):? +(?=\w)"     # Mon 05 Jan 2026, or WE 05/01/2026
CLOCK = r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?( ?[AaPp][Mm]|Z|[+-]\d\d:?\d\d)?$"            # the time of day, after a date
UNITS = r"(?i)\s*\b(pcs?|pces?|ea|each|units?|cs|cases?|ctns?|cartons?|pallets?|kgs?|lbs?|tonnes?|m3|cbm|eur|usd|gbp|aud|nzd|cad)\.?$"          # after a number
EXCEL = pd.Timestamp("1899-12-30")                              # Excel counts days from here
SIGNS = r"[,%$€£¥\s]"                                           # found in and around numbers
NUMBER = r"\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d{1,3})?\s*"
MOST = .98                                                      # share of a column that must fit before it is believed
TASTE = 500                                                     # values that are tried first, to see if a column could hold dates


def different(column):
    """Which value is on each row, as a number, or -1 for none, and the values as text. Codes such as 1001 and labels such as "Red" are both text."""
    if isinstance(column.dtype, pd.CategoricalDtype):
        names = column.cat.categories
        return column.cat.codes.to_numpy(), as_text(names)
    place, names = pd.factorize(column)
    return place, as_text(names)


def as_text(values):
    values = pd.Index(values)
    if pd.api.types.is_float_dtype(values) and (np.asarray(values) % 1 == 0).all():
        values = values.astype("int64")
    return np.array([str(v).strip() for v in values], dtype=object)


def labels(column):
    """The same column with every value as text, held as codes that go by the order of the names."""
    place, names = different(column)
    names, back = np.unique(names.astype(str), return_inverse=True)
    place = np.append(back, -1)[place]
    if len(names) and names[0] == "":                           # an empty cell is no name
        place, names = place - 1, names[1:]
        place[place < 0] = -1
    used = np.bincount(place[place >= 0], minlength=len(names)) > 0
    return pd.Series(pd.Categorical.from_codes(np.append(np.cumsum(used) - 1, -1)[place], names[used].astype(object)), column.index)


def a_taste(text):
    """A few of many values, spread evenly. What does not look like a date there is no column of dates."""
    return text.iloc[np.linspace(0, len(text) - 1, min(TASTE, len(text))).astype(int)] if len(text) > TASTE else text


def read_dates(text, share=MOST):
    """The dates in a column of different values, or None if they are something else.

    If 01/08 can be read two ways, always the first of the month wins, and then the reading with the steadier gaps.
    """
    clean = lambda text: text.str.replace(CLOCK, "", regex=True).str.replace(BEFORE, "", regex=True, flags=re.I)
    few, all_ = clean(a_taste(text)), None
    best, steadiest = None, np.inf
    for form in FORMATS if len(text) else ():
        if pd.to_datetime(few, format=form, errors="coerce").notna().mean() < min(.5, share):
            continue
        all_ = clean(text) if all_ is None else all_
        found = pd.to_datetime(all_, format=form, errors="coerce")
        if found.notna().mean() < share or not found.dropna().dt.year.between(1950, 2100).all():
            continue
        gaps = np.diff(np.sort(found.dropna().unique())) / np.timedelta64(1, "D")
        uneven = -1 if (found.dropna().dt.day == 1).all() else gaps.std() / gaps.mean() if len(gaps) else 0
        if uneven < steadiest - 1e-9:
            best, steadiest = found, uneven
    if best is not None or share != MOST or not len(text) or not like_periods(few):
        return best
    return read_periods(clean(text) if all_ is None else all_)


def to_numbers(text):
    """Text as numbers, and what is no number is empty. pandas would take a long code such as 3e2147483648abc for a huge number, and that stops the whole program without an error."""
    if pd.api.types.is_numeric_dtype(text):
        return text
    text = text.astype(object)
    return pd.to_numeric(text.where(text.astype(str).str.fullmatch(NUMBER)), errors="coerce")


def read_numbers(text):
    """The numbers in a column of text. (5) and 5- are minus 5, and 25 PCS is 25. A comma is a decimal sign if it cannot be anything else, as in 3,5 or 4.250,00."""
    clean = text.str.replace(r"^\((.*)\)$", r"-\1", regex=True).str.replace(r"^(.*\d)-$", r"-\1", regex=True)
    behind = clean.str.extract(UNITS)[0].dropna()
    if len(behind) >= .5 * len(clean) and behind.str.lower().nunique() == 1:                    # 25 PCS next to 3 KG are no numbers that can be added up
        clean = clean.str.replace(UNITS, "", regex=True)
    if clean.str.contains(r"\d\.\d{3},\d", regex=True).any() or dots_between_thousands(clean):
        clean = clean.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    elif not clean.str.contains(".", regex=False).any() and clean.str.contains(r"\d,\d{1,2}$|\d,\d{4,}$", regex=True).any():
        clean = clean.str.replace(",", ".", regex=False)
    return to_numbers(clean.str.replace(SIGNS, "", regex=True))


def dots_between_thousands(text):
    """Is 4.250 four thousand? It is if every dot has three figures behind it, and every number without a dot is below a thousand."""
    dot = text.str.contains(".", regex=False)
    if dot.sum() < 5 or not text[dot].str.fullmatch(r"\s*-?[1-9]\d{0,2}(\.\d{3})+\s*").all():
        return False
    return bool(text[dot].str.count(r"\.").max() > 1 or (~dot).sum() >= 5 and text[~dot].str.fullmatch(r"\s*-?\d{0,3}\s*").all())


def days_of_excel(numbers, heading):
    """45292 is 1 January 2024 to Excel. Numbers are only taken for days if they are a day, a week or a month apart, and if they are a day apart, only with a heading such as Date."""
    seen = np.sort(numbers.dropna().unique())
    if len(seen) < 4 or seen[0] < 36526 or seen[-1] > 54788 or (seen % 1).any():                # the years 2000 to 2049
        return None
    gaps, named = np.diff(seen), bool(re.search(r"date|day|week|month|period|when|time", str(heading), re.I))
    if ((gaps == 7) | (gaps >= 28) & (gaps <= 31)).mean() < .8 and not (named and (gaps <= 3).mean() >= .8):
        return None
    return EXCEL + pd.to_timedelta(numbers, unit="D")


def read_column(raw, share=MOST):
    """What a column holds: "when", "number", "label", "note" (different on nearly every row) or "ignore" (never different), and its values.

    It holds numbers if at least this share of it does."""
    if pd.api.types.is_datetime64_any_dtype(raw):
        return "when", raw
    if pd.api.types.is_numeric_dtype(raw) and not raw.dropna().between(19000101, 21001231).all():
        return ("number" if raw.nunique() > 1 else "ignore"), raw.astype(float)
    place, names = different(raw)
    text = pd.Series(names, dtype=object)
    times = np.bincount(place[place >= 0], minlength=len(text))
    filled = (text != "").to_numpy() & (times > 0)
    there, times = text[filled], times[filled]
    if there.nunique() < 2:
        return "ignore", labels(raw)
    back = lambda read: pd.Series(np.append(read.reindex(text.index).to_numpy(), read.dtype.type("NaT") if read.dtype.kind == "M" else np.nan)[place], raw.index)
    dates = read_dates(there)
    if dates is not None:
        return "when", back(dates)
    numbers = read_numbers(there)
    if np.average(numbers.notna(), weights=times) >= share:
        days = days_of_excel(numbers, raw.name)
        return ("number", back(numbers)) if days is None else ("when", back(days))
    mostly_new = len(there) > times.sum() / 2                   # notes and order numbers, or a list with one row for each thing
    note = mostly_new and (times.sum() > 50 or np.average(there.str.len(), weights=times) > 20)
    return "note" if note else "label", labels(raw)


def tidy(value):
    """A code without what people do not see: capitals, spaces around it and zeros in front."""
    value = str(value)
    if value.isascii() and value.isalnum():                     # most codes have nothing else in them, and this is a lot quicker
        return value.lstrip("0") or "0" if value.isdigit() else value.lower()
    value = re.sub(r"\s+", " ", value).strip().casefold()
    value = value[:-2] if re.fullmatch(r"\d+\.0", value) else value
    return value.lstrip("0") or "0" if value.isdigit() else value


def names_in(column):
    """The different things in a column, as text."""
    place, names = different(column)
    return set(names[np.bincount(place[place >= 0], minlength=len(names)) > 0]) - {""}


def same_things(a, b, share=.8):
    """Do two columns hold the same things? Most of the shorter list must be in the longer one."""
    return len(a) > 1 and len(b) > 1 and len(a & b) >= share * min(len(a), len(b))


def whole(column):
    """Are these all whole numbers?"""
    return pd.api.types.is_numeric_dtype(column) and bool((column.dropna() % 1 == 0).all())
