"""Cells: what a column of text holds. Dates, numbers, or labels. A column is judged by nearly all of its values, so a few odd ones do no harm."""
import re

import numpy as np
import pandas as pd

FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%y", "%m/%d/%y", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%b %Y", "%b-%y", "%Y-%m",
           "%Y/%m/%d", "%Y%m%d")
WEEK = re.compile(r"((?:19|20)\d\d)[- ]?W?(\d\d)", re.I)        # 2026-W05, 2026W05 or 202605
CLOCK = r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?( ?[AaPp][Mm])?$"  # the time of day, after a date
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


def weeks_or_months(text):
    """Dates out of 202605 or 2026-W05. It is a week if some of them go past 12, or if there is a W in it. Otherwise it is a month."""
    found = text.str.fullmatch(WEEK.pattern, flags=re.I)
    if found.mean() < MOST:
        return None
    parts = text.str.extract(WEEK, expand=True).astype(float)
    weeks = text.str.contains("w", case=False).any() or parts[1].max() > 12
    if not weeks:
        return pd.to_datetime(text.str.replace(r"\D", "", regex=True), format="%Y%m", errors="coerce")
    clean = parts.dropna().astype(int)
    return pd.to_datetime(clean[0].astype(str) + "-W" + clean[1].map("{:02d}".format) + "-1", format="%G-W%V-%u", errors="coerce").reindex(text.index)


def read_dates(text, share=MOST):
    """The dates in a column of different values, or None if they are something else.

    If 01/08 can be read two ways, always the first of the month wins, and then the reading with the steadier gaps.
    """
    text = text.str.replace(CLOCK, "", regex=True)
    few = text.iloc[np.linspace(0, len(text) - 1, min(TASTE, len(text))).astype(int)] if len(text) else text
    best, steadiest = None, np.inf
    for form in FORMATS if len(text) else ():
        if pd.to_datetime(few, format=form, errors="coerce").notna().mean() < min(.5, share):
            continue
        found = pd.to_datetime(text, format=form, errors="coerce")
        if found.notna().mean() < share or not found.dropna().dt.year.between(1950, 2100).all():
            continue
        gaps = np.diff(np.sort(found.dropna().unique())) / np.timedelta64(1, "D")
        uneven = -1 if (found.dropna().dt.day == 1).all() else gaps.std() / gaps.mean() if len(gaps) else 0
        if uneven < steadiest - 1e-9:
            best, steadiest = found, uneven
    return best if best is not None else weeks_or_months(text) if share == MOST and len(text) else None


def to_numbers(text):
    """Text as numbers, and what is no number is empty. pandas would take a long code such as 3e2147483648abc for a huge number, and that stops the whole program without an error."""
    if pd.api.types.is_numeric_dtype(text):
        return text
    text = text.astype(object)
    return pd.to_numeric(text.where(text.astype(str).str.fullmatch(NUMBER)), errors="coerce")


def read_numbers(text):
    """The numbers in a column of text. (5) and 5- are minus 5. A comma is a decimal sign if it cannot be anything else, as in 3,5."""
    clean = text.str.replace(r"^\((.*)\)$", r"-\1", regex=True).str.replace(r"^(.*\d)-$", r"-\1", regex=True)
    if not clean.str.contains(".", regex=False).any() and clean.str.contains(r"\d,\d{1,2}$|\d,\d{4,}$", regex=True).any():
        clean = clean.str.replace(",", ".", regex=False)
    return to_numbers(clean.str.replace(SIGNS, "", regex=True))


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
        return "number", back(numbers)
    mostly_new = len(there) > times.sum() / 2                   # notes and order numbers, or a list with one row for each thing
    note = mostly_new and (times.sum() > 50 or np.average(there.str.len(), weights=times) > 20)
    return "note" if note else "label", labels(raw)


def tidy(value):
    """A code without what people do not see: capitals, spaces around it and zeros in front."""
    value = re.sub(r"\s+", " ", str(value)).strip().casefold()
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
