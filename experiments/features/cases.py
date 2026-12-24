"""Six public files with real sales, as a table of days or weeks x things, with what else is in the files.

They are the files of ../competitions, which are not ours to share: `python ../competitions/download.py` gets them. The last weeks of M5 and VN1 are left out.
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "competitions"))
from download import ARCHIVES, FILES
from stores import TESTS, load


@dataclass
class Case:
    y: pd.DataFrame                                             # days or weeks x things. Nothing before a thing began, or if it was closed
    ahead: int                                                  # steps to forecast
    groups: dict                                                # name: a code for each thing
    known: dict = field(default_factory=dict)                   # known in advance: name: the same table as y
    others: dict = field(default_factory=dict)                  # only known up to today


def codes(facts, **by):
    return {"everything": np.zeros(len(facts), int)} | {name: facts.groupby(columns, sort=False).ngroup().to_numpy() for name, columns in by.items()}


def of_stores(name, ahead, known, others=(), by=None, last=1100, closed=None):
    """One of the files of fev-bench. `known` and `others` map a name to a function of the rows."""
    facts, rows = load(TESTS[name])
    wide = lambda x: pd.DataFrame(np.asarray(x, np.float32)).assign(day=rows.timestamp, who=rows.who).pivot(index="day", columns="who", values=0)[-last:]
    y = wide(rows[TESTS[name].target])
    if closed is not None:
        y = y.where(wide(closed(rows)) == 0)
    return Case(y.where(y.fillna(0).cumsum() > 0), ahead, codes(facts, **by), {k: wide(f(rows)).fillna(0) for k, f in known.items()}, {k: wide(f(rows)) for k, f in dict(others).items()})


def drug_stores():
    yes = lambda c: lambda r: r[c].astype(str).isin(["1", "1.0", "a", "b", "c"])
    return of_stores("drug stores", 28, dict(promotion=yes("Promo"), school_holiday=yes("SchoolHoliday"), holiday=yes("StateHoliday")), dict(customers=lambda r: r.Customers), dict(type=["StoreType"], assortment=["Assortment"]),
                     closed=lambda r: r.Open.astype(float) == 0)


def supermarkets():
    return of_stores("supermarkets", 28, dict(promotion=lambda r: r.onpromotion, holiday=lambda r: r.holiday.notna()), dict(oil=lambda r: r.oil_price), dict(store=["store_nbr"], family=["family"], city=["city"]))


def online_grocer():
    cut = lambda r: r[[f"type_{k}_discount" for k in range(7)]].max(axis=1).clip(lower=0)
    return of_stores("online grocer", 14, dict(discount=cut, holiday=lambda r: r.holiday, shops_closed=lambda r: r.shops_closed, school_holiday=lambda r: r.school_holidays, price=lambda r: r.sell_price_main),
                     dict(availability=lambda r: r.availability), dict(warehouse=["warehouse"], category=["L1_category_name_en"], group=["L2_category_name_en"]))


def departments():
    marks = lambda r: r[[f"MarkDown{k}" for k in range(1, 6)]].fillna(0).clip(lower=0).sum(axis=1)
    return of_stores("departments", 13, dict(holiday=lambda r: r.IsHoliday.astype(float), markdown=marks, temperature=lambda r: r.Temperature), dict(fuel=lambda r: r.Fuel_Price), dict(store=["Store"], department=["Dept"], type=["Type"]))


def one_shop(shop="CA_1", end=1913, last=1100):
    """M5, one shop of Walmart."""
    folder = FILES / "m5"
    sales, calendar = pd.read_csv(folder / "sales_train_evaluation.csv"), pd.read_csv(folder / "calendar.csv", parse_dates=["date"])
    sales = sales[sales.store_id == shop].reset_index(drop=True)
    calendar, days = calendar[end - last:end], [f"d_{k}" for k in range(end - last + 1, end + 1)]
    y = pd.DataFrame(sales[days].to_numpy(np.float32).T, pd.DatetimeIndex(calendar.date))
    price = pd.read_csv(folder / "sell_prices.csv")
    price = price[price.store_id == shop].pivot(index="wm_yr_wk", columns="item_id", values="sell_price").reindex(index=calendar.wm_yr_wk, columns=sales.item_id)
    same = lambda x: pd.DataFrame(np.repeat(np.asarray(x, np.float32)[:, None], len(sales), axis=1), y.index)
    return Case(y.where(y.cumsum() > 0), 28, codes(sales, department=["dept_id"], category=["cat_id"]),
                dict(price=pd.DataFrame(price.to_numpy(np.float32), y.index).bfill().fillna(0), payday=same(calendar[f"snap_{shop[:2]}"]), event=same(calendar.event_name_1.notna())))


def web_shops():
    """VN1, without the last 13 weeks."""
    folder = FILES / "vn1" / ARCHIVES["vn1"]
    read = lambda what: pd.read_csv(folder / f"Phase 0 - {what}.csv").set_index(["Client", "Warehouse", "Product"])
    sales, price = read("Sales"), read("Price")
    dates, things = pd.DatetimeIndex(sales.columns), sales.index.to_frame(index=False)
    y = pd.DataFrame(sales.to_numpy(np.float32).T, dates)
    return Case(y.where(y.cumsum() > 0), 13, codes(things, client=["Client"], product=["Client", "Product"], place=["Client", "Warehouse"]), {}, dict(price=pd.DataFrame(price.reindex(sales.index).to_numpy(np.float32).T, dates)))


CASES = {"drug stores": drug_stores, "supermarkets": supermarkets, "online grocer": online_grocer, "departments": departments, "one Walmart shop": one_shop, "web shops": web_shops}
