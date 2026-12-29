"""The same shops, exported in all the ways that planning systems and Excel do it. Is each of them read as the plain one is?

    python tests/test_layouts.py --seeds 601              # about 20 seconds
    python tests/test_layouts.py --seeds 601 --only 22 34  # some of them, with what was found

A layout counts as read if there is an amount with the right total for every item in every store, and the stock, if it is in there, is a level.
"""
import argparse
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd
from made_up import READING, as_known, business, start, work

from swarm.agents import judge                                                              # noqa: E402

DAY = "%Y-%m-%d"


# The files

def sheet(rows):
    """Lines of cells as a sheet of Excel. A date becomes a number with the look of a date, as Excel does it."""
    letters = lambda k: (letters(k // 26 - 1) if k >= 26 else "") + chr(65 + k % 26)
    out = []
    for i, row in enumerate(rows, 1):
        cells = []
        for k, v in enumerate(row):
            at = f'r="{letters(k)}{i}"'
            if v is None or v == "" or isinstance(v, float) and np.isnan(v):
                continue
            if isinstance(v, pd.Timestamp):
                cells.append(f'<c {at} s="1"><v>{(v - pd.Timestamp("1899-12-30")).days}</v></c>')
            elif isinstance(v, str):
                cells.append(f'<c {at} t="inlineStr"><is><t>{escape(v)}</t></is></c>')
            else:
                cells.append(f"<c {at}><v>{v}</v></c>")
        out.append(f'<row r="{i}">{"".join(cells)}</row>')
    return f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(out)}</sheetData></worksheet>'


def excel(file, sheets):
    """A small Excel file, written by hand, so that the test needs no library for it."""
    main, rel = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    kind, pack = "application/vnd.openxmlformats-officedocument.spreadsheetml", "http://schemas.openxmlformats.org/package/2006"
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'<Types xmlns="{pack}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/>'
                   f'<Override PartName="/xl/styles.xml" ContentType="{kind}.styles+xml"/>' + "".join(f'<Override PartName="/xl/worksheets/s{k}.xml" ContentType="{kind}.worksheet+xml"/>' for k in range(len(sheets))) + "</Types>")
        z.writestr("_rels/.rels", f'<Relationships xmlns="{pack}/relationships"><Relationship Id="r1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>' + "".join(f'<sheet name="{escape(n)}" sheetId="{k + 1}" r:id="r{k}"/>' for k, n in enumerate(sheets)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{pack}/relationships">' + "".join(f'<Relationship Id="r{k}" Type="{rel}/worksheet" Target="worksheets/s{k}.xml"/>' for k in range(len(sheets))) +
                   f'<Relationship Id="look" Type="{rel}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", f'<styleSheet xmlns="{main}"><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>')
        for k, rows in enumerate(sheets.values()):
            z.writestr(f"xl/worksheets/s{k}.xml", sheet(rows))


def cells(t):
    return [list(t), *t.astype(object).to_numpy().tolist()]


def lay(files, folder):
    """Puts the files in the folder: a table, a text or bytes, or for a name that ends with .xlsx each sheet as a table or as lines of cells."""
    for name, what in files.items():
        file = folder / (name if "." in name else f"{name}.csv")
        file.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(what, bytes):
            file.write_bytes(what)
        elif file.suffix == ".xlsx":
            excel(file, {s: cells(t) if isinstance(t, pd.DataFrame) else t for s, t in (what if isinstance(what, dict) else {"Sheet1": what}).items()})
        else:
            file.write_text(what if isinstance(what, str) else what.to_csv(index=False), encoding="utf-8")


# The layouts

def wide(t, form, by="M", value="units"):
    p = t.when.dt.to_period("M").dt.start_time if by == "M" else t.when
    x = t.assign(p=p).pivot_table(index=["store", "item"], columns="p", values=value, aggfunc="sum" if value == "units" else "last")
    return x.set_axis([form(c) for c in x], axis=1).reset_index()


def german(v):
    return f"{v:,.2f}".replace(",", "x").replace(".", ",").replace("x", ".")


def two_lines(t, sign="|"):
    """Headings such as 2026|Jan on two lines, with the upper one only where it changes."""
    heads, top, last = [c.split(sign) if sign in c else ["", c] for c in t], [], None
    for a, _ in heads:
        top.append(a if a != last else "")
        last = a
    return ",".join(top) + "\n" + ",".join(b for _, b in heads) + "\n" + t.to_csv(index=False, header=False)


def layouts(f):
    """Every layout, as (name, its files, the size of its numbers). The list of items is always there."""
    s, st = (f[n].assign(when=pd.to_datetime(f[n].when)) for n in ("sales", "stock"))
    m = s.assign(m=s.when.dt.to_period("M").dt.start_time).groupby(["m", "store", "item"], as_index=False).units.sum()
    on = lambda form, t=s: t.assign(when=t.when.dt.strftime(form))
    ym = m.assign(year=m.m.dt.year, month=m.m.dt.month)
    period = lambda form: m.assign(period=m.m.dt.strftime(form))[["period", "store", "item", "units"]]
    keep = {"items": f["items"]}
    yield "plain", dict(sales=f["sales"], stock=f["stock"]), 1
    for name, form, by in (("Jan-24", "%b-%y", "M"), ("2024-01", "%Y-%m", "M"), ("01.2024", "%m.%Y", "M"), ("01/2024", "%m/%Y", "M"), ("January 2024", "%B %Y", "M"), ("Sales 2024-01", "Sales %Y-%m", "M"),
                           ("2024-W05", "%G-W%V", "W"), ("W05 2024", "W%V %G", "W"), ("05.2024, weeks", "%V.%G", "W"), ("05/01/2024", "%d/%m/%Y", "W")):
        yield f"headings {name}", dict(sales=wide(s, lambda d: d.strftime(form), by)), 1
    iso = s.when.dt.isocalendar()
    yield "a column with the year and one with the week", dict(sales=s.assign(year=iso.year, week=iso.week)[["year", "week", "store", "item", "units"]]), 1
    yield "a column with the year and one with the month", dict(sales=ym[["year", "month", "store", "item", "units"]]), 1
    yield "a column with the year and one with the name of the month", dict(sales=ym.assign(month=m.m.dt.strftime("%b"))[["year", "month", "store", "item", "units"]]), 1
    for name, form in (("2024001", "%Y0%m"), ("202401", "%Y%m"), ("01.2024", "%m.%Y"), ("P01 2024", "P%m %Y")):
        yield f"periods {name}", dict(sales=period(form)), 1
    for name, form in (("202405", "%G%V"), ("05.2024", "%V.%G"), ("WE 05/01/2024", "WE %d/%m/%Y")):
        yield f"weeks {name}", dict(sales=on(form)), 1
    for name, form in (("5 Jan 2024 with the weekday", "%a %d %b %Y"), ("2024-01-05T00:00:00Z", "%Y-%m-%dT00:00:00Z")):
        yield f"dates {name}", dict(sales=on(form)), 1
    yield "dates 5/1/2024", dict(sales=s.assign(when=s.when.map(lambda d: f"{d.day}/{d.month}/{d.year}"))), 1
    yield "dates 1/5/2024 0:00", dict(sales=s.assign(when=s.when.map(lambda d: f"{d.month}/{d.day}/{d.year} 0:00"))), 1
    yield "dates as numbers of Excel", dict(sales=s.assign(when=(s.when - pd.Timestamp("1899-12-30")).dt.days)), 1
    yield "the last day of each month", dict(sales=m.assign(m=(m.m + pd.offsets.MonthEnd(0)).dt.strftime(DAY))), 1

    each = s.groupby(["when", "store"], as_index=False).units.sum().assign(item="Total")
    yield "a line with the total of each store", dict(sales=pd.concat([s, each]).sort_values(["when", "store"], kind="stable")[["when", "store", "item", "units"]]), 1
    w = wide(s, lambda d: f"{d:%b-%y}")
    w = w.assign(Total=w.drop(columns=["store", "item"]).sum(axis=1))
    yield "totals at the side and below", dict(sales=pd.concat([w, w.groupby("store", as_index=False).sum(numeric_only=True).assign(item="Total")]).sort_values("store", kind="stable")), 1
    p = on(DAY).sort_values(["store", "item", "when"]).astype({"store": str, "item": str})[["store", "item", "when", "units"]]
    first = lambda t, *by: t[by[-1]].where(~t.duplicated(list(by)), "")
    yield "a pivot table", dict(sales=p.assign(store=first(p, "store"), item=first(p, "store", "item"))), 1
    some = [part for store, g in p.groupby("store") for part in (g.assign(store=first(g, "store"), item=first(g, "store", "item")), pd.DataFrame([dict(store=f"{store} Total", item="", when="", units=g.units.sum())]))]
    yield "a pivot table with a total for each store and one for all", dict(sales=pd.concat([*some, pd.DataFrame([dict(store="Grand Total", item="", when="", units=p.units.sum())])])), 1
    k = pd.concat([s.assign(figure="Sales", value=s.units), st.assign(figure="Stock on hand", value=st.on_hand), s.assign(figure="Forecast", value=(s.units * 1.1).round())])[["store", "item", "figure", "when", "value"]]
    yield "a line for each key figure", dict(plan=k), 1
    yield "key figures below each other, dates as headings", dict(plan=k.pivot_table(index=["store", "item", "figure"], columns=k.when.dt.strftime(DAY), values="value").reset_index()), 1
    yield "sales, stock and forecast next to each other", dict(all=s.merge(st, on=["when", "store", "item"]).assign(forecast=lambda x: (x.units * 1.1).round())), 1

    yield "4,250.00 and -", dict(sales=s.assign(units=(s.units * 100).map("{:,.2f}".format).replace("0.00", "-"))), 100
    yield "4'250.00", dict(sales=s.assign(units=(s.units * 100).map("{:,.2f}".format).str.replace(",", "'"))), 100
    yield "4.250,00 and semicolons", {"items": f["items"].to_csv(index=False, sep=";"), "sales": s.assign(units=(s.units * 100).map(german)).to_csv(index=False, sep=";")}, 100
    x = wide(s.assign(units=s.units * 100), lambda d: f"{d:%m.%Y}")
    yield "4.250,00 and months as headings", dict(sales=x.assign(**{c: x[c].map(german) for c in x if c not in ("store", "item")}).to_csv(index=False, sep=";")), 100
    yield "25 PCS", dict(sales=s.assign(units=s.units.map("{:.0f} PCS".format))), 1
    yield "the unit in a column", dict(sales=s.assign(uom="EA")), 1
    yield "codes with zeros in front", dict(sales=s.assign(item=s["item"].astype(str).str.zfill(18))), 1
    yield "code and name in one column", dict(sales=s.assign(item=s["item"].astype(str) + " - Snack no " + s["item"].astype(str))), 1

    yield "a file for each month, in a folder for each year", {f"{y}/sales_{y}-{n:02d}": g for (y, n), g in s.groupby([s.when.dt.year, s.when.dt.month])}, 1
    yield "a file for each week, with the date only in its name", {"sales": s} | {f"stock_{d:%Y-%m-%d}": g.drop(columns="when") for d, g in st.groupby("when")}, 1
    yield "a folder for each week, with the date only in its name", {"sales": s} | {f"{d:%Y-%m-%d}/stock": g.drop(columns="when") for d, g in st.groupby("when")}, 1
    yield "stock as it is today", dict(sales=s, stock=st[st.when == st.when.max()].drop(columns="when")), 1
    now = st[st.when == st.when.max()].groupby("item").on_hand.sum()
    yield "stock as it is today, in the list of items", dict(items=f["items"].assign(on_hand=f["items"]["item"].map(now)), sales=s), 1
    yield "two lines of headings, the year and the month", dict(sales=two_lines(wide(s, lambda d: f"{d:%Y}|{d:%b}"))), 1
    both = wide(s, lambda d: f"{d:%b %Y}|Sales").merge(wide(st, lambda d: f"{d:%b %Y}|Stock", value="on_hand"))
    months = list(dict.fromkeys(c.split("|")[0] for c in both if "|" in c))
    yield "two lines of headings, the month with sales and stock", dict(sales=two_lines(both[["store", "item", *(f"{a}|{b}" for a in months for b in ("Sales", "Stock"))]])), 1
    both = wide(s, lambda d: f"Sales {d:%b %Y}").merge(wide(st, lambda d: f"Stock {d:%b %Y}", value="on_hand"))
    yield "headings Sales Jan 2024 and Stock Jan 2024", dict(sales=both), 1
    y = ym.assign(month=m.m.dt.strftime("%b")).pivot_table(index=["store", "item", "year"], columns="month", values="units")[[pd.Timestamp(2024, k, 1).strftime("%b") for k in range(1, 13)]].reset_index()
    yield "a column with the year, and headings Jan to Dec", dict(sales=y), 1
    yield "a file for each year, and headings Jan to Dec", {f"sales {n}": g.drop(columns="year").dropna(axis=1, how="all") for n, g in y.groupby("year")}, 1
    yield "a file for each year, and headings Jan-24 to Dec-24", {f"sales {n}": wide(s[s.when.dt.year == n], lambda d: f"{d:%b-%y}") for n in sorted(s.when.dt.year.unique())}, 1
    yield "year, month and day in three columns", dict(sales=s.assign(year=s.when.dt.year, month=s.when.dt.month, day=s.when.dt.day).drop(columns="when")), 1
    yield "a line below the table", dict(sales=s.to_csv(index=False) + "\n15600 rows exported on 29/06/2026,,,\n"), 1
    yield "a title above, upright lines, and a line below", dict(sales="Sales report\nPrinted on 29/06/2026\n\n" + s.to_csv(index=False, sep="|") + "End of report\n"), 1

    yield "Excel", {"sales.xlsx": s}, 1
    yield "Excel with a title, an empty line and an empty column", {"sales.xlsx": {"Report": [["Weekly sales"], ["Made by planning", None, None, None, None, None, "Page 1"], [], *([None, *row] for row in cells(s))]}}, 1
    yield "Excel with sales and stock on two sheets", {"planning.xlsx": {"Sales": cells(s), "Stock": cells(st), "Notes": [["Ask planning if something is not clear"]]}}, 1
    yield "Excel with a sheet for each month", {"sales.xlsx": {f"{d:%b %Y}": cells(g.drop(columns="m")) for d, g in m.groupby("m")}}, 1
    yield "Excel with months as headings, below the year", {"sales.xlsx": {"Sales": [r.split(",") if k < 2 else [float(v) if i > 1 and v else v for i, v in enumerate(r.split(","))]
                                                                                    for k, r in enumerate(two_lines(wide(s, lambda d: f"{d:%Y}|{d:%b}")).splitlines())]}}, 1
    d = f["deliveries"]
    order = "PO" + (d.groupby(["store", "ordered"]).ngroup() + 70001).astype(str)
    of = [c for c in d if c not in ("item", "units", "ref")]
    heads = d.assign(order=order).drop_duplicates("order")[["order", *of]]
    yield "deliveries as orders and their lines", dict(sales=s, orders=heads, lines=d.assign(order=order)[["order", "item", "units"]]), 1

    pair = s.assign(turn=s.groupby(["store", "item"]).cumcount())           # what is sold in two weeks, all of it in the first one, so that half of the cells are zero
    lumps = pair.assign(units=pair.groupby(["store", "item", pair.turn // 2]).units.transform("sum").where(pair.turn % 2 == 0, 0)).drop(columns="turn")
    dash = lambda x: x.map("{:,.2f}".format).replace("0.00", " - ")
    yield "a - for every zero", dict(sales=lumps.assign(units=dash(lumps.units))), 1
    yield "NULL for every zero", dict(sales=lumps.assign(units=lumps.units.astype(object).where(lumps.units != 0, "NULL"))), 1
    x = wide(lumps, lambda d: f"{d:%Y-%m-%d}")
    yield "a - for every zero, and dates as headings", dict(sales=x.assign(**{c: dash(x[c]) for c in x if c not in ("store", "item")})), 1
    low = st.on_hand <= st.on_hand.quantile(.2)
    yield "a - for no stock", dict(sales=s, stock=st.assign(on_hand=st.on_hand.where(~low, 0).astype(int).astype(str).where(~low, "-"))), 1
    d = d[pd.to_datetime(d.ordered) >= s.when.max() - pd.Timedelta(days=90)]          # so that many did not arrive yet
    for word in ("-", "00.00.0000"):
        yield f"deliveries with {word} for what is not there yet", dict(sales=s, deliveries=d.astype(object).where(d.notna(), word)), 1


# The check

def one(job):
    seed, k = job
    f = as_known(business("shops", seed)[0])
    name, files, size = list(layouts(f))[k]
    truth, many = size * float(f["sales"].units.sum()), f["sales"].groupby(["store", "item"]).ngroups
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        lay({"items": f["items"]} | files, folder / "files")
        try:
            run = work(start(folder / "files", folder / "keep"), *READING, "guard", "join_checker", "connector")
            judge.begin(run)
            run.kept.clear()
            got = []
            for r in run.read("numbers").itertuples():
                y = run.history(run.number(r.number))
                got.append((r.number, y.shape[1], round(float(np.nansum(y.to_numpy())) / truth, 3), r.kind, r.step))
        except Exception as error:
            return name, False, repr(error)[:300], [], ""
        columns, asked = run.read("columns"), list(run.questions().question)
        if "deliveries" in name:
            t = next((t for t in map(run.table, run.names()) if t.shape == "events"), None)
            right = t is not None and len(t.stages()) > 1 and len(t.rows) == len(next(v for n, v in files.items() if n in ("lines", "deliveries"))) and {"store", "item"} <= set(t.columns("thing"))
        else:
            right = any(n == many and (.965 if step > 27 else .99) < share < 1.01 and kind == "amount" for _, n, share, kind, step in got)
        if any(w in name for w in ("stock", "key figure")) or "stock" in files:
            stock = columns[(columns.kind == "level")]
            right &= len(stock) == 1 and len(run.table(stock.file.iloc[0]).rows) >= (len(f["items"]) if "list of items" in name else many)
    return name, right, got, asked, "; ".join(f"{r.file}.{r.column}={r.kind}" for r in columns[columns.file != "items"].itertuples())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[601])
    parser.add_argument("--only", type=int, nargs="+", help="the numbers of some layouts, with what was found in them")
    a = parser.parse_args()
    many = len(list(layouts(as_known(business("shops", a.seeds[0])[0]))))
    jobs = [(seed, k) for seed in a.seeds for k in a.only or range(many)]
    with ProcessPoolExecutor(4) as pool:
        said = list(pool.map(one, jobs))
    for (seed, k), (name, right, got, asked, columns) in zip(jobs, said):
        if a.only or not right:
            print(f"{'right' if right else 'WRONG'} {k:2} {name}, seed {seed}\n      numbers {got[:4]}\n      asked {[q[:200] for q in asked[:3]]}\n      columns {columns[:400]}")
    print(f"{sum(right for _, right, *_ in said)} of {len(said)} layouts were read right")
    return all(right for _, right, *_ in said)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
