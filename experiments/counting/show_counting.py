"""Everything that is counted, measured and looked ahead for one made-up company, in words.

    python show_counting.py 21
"""
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "any-data"))
from ahead import Weeks, achieved, enough, outlook
from connecting import Data
from counting import YEARS, Counter
from factory import make
from measuring import boxes, cubic, sizes
from reading import read

warnings.filterwarnings("ignore")


def by_week(rows, when, week, value="units"):
    at = np.searchsorted(week, rows[when], "right") - 1
    return rows.groupby([week[at], "sku"])[value].sum().unstack(fill_value=0).reindex(week, fill_value=0)


def look(files):
    """From the files to the counts, the sizes and the next eight weeks."""
    data = Data(*read(files))
    t, week = data.tables, data.tables["containers"].dates
    orders, facts, plan = t["orders"].rows, t["items"].rows.set_index("sku"), t["production"]
    gone, there = orders.dropna(subset=["shipped"]), orders.dropna(subset=["arrived"])
    sent, teu = by_week(gone, "shipped", week), pd.Series(t["containers"].numbers["teu"][:, 0], week)
    size = sizes(t["items"], sent, teu)
    box, names = boxes(size, sent, teu), size.volume.index
    wide = lambda x, rows=week: x.reindex(columns=names).reindex(rows).fillna(0).to_numpy(float)
    items = lambda g, column: pd.DataFrame(np.nan_to_num(g.numbers[column]), g.dates, g.things).T.groupby(level=1).sum().T           # all places together
    longer, at = plan.table("planned").index, lambda c: np.searchsorted(week, there[c], "right")
    weeks = Weeks(plan=wide(plan.table("planned"), longer), made=wide(plan.table("made"), longer), ordered=wide(by_week(orders, "ordered", week)), sent=wide(sent), sold=wide(items(t["sales"], "units")), held=wide(items(t["stock"], "on_hand")),
                  coming=np.cumsum(wide(sent) - wide(by_week(there, "arrived", week)), axis=0), teu=teu.to_numpy(), now=len(week) - 1, trip=round(float(np.mean(at("arrived") - at("shipped")))),
                  groups={"everything": np.zeros(len(names), int), **{c: pd.factorize(facts[c].reindex(names))[0] for c in ("line", "family")}, "item": np.arange(len(names))})
    way = achieved(weeks)
    held = pd.Series(weeks.held[-1], names)
    return SimpleNamespace(data=data, counted=Counter(data).everything(), size=size, box=box, weeks=weeks, way=way, held=held, m3=cubic(size, held), looks={x.what: x for x in outlook(weeks, size, box, way)})


def main():
    here = look(make(int(sys.argv[1]) if len(sys.argv) > 1 else 21)[0])
    c, size, box = here.counted, here.size, here.box

    def show(title, what, file, column, by=""):
        x = c[(c["what"] == what) & (c.file == file) & (c.column == column) & (c.by == by)]
        table = x.pivot_table("value", "group", "years", "first", dropna=False).reindex(columns=YEARS)
        print(f"\n{title}\n{'':14}{'now':>12}{'a year ago':>12}{'5 years ago':>12}")
        for group, row in table.iterrows():
            print(f"{group or 'all':14}" + "".join(f"{'-' if np.isnan(v) else format(v, ',.0f'):>12}" for v in row))
    show("Items that sold in the last four weeks", "different", "sales", "sku", "store")
    show("Pieces in stock", "sum", "stock", "on_hand", "place")
    show("Orders that have not left the factory yet, in pieces", "open: not shipped", "orders", "units")
    show("Of those, past the promised date", "late: not shipped", "orders", "units")
    print(f"\nSizes: {'; '.join(size.how + size.asks)}")
    print(f"Stock: {here.m3[0]:,.0f} m3 of goods, of which {100 * here.m3[1]:.0f}% had to be guessed. A building needs more, for the aisles and the racks")
    print(f"A container (TEU) really holds {box.each:,.0f} {'m3' if box.limit == 'room' else 'kilos'}")
    print("\nThe next eight weeks")
    for x in here.looks.values():
        print(f"{x.what}: {x.value:,.0f}, usually between {x.low:,.0f} and {x.high:,.0f}. In the last eight weeks or now {x.now:,.0f}")
        for r in x.inputs.itertuples():
            print(f"    {r.input:22} from {r.low:12,.2f} to {r.high:12,.2f}: {r.at_low:10,.0f} to {r.at_high:10,.0f}")
    made = here.looks["TEU"].values["made of the plan"]
    print(f"\n{100 * made:.0f}% of the plan is really made, with a share for each {here.way}. The open orders stop growing at {100 * enough(here.looks['open orders']):.0f}%")


if __name__ == "__main__":
    main()
