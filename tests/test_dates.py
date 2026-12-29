"""The same shops, with their dates written in all the ways that people and programs do it. Is every date the day that it was?

    python tests/test_dates.py --seeds 941                 # about a minute
    python tests/test_dates.py --seeds 941 --only 0 7      # some of them, with what was found

Sales and stock have a date a week, for three years. Deliveries have four dates on each line, and some of those did not come yet. A case is right if every line has the day that it really had,
also where 05/01/2026 could be the 1st of May, and if what is no date at all is left empty.
"""
import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import READING, as_known, business, put, start, work

DAYS = ["ordered", "promised", "shipped", "arrived"]
th = lambda d: f"{d.day}{'th' if 10 < d.day < 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')} {d:%B %Y}"
WAYS = {                                                # how one day is written
    "05/01/2026": "%d/%m/%Y", "5/1/2026": lambda d: f"{d.day}/{d.month}/{d.year}", "05/01/26": "%d/%m/%y", "5/1/26": lambda d: f"{d.day}/{d.month}/{d:%y}", "05-01-2026": "%d-%m-%Y",
    "05.01.2026": "%d.%m.%Y", "5.1.26": lambda d: f"{d.day}.{d.month}.{d:%y}", "05 01 2026": "%d %m %Y", "05012026": "%d%m%Y", "20260105": "%Y%m%d", "20260105.0": "%Y%m%d.0",
    "2026/01/05": "%Y/%m/%d", "2026-1-5": lambda d: f"{d.year}-{d.month}-{d.day}", "26-01-05": "%y-%m-%d", "20260105 00:00:00": "%Y%m%d 00:00:00", "20260105143000": "%Y%m%d143000",
    "2026-01-05T00:00:00.000Z": "%Y-%m-%dT00:00:00.000Z", "2026-01-05T00:00:00+13:00": "%Y-%m-%dT00:00:00+13:00", "05/01/2026 14:30": "%d/%m/%Y 14:30", "5/01/2026 12:00:00 AM": lambda d: f"{d.day}/{d:%m/%Y} 12:00:00 AM",
    "5/01/2026 2:30:00 p.m.": lambda d: f"{d.day}/{d:%m/%Y} 2:30:00 p.m.", "05-Jan-26": "%d-%b-%y", "05-JAN-2026": lambda d: f"{d:%d-%b-%Y}".upper(), "05JAN2026": lambda d: f"{d:%d%b%Y}".upper(), "5th January 2026": th,
    "Monday, 5 January 2026": lambda d: f"{d:%A}, {d.day} {d:%B %Y}", "Mon 05/01/2026": "%a %d/%m/%Y", "05/01/2026 (Mon)": "%d/%m/%Y (%a)", "Jan 05 2026": "%b %d %Y", "01/05/2026": "%m/%d/%Y", "1/5/2026": lambda d: f"{d.month}/{d.day}/{d.year}",
    "'05/01/2026": "'%d/%m/%Y", "05/01/2026 with a hard space": "\u00a0%d/%m/%Y\u00a0", "05 / 01 / 2026": "%d / %m / %Y",
}
WRONG = {"TBC": "TBC", "31/02/2026": "31/02/2026", "a year with a slip, 0206": "05/01/0206", "a year with a slip, 2062": "05/01/2062", "a year with a slip, 1926": "05/01/1926", "01/01/1900": "01/01/1900",
         "31/12/9999": "31/12/9999", "00/00/0000": "00/00/0000", "00000000": "00000000", "0": "0"}


def write(days, way):
    days = pd.to_datetime(days)
    return days.map({d: way(d) if callable(way) else f"{d:{way}}" for d in days.dropna().unique()}).astype(object).fillna("")


def cases(f):
    """Every case, as (name, its files, {(file, column): the days that should come out of it}, the clock if it is another one)."""
    s, st, d = (f[n].copy() for n in ("sales", "stock", "deliveries"))
    dmy, ymd, lists = WAYS["05/01/2026"], WAYS["20260105"], {"items": f["items"]}
    all_ = lambda a, b=None, c=None: lists | dict(sales=s.assign(when=write(s.when, a)), stock=st.assign(when=write(st.when, b or a)), deliveries=d.assign(**{x: write(d[x], c or b or a) for x in DAYS}))
    right = {("sales", "when"): s.when, ("stock", "when"): st.when, **{("deliveries", x): d[x] for x in DAYS}}
    for name, way in WAYS.items():
        yield name, all_(way), right, None
    yield "05/01/2026, 20260105 and 2026-01-05, each in a file", all_(dmy, ymd, "%Y-%m-%d"), right, None
    x = all_(dmy)
    yield "05/01/2026, and 20260105 in some of the columns of a file", x | dict(deliveries=x["deliveries"].assign(arrived=write(d.arrived, ymd), promised=write(d.promised, ymd))), right, None
    yield "05/01/2026 in one file, 01/05/2026 in another", all_(dmy, "%m/%d/%Y"), right, None

    # Not a single day after the 12th, so each of them could be read in two ways
    few = lambda t, c, a, b: t[pd.to_datetime(t[c]).between(a, b)].reset_index(drop=True)
    new = d.assign(ordered=pd.to_datetime("2026-06-01") + pd.to_timedelta(np.arange(len(d)) % 12, unit="D")).head(120).drop(columns=["promised", "shipped", "arrived"])
    short = {("deliveries", "ordered"): new.ordered}
    yield "only 1 to 12 June, next to a file with 05/01/2026", x | dict(deliveries=new.assign(ordered=write(new.ordered, dmy))), short, None
    yield "only 1 to 12 June, next to a file with 20260105", all_(ymd) | dict(deliveries=new.assign(ordered=write(new.ordered, dmy))), short, None
    yield "only 1 to 12 June, next to a file with 01/05/2026", all_("%m/%d/%Y") | dict(deliveries=new.assign(ordered=write(new.ordered, "%m/%d/%Y"))), short, None
    each = few(s, "when", "2026-06-01", "2026-06-01")
    daily = pd.concat([each.assign(when=pd.Timestamp("2026-06-01") + pd.Timedelta(days=k), units=each.units + k) for k in range(12)], ignore_index=True)
    yield "nothing but 1 to 12 June", lists | dict(sales=daily.assign(when=write(daily.when, dmy))), {("sales", "when"): daily.when}, "2026-06-12 20:00"
    m = s.assign(when=pd.to_datetime(s.when).dt.to_period("M").dt.start_time).groupby(["when", "store", "item"], as_index=False).units.sum()
    yield "the first of each month, 01/06/2026", lists | dict(sales=m.assign(when=write(m.when, dmy))), {("sales", "when"): m.when}, None
    yield "the first of each month, 06/01/2026", lists | dict(sales=m.assign(when=write(m.when, "%m/%d/%Y"))), {("sales", "when"): m.when}, None

    # Periods of a financial year. If it begins in July, the one that is called 2026 began in July 2025, and a setting says so
    july = lambda d: (d.year + (d.month >= 7), (d.month - 7) % 12 + 1)
    for name, way, begins in (("FY2026 P03", lambda d: f"FY{d.year} P{d.month:02d}", ""), ("P3 FY26", lambda d: f"P{d.month} FY{d:%y}", ""),
                              ("FY2026 P03 in a year from July, with the setting July", lambda d: "FY{} P{:02d}".format(*july(d)), "July"),
                              ("FY2025/26-P03 in a year from July, with the setting FY2026 = July 2025", lambda d: "FY{}/{:02d}-P{:02d}".format(july(d)[0] - 1, july(d)[0] % 100, july(d)[1]), "FY2026 = July 2025")):
        yield name, lists | dict(sales=m.assign(when=write(m.when, way))), {("sales", "when"): m.when}, None, begins

    # More than one way in a column
    turn = np.arange(len(s)) % 10
    yield "nine of ten 05/01/2026, the others 2026-01-05", x | dict(sales=s.assign(when=write(s.when, dmy).where(turn > 0, write(s.when, "%Y-%m-%d")))), right, None
    yield "half 05/01/2026, half 20260105", x | dict(sales=s.assign(when=write(s.when, dmy).where(turn > 4, write(s.when, ymd)))), right, None
    yield "05/01/2026 and 5-Jan-26", x | dict(sales=s.assign(when=write(s.when, dmy).where(turn > 4, write(s.when, "%d-%b-%y")))), right, None
    yield "05/01/2026 up to a day, and then 20260105", x | dict(sales=s.assign(when=write(s.when, dmy).where(pd.to_datetime(s.when) < pd.Timestamp("2026-03-01"), write(s.when, ymd)))), right, None
    swapped = lambda t: write(t, dmy).where(pd.to_datetime(t).dt.day > 12, write(t, "%Y-%d-%m"))
    yield "opened in an American Excel, so 05/01/2026 became 2026-05-01 and 25/01/2026 stayed", x | dict(sales=s.assign(when=swapped(s.when))), right, None
    serial = (pd.to_datetime(s.when) - pd.Timestamp("1899-12-30")).dt.days.astype(str)
    yield "some days as the numbers of Excel, such as 46027", x | dict(sales=s.assign(when=write(s.when, dmy).where(turn > 1, serial))), right, None
    yield "all days as the numbers of Excel", x | dict(sales=s.assign(when=serial)), right, None

    three = pd.Series(np.arange(len(s))) >= len(s) - 3
    yield "three lines have 06/22/2026, and all others 22/06/2026", x | dict(sales=s.assign(when=write(s.when, dmy).mask(three, write(s.when, "%m/%d/%Y")))), right, None
    rng = np.random.default_rng(len(s))
    clock = pd.to_timedelta(rng.integers(0, 86399, len(d)), unit="s")
    for name, way in (("05/01/2026 14:37:21", "%d/%m/%Y %H:%M:%S"), ("5/1/26 2:37 PM", "%d/%m/%y %I:%M %p"), ("2026-01-05 14:37:21.123", "%Y-%m-%d %H:%M:%S.123"), ("20260105143721", "%Y%m%d%H%M%S")):
        yield f"another time on every line, as {name}", x | dict(deliveries=d.assign(**{c: write(pd.to_datetime(d[c]) + clock, way) for c in DAYS})), right, None

    # Without a year, as Excel shows it, and with nothing between the parts
    recent = s[pd.to_datetime(s.when) >= "2025-09-01"].reset_index(drop=True)
    for name, way in (("5-Jan", lambda d: f"{d.day}-{d:%b}"), ("05/01", "%d/%m"), ("260105", "%y%m%d"), ("050126", "%d%m%y")):
        yield f"{name} for the last ten months", x | dict(sales=recent.assign(when=write(recent.when, way))), {("sales", "when"): recent.when}, None
    for name, way in (("5-Jan", lambda d: f"{d.day}-{d:%b}"), ("05/01", "%d/%m")):
        w = recent.assign(when=write(recent.when, way)).pivot_table(index=["store", "item"], columns="when", values="units", sort=False).reset_index()
        yield f"{name} as headings, for the last ten months", lists | dict(sales=w), {("sales", "date"): recent.when}, None

    # Looks like a date, but is none
    rack = np.char.add(np.char.add(np.char.mod("%02d-", np.arange(len(st)) % 28 + 1), np.char.mod("%02d-", np.arange(len(st)) % 11 + 1)), np.char.mod("%02d", np.arange(len(st)) % 6 + 1))
    yield "places in a warehouse such as 04-11-02", x | dict(stock=x["stock"].assign(place=rack)), right | {("stock", "place"): None}, None
    yield "versions such as 1.2.26 in a list", x | dict(items=f["items"].assign(version=[f"{k % 3 + 1}.{k % 7}.{k + 11}" for k in range(len(f["items"]))])), right | {("items", "version"): None}, None
    yield "codes such as 20010101 in a list", x | dict(items=f["items"].assign(code=[f"{20010101 + k}" for k in range(len(f["items"]))])), right | {("items", "code"): None}, None

    # A few that are no date, or not the right one
    rows = np.random.default_rng(len(s)).choice(len(d), 3, replace=False)
    for name, what in WRONG.items():
        at = pd.Series(d.index.isin(rows))
        yield f"three times {name}", x | dict(deliveries=x["deliveries"].assign(ordered=x["deliveries"].ordered.mask(at, what))), right | {("deliveries", "ordered"): pd.to_datetime(d.ordered).mask(at)}, None
    late = pd.Series(pd.to_datetime(d.arrived) >= "2026-05-01") | d.arrived.isna()
    for what in ("31/12/9999", "01/01/1900", "TBC", "not yet", "31/12/2099"):
        yield f"{what} for everything that did not arrive yet", x | dict(deliveries=x["deliveries"].assign(arrived=x["deliveries"].arrived.mask(late, what))), right | {("deliveries", "arrived"): pd.to_datetime(d.arrived).mask(late)}, None
    one = pd.Series(np.arange(len(s)) == 5000)
    for what in ("05/01/2062", "05/01/1926", "05/01/2006", "TBC", "31/02/2026", "Total"):
        yield f"one line of the sales has {what}", x | dict(sales=x["sales"].assign(when=x["sales"].when.mask(one, what))), right | {("sales", "when"): pd.to_datetime(s.when).mask(one)}, None

    # In headings and names
    for name in ("05/01/2026", "5/1/26", "20260105", "05-Jan-26", "05.01.2026", "Mon 05/01/2026"):
        w = s.assign(when=write(s.when, WAYS.get(name, "%d-%b-%y"))).pivot_table(index=["store", "item"], columns="when", values="units", sort=False).reset_index()
        yield f"{name} as headings", lists | dict(sales=w), {("sales", "date"): s.when}, None
    for name, way in (("05-01-2026", "%d-%m-%Y"), ("20260105", ymd), ("05.01.26", "%d.%m.%y"), ("05012026", "%d%m%Y"), ("2026-01-05", "%Y-%m-%d")):
        mine = few(st, "when", "2026-01-01", "2026-12-31")
        yield f"{name} in the names of files", lists | {"sales": x["sales"]} | {f"stock {k}": g.drop(columns="when") for k, g in mine.groupby(write(mine.when, way))}, {("stock", "date"): mine.when}, None


def one(job):
    seed, k = job
    name, files, right, clock, *begins = list(cases(as_known(business("shops", seed)[0])))[k]
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        try:
            run = start(put(files, folder / "files"), folder / "keep", clock=clock or "2026-06-29 08:00")
            run.note("year begins", "".join(begins))
            run = work(run, *READING, "guard")
        except Exception as error:
            return name, [repr(error)[:300]], []
        wrong = []
        for (file, column), days in right.items():
            if days is None:
                wrong += [f"{file}.{column} was taken for a date"] if column in (rows := run.table(file).rows) and pd.api.types.is_datetime64_any_dtype(rows[column]) else []
                continue
            if file not in run.names() or column not in (rows := run.table(file).rows) or not pd.api.types.is_datetime64_any_dtype(rows[column]):
                wrong.append(f"{file}.{column} is no date")
                continue
            got, real = (np.sort(pd.to_datetime(x).dropna().dt.normalize().to_numpy()) for x in (rows[column], days))
            if len(got) != len(real) or (got != real).any():
                wrong.append(f"{file}.{column}: {len(got)} days in place of {len(real)}" if len(got) != len(real) else f"{file}.{column}: {(got != real).mean():.1%} of the days are wrong")
        return name, wrong, list(run.questions().question)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[941])
    parser.add_argument("--only", type=int, nargs="+", help="the numbers of some cases, with what was found in them")
    a = parser.parse_args()
    many = len(list(cases(as_known(business("shops", a.seeds[0])[0]))))
    jobs = [(seed, k) for seed in a.seeds for k in a.only or range(many)]
    with ProcessPoolExecutor(4) as pool:
        said = list(pool.map(one, jobs))
    for (seed, k), (name, wrong, asked) in zip(jobs, said):
        if a.only or wrong:
            print(f"{'WRONG' if wrong else 'right'} {k:2} {name}, seed {seed}: {'; '.join(wrong)}" + "".join(f"\n      asked {q[:200]}" for q in asked[:3]))
    fine = sum(not wrong for _, wrong, _ in said)
    print(f"{fine} of {len(said)} ways to write dates were read right")
    return fine == len(said)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
