"""Cells: what a column of text holds. Dates, numbers, or labels. A column is judged by nearly all of its values, so a few odd ones do no harm."""
import re

import numpy as np
import pandas as pd

from .days import order_of, put_together, take_apart
from .periods import in_heading, like_periods, read_periods

UNITS = r"(?i)\s*\b(pcs?|pces?|ea|each|units?|cs|cases?|ctns?|cartons?|pallets?|kgs?|lbs?|tonnes?|m3|cbm|eur|usd|gbp|aud|nzd|cad)\.?$"          # after a number
EXCEL = pd.Timestamp("1899-12-30")                              # Excel counts days from here
SIGNS = r"[,%$€£¥\s]"                                           # found in and around numbers
THOUSANDS = r"(?<=\d)['’`](?=\d{3}(?!\d))"                      # 1'234'567, as in Switzerland
NUMBER = r"\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d{1,3})?\s*"
BEGINS = "0123456789.,%$€£¥(+-"                                 # what a number can begin with. A look at one letter is a lot quicker than all of the rest
UNUSUAL = re.compile(r"[^\d.|-]|\d-")                           # anything but figures, dots and a minus in front, in values with | between them
NOTHING = {"null", "(null)", "<null>", "n/a", "#n/a", "nan", "nat", "<na>", "(blank)", "#nv", "#div/0!", "#value!", "#ref!", "#name?", "#num!",
           "0000-00-00", "0000-00-00 00:00:00", "00.00.0000", "00/00/0000"}              # what programs write in a cell that is empty
DASHES = {"-", "--", "–", "—"}
MOST = .98                                                      # share of a column that must fit before it is believed
REAL = .9                                                       # share of the dates that must be real ones. 31/12/9999 is no real one
TASTE = 500                                                     # values that are looked at first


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
    values = values.tolist()
    try:
        out = list(map(str.strip, values))                      # nearly always it is all text, and then this is a lot quicker
    except TypeError:
        out = [str(v).strip() for v in values]
    return np.array(out, dtype=object)


def labels(column):
    """The same column with every value as text, held as codes that go by the order of the names."""
    place, names = different(column)
    names, back = np.unique(np.char.replace(names.astype(str), ", ", ",\u00a0"), return_inverse=True)          # “S1, 1001” is how two names are written together, so one name gets a space there that never breaks
    place = np.append(back, -1)[place]
    if len(names) and names[0] == "":                           # an empty cell is no name
        place, names = place - 1, names[1:]
        place[place < 0] = -1
    used = np.bincount(place[place >= 0], minlength=len(names)) > 0
    return pd.Series(pd.Categorical.from_codes(np.append(np.cumsum(used) - 1, -1)[place], names[used].astype(object)), column.index)


def read_dates(text, share=MOST, name=""):
    """The dates in a column of different values, or None if they are something else. See days.py for the ways to write a day, and periods.py for months and weeks."""
    parts = take_apart(text, share, name)
    if parts is not None:
        days = put_together(parts, order_of(parts)[0])
        return days if days.notna().mean() >= min(share, REAL) else None
    return read_periods(text) if share == MOST and len(text) and like_periods(text if len(text) < TASTE else text.iloc[::len(text) // TASTE]) else None


def emptied(raw):
    """The same table with empty cells where a program wrote a word for that, such as NULL. Returns it with what was changed.

    A dash among dates is an empty cell too. Among numbers through time it is how Excel shows a zero, and in a list it says that nobody knows. Among names it can be a name.
    """
    names = {c: as_text(raw[c].cat.categories) for c in raw}
    nothing = np.logical_and.reduce([np.append(names[c] == "", True)[raw[c].cat.codes] for c in raw])            # lines with nothing but commas
    raw = raw[~nothing].reset_index(drop=True) if nothing.any() else raw
    among = lambda c, these: np.array([len(v) < 20 and v.lower() in these for v in names[c]], bool)
    word, dash = {c: among(c, NOTHING) for c in raw}, {c: among(c, DASHES) for c in raw}
    if not any(x.any() for x in (*word.values(), *dash.values())):
        return raw, []
    rest = {c: pd.Series(names[c][~word[c] & ~dash[c] & (names[c] != "")], dtype=object) for c in raw}
    dates = {c for c in raw if read_dates(rest[c], name=c) is not None}
    timed = dates or any(in_heading(c) for c in raw)
    out, did = {}, set()
    for c in [c for c in raw if word[c].any() or dash[c].any()]:
        numbers = c not in dates and dash[c].any() and len(rest[c]) > 0 and read_numbers(rest[c]).notna().mean() >= MOST
        zero = dash[c] & bool(numbers and timed)
        empty = word[c] | dash[c] & ~zero & (numbers or c in dates)
        did |= {f"“{v}” was taken for an empty cell" for v in names[c][empty]} | {f"“{v}” was taken for 0" for v in names[c][zero]}
        new, place = np.unique(np.where(zero, "0", np.where(empty, "", names[c])).astype(str), return_inverse=True)
        out[c] = pd.Categorical.from_codes(np.append(place, -1)[raw[c].cat.codes], new.astype(object))
    return raw.assign(**out), sorted(did)


def to_numbers(text):
    """Text as numbers, and what is no number is empty. pandas would take a long code such as 3e2147483648abc for a huge number, and that stops the whole program without an error."""
    if pd.api.types.is_numeric_dtype(text):
        return text
    text = text.astype(object)
    return pd.to_numeric(text.where(text.astype(str).str.fullmatch(NUMBER)), errors="coerce")


def read_numbers(text):
    """The numbers in a column of text. (5) and 5- are minus 5, 25 PCS is 25, and 1'234 is 1234. A comma is a decimal sign if it cannot be anything else, as in 3,5 or 4.250,00."""
    if not UNUSUAL.search("|".join(text)):
        return to_numbers(text.str.replace(".", "", regex=False) if dots_between_thousands(text) else text)
    clean = text.str.replace(r"^\((.*)\)$", r"-\1", regex=True).str.replace(r"^(.*\d)-$", r"-\1", regex=True).str.replace(THOUSANDS, "", regex=True)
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
    dates = read_dates(there, name=raw.name)
    if dates is not None:
        return "when", back(dates)
    could = np.average([v[0] in BEGINS for v in there], weights=times) >= share
    if could and np.average((numbers := read_numbers(there)).notna(), weights=times) >= share:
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
    out = set(names[np.bincount(place[place >= 0], minlength=len(names)) > 0])
    out.discard("")
    return out


def same_things(a, b, share=.8):
    """Do two columns hold the same things? Most of the shorter list must be in the longer one."""
    return len(a) > 1 and len(b) > 1 and len(a & b) >= share * min(len(a), len(b))


def whole(column):
    """Are these all whole numbers?"""
    return pd.api.types.is_numeric_dtype(column) and bool((column.dropna() % 1 == 0).all())
