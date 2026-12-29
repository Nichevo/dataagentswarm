"""Date reader: writes every date in the same way, so that nobody after it has to guess what 05/01/2026 is.

Reads   opened, and the text of every file
Writes  dates (what it says about them), and the text of the files with their dates as 2026-01-05
Cares   that a day is never taken for a month, and that a few odd dates do not spoil the others

Nobody can tell what 05/01/2026 is by itself. But if a column also has 25/01/2026, the day comes first. If a column does not say so, the other columns of the file do, or else
the other files. If nothing says it, the setting `dates` counts, and that is the day first unless a person changes it.
"""
import re

import numpy as np
import pandas as pd

from ..tools.cells import as_text
from ..tools.days import LAST, NAMED, SHORT, order_of, put_together, take_apart, with_year
from ..tools.folder import load, save
from ..tools.periods import fiscal, in_heading, year_begins
from ..tools.words import a_list, date

MOST = .8                                       # share of the different values that must be dates. What else is in there becomes an empty cell
REAL = .9                                       # share of what is written as a date that must be a real one
WORDS = 3                                       # different ones, or else this many. "not yet" and "TBC" do not make it another column
EXCEL, SERIAL = pd.Timestamp("1899-12-30"), r"[34]\d{4}|5[0-4]\d{3}"         # Excel counts days from here, so 46027 is 5 January 2026
SEEN = 5                                        # different dates before it says something that most of them look alike
FAR, RARE = 366, .01                            # days from all others, and share of the lines: a slip such as 2062 for 2026
NEVER = 0, 1, 1753, 1899, 1900                  # years that programs write if there is no date
LINES = 100                                     # in a file, before a date can be far from all others


class Dates:
    """The dates in one column, or in the headings of a file: what is written, and what day that is."""

    def __init__(self, names, times, name="", clock=None, usual="day first", each="line"):
        self.names, self.times, self.said, self.asks, self.each = names, times, [], [], each
        self.text = pd.Series(names, dtype=object)[(names != "") & (times > 0)]
        self.parts, self.added = take_apart(self.text, .5, name), None
        if self.parts is None and clock is not None and len(self.text):
            self.added = with_year(self.text, clock, usual, bool(re.search(NAMED, str(name), re.I)))
            self.parts = None if self.added is None or self.added.empty else take_apart(self.added, .5)
        if self.parts is None:
            return
        self.serial = self.text.str.fullmatch(SERIAL)
        other = (self.parts.way == "") & ~self.serial
        self.order, self.sure = order_of(self.parts)
        real = put_together(self.parts, self.order).notna() | put_together(self.parts, "month first").notna() | self.serial
        if other.sum() > WORDS and other.mean() > 1 - MOST or (~real & ~other).sum() > WORDS and real[~other].mean() < REAL:
            self.parts = None                   # 1.0.26 and 2.13.27 are versions of something
            return
        self.open = bool(self.parts.way.isin(["aby", "aby together", "abc"]).any())

    def read(self):
        """The day of each value in `text`."""
        parts, says = self.parts, self.said
        days = put_together(parts, self.order)
        if self.added is not None:
            self.asks.append(f"there is no year in {self.some(days.notna())}. They were taken for {date(days.min())} to {date(days.max())}. If that is not right, can you write the year behind them?")
        if self.order != "year first":
            other = put_together(parts, "month first" if self.order == "day first" else "day first")
            turned = days.isna() & other.notna()
            if turned.any():
                self.asks.append(f"most dates have the {self.order}, but not {self.some(turned)}. Are all of them right?")
            days = days.where(~turned, other)
        iso, loose = (parts.way == "ymd") & days.notna(), (parts.way == "aby") & days.notna()
        if min(iso.sum(), loose.sum()) >= SEEN and (parts.z[iso] <= 12).all() and (parts[["x", "y"]].max(axis=1)[loose] > 12).all():
            days = days.where(~iso, put_together(parts.assign(y=parts.z, z=parts.y)))
            says.append(f"day and month were changed over in {self.some(iso)}. None of those is after the 12th, and all others are. Excel does that if it is set to another country")
        days = days.where(~self.serial, EXCEL + pd.to_timedelta(pd.to_numeric(self.text.where(self.serial)), unit="D"))
        if self.serial.any():
            says.append(f"days as Excel counts them were read as dates: {self.some(self.serial)}")
        far, year = self.far(days), parts.x.where(parts.way.str.startswith("y"), parts.z)
        none = days.isna() & ((parts.way == "") | (parts.way != "abc") & (year.ge(LAST) | year.isin(NEVER))) | far & (days == pd.Timestamp(0))
        if none.any():
            says.append(f"no date, so taken for an empty cell: {self.some(none)}")
        for which, what in ((days.isna() & ~none, "not a real date"), (far & ~none, "far from all other dates")):
            if which.any():
                self.asks.append(f"{self.some(which)} is {what}, so this was left empty. What should it be?")
        return days.mask(far)

    def some(self, which):
        """The values of this kind, by example."""
        few, lines = list(self.text[which]), int(self.times[self.text.index[which]].sum())
        return a_list([f"“{v}”" for v in few], 3) + f" ({lines:,} {self.each}{'' if lines == 1 else 's'})"

    def far(self, days):
        """Dates that are years away from all others, on hardly any line."""
        times = self.times[self.text.index]
        there = days.notna().to_numpy()
        if times[there].sum() < LINES:
            return days.isna() & False
        order = np.argsort(days[there].to_numpy(), kind="stable")
        when, up_to = days[there].to_numpy()[order], np.cumsum(times[there][order])
        low, high = (when[min(np.searchsorted(up_to, share * up_to[-1]), len(when) - 1)] for share in (RARE, 1 - RARE))
        room = max(high - low, np.timedelta64(FAR, "D"))
        far = (days < low - room) | (days > high + room)
        return far & (times[far.to_numpy()].sum() <= RARE * up_to[-1])


def work(run):
    names, usual, clock = list(run.read("opened").file), run.about("dates", "day first").strip().lower(), pd.Timestamp(run.about("clock"))
    usual = "month first" if usual.startswith("month") else "day first"
    rows, looks = [], dict(zip(names, run.share("files", names, lambda name: look(run, name, clock, usual))))
    votes = lambda some: pd.Series([order for order, sure in some if sure], dtype=object).value_counts()
    every = votes([x for found in looks.values() for x in found.values()])
    for name, found in looks.items():
        mine = votes(found.values())
        order = next(iter([*mine.index, *every.index]), usual)
        why = f"as in the other {'columns' if len(mine) else 'files'}" if len(mine) or len(every) else "because nothing in your files says otherwise"
        if found:
            rows += [(name, *row) for row in rewrite(run, name, {c: o if sure else order for c, (o, sure) in found.items()}, {c for c, (_, sure) in found.items() if not sure}, why, clock, usual)]
        rows += [(name, *row) for row in financial_years(run, name, run.about("year begins"))]
    run.write("dates", rows)


def financial_years(run, name, setting):
    """Writes periods such as FY2026 P03 as the day on which they begin, and says which day that is. The month in which the year begins comes from the setting `year begins`."""
    raw, said, begins = load(run.folder / "text", name)[0], [], year_begins(setting) or (1, 0)
    for c in raw:
        text = pd.Series(as_text(raw[c].cat.categories), dtype=object)
        days = fiscal(text[text != ""], begins) if text.str.contains(r"\d", regex=True).any() else None
        if days is None or days.isna().all():
            continue
        new = days.reindex(text.index).map(lambda d: f"{d:%Y-%m-%d}" if pd.notna(d) else "")
        texts, place = np.unique(new.to_numpy(str), return_inverse=True)
        raw[c] = pd.Categorical.from_codes(np.append(place, -1)[raw[c].cat.codes], texts.astype(object))
        first = days.dropna().index[0]
        said.append((c, f"in “{c}”, “{text[first]}” is the period that begins on {date(days[first])}"))
        if not setting.strip():
            run.ask("Date reader", f"{name}.{c}", f"In {name}, “{text[first]}” was read as the period that begins on {date(days[first])}. If your year begins in another month, can you write that in settings.csv, "
                                                  "behind “year begins”? For example: FY2026 = July 2025.")
    if said:
        save(run.folder / "text", name, raw)
    return said


def columns(raw, clock, usual, only=None):
    """Every column that could hold dates, and the headings if there are dates in them, as (name, Dates). Or `only` some of them."""
    for c in [c for c in raw if only is None or c in only]:
        yield c, Dates(as_text(raw[c].cat.categories), np.bincount(raw[c].cat.codes[raw[c].cat.codes >= 0], minlength=len(raw[c].cat.categories)), c, clock, usual)
    if (only is None or None in only) and len(set(heads := in_headings(raw))) > 2:
        yield None, Dates(np.array(heads, object), np.ones(len(heads), int), "", clock, usual, "heading")


def in_headings(raw):
    """The date in each heading, and nothing where there is none. Only if no heading has a year, 5-Jan counts too."""
    heads = [found[0] if (found := in_heading(c)) else "" for c in raw]
    return heads if any(heads) else [str(c) if any(re.fullmatch(way, str(c), re.I) for way in SHORT.values()) else "" for c in raw]


def look(run, name, clock, usual):
    """What each column of dates says about the order of day and month: {column: (order, is it sure?)}. None is for the headings. There is no order if the year is missing."""
    found = columns(load(run.folder / "text", name)[0], clock, usual)
    return {c: ("", False) if d.parts is None else (d.order, d.open and bool(d.sure)) for c, d in found if d.parts is not None or d.added is not None}


def rewrite(run, name, orders, guessed, why, clock, usual):
    """Writes the dates of one file again, and says what it did with each column."""
    raw, out, said, shown = load(run.folder / "text", name)[0], {}, [], set()
    for c, dates in columns(raw, clock, usual, orders):
        if dates.parts is None:
            run.ask("Date reader", f"{name}.{c or ''}", f"In {name}, there is no year in {dates.some(dates.text != '')}, and they are about a whole year or more. Can you write the year behind them?")
            continue
        dates.order = orders[c]
        days = dates.read()
        where = f"“{c}”" if c is not None else "the headings"
        plain = (dates.parts.way == "ymd").all() and dates.text.str.match(r"\d{4}-\d\d-\d\d").all()
        if dates.open and days.notna().any() and (dates.order, c in guessed) not in shown:       # once for each file is enough
            there = days[days.notna()]
            clear = there.index[np.lexsort((-there.astype("int64"), -dates.times[there.index], there.dt.day <= 12))[0]]          # one that shows the order, on many lines
            said.append((c or "", f"in {where}, “{dates.text[clear]}” is {date(there[clear])}" + (f", {why}" if c in guessed else "")))
            shown.add((dates.order, c in guessed))
        said += [(c or "", f"in {where}, {what}") for what in dates.said]
        for what in dates.asks:
            run.ask("Date reader", f"{name}.{c or ''}", f"In {name}, {where}: {what}")
        if plain and not dates.asks and not dates.said:
            continue
        new = dict(zip(dates.text, [f"{d:%Y-%m-%d}" if pd.notna(d) else "" for d in days]))
        if c is None:
            heads = {str(h): str(h).replace(found, new[found]) for h, found in zip(raw, in_headings(raw)) if found and new.get(found)}
            raw = raw.rename(columns=heads) if len({heads.get(str(h), h) for h in raw}) == raw.shape[1] else raw
            continue
        clock = {t: found[0] for t in dates.text if (found := re.search(r"\d{1,2}:\d\d.*$", t))}
        texts, place = np.unique(np.array([new.get(v, "") + (f" {clock[v]}" if v in clock and new.get(v) else "") for v in dates.names], str), return_inverse=True)
        out[c] = pd.Categorical.from_codes(np.append(place, -1)[raw[c].cat.codes], texts.astype(object))
    if out or None in orders:
        save(run.folder / "text", name, raw.assign(**{str(c): v for c, v in out.items()}))
    return said
