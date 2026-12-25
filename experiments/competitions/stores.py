"""Nineteen public files with real numbers, in two groups. TESTS starts with eight files with sales, visitors and orders, that nobody had looked at while the brains were made. UNSEEN has
eleven more, about other things too, that were only opened when the ready-made model and the averages were done. They are part of a public test, fev-bench, that says which days have
to be forecast and how far off 30 well-known methods were.

    python download.py stores
    python stores.py supermarkets 0          practice: the stretch just before the first one of the test. -1 is the one before that, and so on
    python stores.py supermarkets 1          the first stretch of the test. The number of stretches is in TESTS
    python stores.py score                   how far off the forecasts of the test were, next to the published ones

The brains get what a person would put in the folder at the end of the last day: a few CSV files, with names that they do not know, and with what is known in
advance filled in for the days to come. They are told nothing else, except the date and what counts: this test counts how far off every single number is. With AIM=ours in front of
the command, what counts is what the brains normally go by: that four weeks together are right, and that a forecast does not lean to one side.
"""
import json
import os
import sys
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as parquet

from download import FILES

BRAINS = Path(os.environ.get("BRAINS", Path(__file__).parent.parent / "any-data"))         # another folder can hold an older version, to compare with
AIM = {} if os.environ.get("AIM") == "ours" else dict(each_step=True)
FOLDER, SAID = FILES / "stores", FILES / "stores" / os.environ.get("SAID", "said")


@dataclass
class Test:
    file: str
    target: str
    ahead: int                                  # steps to forecast
    stretches: int
    first: int | str                            # where the first one starts: steps before the end of each series, or the last day that is known
    step: int = 1                               # days
    published: str = ""                         # the name of the task in the published results
    column: str = ""                            # what a person would call the number, if the file does not say


TESTS = {
    "supermarkets": Test("favorita_stores_1D", "sales", 28, 10, 280, published="favorita_stores_1D"),
    "drug stores": Test("rossmann_1D", "Sales", 48, 10, 480, published="rossmann_1D"),
    "online grocer": Test("rohlik_sales_1D", "sales", 14, 1, "2023-12-15", published="rohlik_sales_1D"),
    "departments": Test("walmart", "target", 39, 1, 39, step=7, published="walmart"),
    "restaurants": Test("restaurant", "target", 28, 8, 224, published="restaurant"),
    "pasta": Test("hierarchical_sales_1D", "target", 28, 10, 280, published="hierarchical_sales_1D"),
    "warehouse orders": Test("rohlik_orders_1D", "orders", 61, 5, "2023-05-01", published="rohlik_orders_1D"),
    "fashion": Test("hermes", "target", 52, 1, 52, step=7, published="hermes"),
}
UNSEEN = {                                      # picked by their names, and only opened when the methods were done. What the number is called there does not matter, so it has a name of its own here
    "shop visits": Test("favorita_transactions_1D", "transactions", 28, 10, 280, published="favorita_transactions_1D", column="receipts"),
    "hospital days": Test("hospital_admissions_1D", "target", 28, 20, 560, published="hospital_admissions_1D", column="admissions"),
    "hospital weeks": Test("hospital_admissions_1W", "target", 13, 16, 208, step=7, published="hospital_admissions_1W", column="admissions"),
    "patients": Test("hospital", "target", 12, 4, 48, step=31, published="hospital", column="patients"),
    "road speed": Test("LOOP_SEATTLE_1D", "target", 28, 10, 280, published="LOOP_SEATTLE_1D", column="speed"),
    "road traffic": Test("M_DENSE_1D", "target", 28, 10, 280, published="M_DENSE_1D", column="vehicles"),
    "solar power": Test("solar_1D", "target", 28, 10, 280, published="solar_1D", column="power"),
    "electricity days": Test("ercot_1D", "target", 28, 20, 560, published="ercot_1D", column="load"),
    "electricity weeks": Test("ercot_1W", "target", 13, 20, 260, step=7, published="ercot_1W", column="load"),
    "spending": Test("us_consumption_1M", "target", 12, 10, 120, step=31, published="us_consumption_1M", column="spending"),
    "tourism": Test("australian_tourism", "target", 8, 2, 16, step=92, published="australian_tourism", column="trips"),
}
TESTS |= UNSEEN


def load(test):
    """What does not change about each series, and all of its days in one long table. `left` counts down to 1 on the last day of a series."""
    t = parquet.read_table(FOLDER / f"{test.file}.parquet").to_pandas()
    long, size = [c for c in t if isinstance(t[c].iloc[0], np.ndarray)], t.timestamp.map(len).to_numpy()
    rows = pd.DataFrame({c: np.concatenate(t[c].to_numpy()) for c in long})
    return t.drop(columns=long), rows.assign(who=np.repeat(np.arange(len(t)), size), left=np.concatenate([np.arange(n, 0, -1) for n in size]))


def cut(test, rows, stretch):
    """Which rows are known, and which are to be forecast."""
    if isinstance(test.first, str):
        last = pd.Timestamp(test.first) + pd.Timedelta(days=test.ahead * test.step * (stretch - 1))
        known, ahead = rows.timestamp <= last, (rows.timestamp > last) & (rows.timestamp <= last + pd.Timedelta(days=test.ahead * test.step))
    else:
        start = test.first - (stretch - 1) * test.ahead
        known, ahead = rows.left > start, (rows.left <= start) & (rows.left > start - test.ahead)
    return known.to_numpy(), ahead.to_numpy()


def things(name, facts):
    """What the rows of the sales file are about, one line for each series."""
    text = lambda column, sign="": facts[column].astype(int).map(f"{sign}{{}}".format)
    if name == "supermarkets":
        return pd.DataFrame(dict(store=text("store_nbr"), family=facts.family))
    if name == "drug stores":
        return pd.DataFrame(dict(store=text("Store")))
    if name == "online grocer":
        return pd.DataFrame(dict(item=text("product_unique_id", "P"), warehouse=facts.warehouse))
    if name == "departments":
        return pd.DataFrame(dict(store=text("Store"), department=text("Dept")))
    if name == "pasta":
        return facts.id.str.extract(r"QTY_(?P<brand>B\d+)_(?P<item>\d+)").assign(item=facts.id.str.removeprefix("QTY_"))[["item"]]
    if name == "warehouse orders":
        return pd.DataFrame(dict(warehouse=facts.id))
    if name == "fashion":
        return pd.DataFrame(dict(style=facts.id))
    if name in UNSEEN:
        return pd.DataFrame(dict(store=text("store_nbr", "S"))) if name == "shop visits" else pd.DataFrame(dict(name=facts.id.astype(str)))
    return pd.DataFrame(dict(restaurant=facts.id))


def files(name, test, facts, rows, known, ahead):
    """What a person would put in the folder. Only what the published test calls known in advance goes on after today."""
    rows, past = rows[known | ahead].reset_index(drop=True), known[known | ahead]
    about, who = facts.loc[rows.who].reset_index(drop=True), things(name, facts).loc[rows.who].reset_index(drop=True)
    day = rows.timestamp.dt.strftime("%Y-%m-%d").rename("date")
    each = lambda *columns, by=who, **more: pd.concat([day, by, pd.DataFrame({c: about[c] for c in columns} | more)], axis=1)
    alone = lambda *columns, by=who, **more: pd.concat([by, pd.DataFrame({c: about[c] for c in columns} | more)], axis=1).drop_duplicates(list(by))
    if name == "supermarkets":
        return dict(sales=each(sales=rows.sales)[past], promotions=each(items_on_promotion=rows.onpromotion), stores=alone("city", "state", "type", "cluster", by=who[["store"]]),
                    holidays=pd.DataFrame(dict(date=day, holiday=rows.holiday)).dropna().drop_duplicates(), oil=pd.DataFrame(dict(date=day, oil_price=rows.oil_price))[past].drop_duplicates())
    if name == "drug stores":
        return dict(sales=each(sales=rows.Sales, customers=rows.Customers)[past], stores=alone(store_type=about.StoreType, assortment=about.Assortment, competition_distance=about.CompetitionDistance),
                    calendar=each(open=rows.Open, promo=rows.Promo, state_holiday=rows.StateHoliday, school_holiday=rows.SchoolHoliday))
    if name == "online grocer":
        levels = {f"L{k}_category_name_en": c for k, c in enumerate(("category", "group", "subgroup", "kind"), 1)}
        same = dict(orders="total_orders", holiday="holiday", shops_closed="shops_closed", winter_school_holidays="winter_school_holidays", school_holidays="school_holidays")
        return dict(sales=each(sales=rows.sales, availability=rows.availability)[past],
                    prices=each(price=rows.sell_price_main, discount=rows[[f"type_{k}_discount" for k in range(7)]].max(axis=1).clip(lower=0)),
                    items=alone("name", *levels, by=who[["item"]]).rename(columns=levels),
                    calendar=each(by=who[["warehouse"]], **{c: rows[old] for c, old in same.items()}).drop_duplicates(["date", "warehouse"]))
    if name == "departments":
        same = dict(holiday="IsHoliday", temperature="Temperature", fuel_price="Fuel_Price", cpi="CPI", unemployment="Unemployment") | {f"markdown_{k}": f"MarkDown{k}" for k in range(1, 6)}
        return dict(sales=each(sales=rows.target)[past], stores=alone(type=about.Type, size=about.Size, by=who[["store"]]),
                    features=each(by=who[["store"]], **{c: rows[old] for c, old in same.items()}).drop_duplicates(["date", "store"]))
    if name == "pasta":
        return dict(sales=each(sales=rows.target)[past], items=alone(brand=about.id.str.extract(r"(B\d+)")[0]))
    if name == "warehouse orders":
        ahead_of_time = {c: rows[c] for c in ("holiday", "shops_closed", "winter_school_holidays", "school_holidays")}
        return dict(orders=each(orders=rows.orders)[past], calendar=each(**ahead_of_time),
                    web=each(**{c: rows[c] for c in ("precipitation", "snow", "user_activity_1", "user_activity_2")})[past])
    if name == "fashion":
        return dict(sales=each(sales=rows.target, followed=rows.external)[past], styles=alone("country", "category"))
    if name == "shop visits":
        return dict(visits=each(receipts=rows.transactions)[past], stores=alone("city", "state", "type", "cluster"),
                    holidays=pd.DataFrame(dict(date=day, holiday=rows.holiday)).dropna().drop_duplicates(), oil=pd.DataFrame(dict(date=day, oil_price=rows.oil_price))[past].drop_duplicates())
    if name in UNSEEN:
        return dict(numbers=each(**{test.column: rows.target})[past])
    return dict(visits=each(visitors=rows.target)[past], restaurants=alone(genre=about.air_genre_name, area=about.air_area_name))


def play(name, stretch):
    """The forecast of the brains for one stretch, and what really came. Both are days x series."""
    sys.path.insert(0, str(BRAINS))
    from answering import Forecaster
    from connecting import Data, connect
    from reading import read
    test, began = TESTS[name], time.time()
    facts, rows = load(test)
    known, ahead = cut(test, rows, stretch)
    clock = rows.timestamp[known].max() + pd.Timedelta(days=test.step - 1)
    data = Data(*read(files(name, test, facts, rows, known, ahead), clock))
    n = next(n for n in data.numbers("amount", "level") if n.column in ("sales", "orders", "visitors", test.column))
    brains = Forecaster(data, connect(data), ahead=test.ahead * test.step, **AIM)
    said, who, real = brains.answer(data, n), things(name, facts)[list(n.things)], rows[ahead]
    days = pd.DatetimeIndex(sorted(real.timestamp.unique()))
    said = said.reindex(days).reindex(columns=pd.MultiIndex.from_frame(who) if len(n.things) > 1 else pd.Index(who.iloc[:, 0])).to_numpy()
    came = np.full(said.shape, np.nan)
    came[days.get_indexer(real.timestamp), real.who] = real[test.target]
    # A few series end earlier than the others, so some of their days to forecast lie before today. There it says the recent average.
    lately = rows[known].sort_values("left").groupby("who")[test.target].apply(lambda x: x.head(56 // test.step).mean()).reindex(range(len(facts))).fillna(0)
    said = np.where(np.isnan(said), lately.to_numpy(), said)
    whole = (np.bincount(rows.who[ahead], minlength=len(facts)) == test.ahead) & (np.bincount(rows.who[known], minlength=len(facts)) >= test.ahead)
    return said[:, whole], came[:, whole], brains.picks[n], time.time() - began


def off(said, came):
    """The share missed, day by day and series by series (WAPE), and how far the total is too high or too low."""
    known = ~np.isnan(came)
    return np.abs(said - came)[known].sum() / np.abs(came[known]).sum(), (said - came)[known].sum() / np.abs(came[known]).sum()


def scores():
    """The average over all stretches of each test, and where it would have come between the published ones. Those are not divided by less than 1, which matters for fashion only."""
    published = pd.read_csv(FOLDER / "published.csv")
    for name, test in TESTS.items():
        found = [json.loads(f.read_text()) for f in (SAID / f"{name} {k}.json" for k in range(1, test.stretches + 1)) if f.exists()]
        if found:
            least = min(np.mean([x["size"] for x in found]), 1)
            ours, others = np.mean([x["miss"] for x in found]), published[published.task_name == test.published].set_index("model_name").WAPE.sort_values() / least
            print(f"{name:15} {len(found)} of {test.stretches} stretches  brains {ours:.3f}  better than {(others > ours).sum()} of {len(others)}  best {others.iloc[0]:.3f} ({others.index[0]})"
                  f"  Seasonal Naive {others.get('Seasonal Naive', np.nan):.3f}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    if sys.argv[1:] == ["score"]:
        scores()
    else:
        name, stretch = " ".join(sys.argv[1:-1]), int(sys.argv[-1])
        said, came, tool, seconds = play(name, stretch)
        miss, lean = off(said, came)
        SAID.mkdir(parents=True, exist_ok=True)
        (SAID / f"{name} {stretch}.json").write_text(json.dumps(dict(miss=miss, lean=lean, size=float(np.nanmean(came)), series=said.shape[1], tool=tool, seconds=round(seconds))))
        print(f"{name} {stretch}: miss {miss:.4f}, lean {lean:+.4f}, {said.shape[1]} series, {seconds:.0f} s | {tool}", flush=True)
