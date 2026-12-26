"""Map checker: does the stock add up, week by week, in every place?

Reads   reading, recipes, and the files that the Mapper chose, straight from their rows
Writes  map_checked: how well it adds up in each place
        gaps: the weeks in which the most is missing or too much
Cares   about what the Mapper would rather not hear

It does its own sums, and only takes over which column is what. A gap is a stocktake, a theft, a delivery that nobody wrote down, or a mistake in a file. If there are only a
few of them it asks about the largest, because then the rest shows that the map is right.
"""
import numpy as np
import pandas as pd

WORTH = .25                                     # a gap is worth a line if it is more than this share of what goes through in four weeks
MOST, FEW = 50, .02                             # lines, and the share of all weeks that can have a gap before it is no longer strange


def work(run):
    r = {x.what: (x.file, x.column) for x in run.read("reading").itertuples()}
    if not r:
        return
    begin, all_ = run.today + pd.Timedelta(days=1), []
    stock = by_week(run, r, "stock", begin).groupby(["item", "place", "week"]).value.last().unstack().sort_index(axis=1)
    stock = stock.reindex(columns=range(int(stock.columns.min()), 0)).ffill(axis=1).fillna(0)
    t = run.table(r["moves"][0]).rows
    dates, pieces = run.table(r["moves"][0]).stages(), pd.to_numeric(t[r["pieces"][1]], errors="coerce").fillna(0)
    text = lambda what, other: t[r[what][1]].astype(object).astype(str) if what in r else pd.Series(other, t.index)
    week = lambda c: (t[c] - begin).dt.days // 7
    here = stock.index.get_level_values(1)[0] if "place" not in r else ""
    all_.append(pd.DataFrame(dict(item=text("item column", ""), place=text("to", here), week=week(dates[-1]) + int(r["lag"][1]), value=pieces)))
    if "leaves" in r:
        all_.append(pd.DataFrame(dict(item=text("item column", ""), place=text("from", ""), week=week(dates[int(r["leaves"][1].split()[-1])]), value=-pieces)))
    if "sold" in r:
        all_.append(by_week(run, r, "sold", begin).assign(value=lambda x: -x.value))
    if "made" in r:
        made = by_week(run, r, "made", begin)
        used = made.merge(run.read("recipes"), left_on="item", right_on="into")
        later = min((1, 0), key=lambda k: missing(stock, [*all_, made.assign(week=made.week + k), pd.DataFrame(dict(item=used.part, place=used.place, week=used.week, value=-used.value * used.much))]).abs().sum().sum())
        all_ += [made.assign(week=made.week + later), pd.DataFrame(dict(item=used.part, place=used.place, week=used.week, value=-used.value * used.much))]
    gap = missing(stock, all_)
    took = (t[dates[-1]] - t[dates[0]]).dt.days
    first = int((t[dates[0]].min() - begin).days + min(took.max(), 2 * took.quantile(.9))) // 7 + 2                         # what was ordered before the file begins is not in it
    gap = gap.loc[:, max(first, gap.columns.min()):]
    flow = pd.concat(all_).query("value > 0 and week >= @gap.columns.min()").groupby(["item", "place"]).value.sum().reindex(gap.index).fillna(0) / max(gap.shape[1], 1)
    size = gap.abs().div(np.maximum(4 * flow, 1), axis=0)
    fine = 1 - gap.abs().sum(axis=1).groupby(level=1).sum() / np.maximum(flow.groupby(level=1).sum() * gap.shape[1], 1e-9)
    run.write("map_checked", [(p, max(v, 0), gap.shape[1]) for p, v in fine.items()])
    large = size.stack().loc[lambda x: x > WORTH].sort_values(ascending=False)
    lines = [(i, p, begin + pd.Timedelta(days=7 * int(w)), gap.loc[(i, p), w], v) for (i, p, w), v in large.head(MOST).items()]
    run.write("gaps", lines)
    if lines and len(large) <= FEW * gap.size:
        item, place, day, much, _ = lines[0]
        where = f" in {place}" if "place" in r else ""
        run.ask("Map checker", r["stock"][0], f"In {r['stock'][0]}, {item}{where} has {abs(much):,.0f} {'more' if much > 0 else 'less'} in the week of {day.day} {day:%b %Y} than the other files explain. Was it counted again, or is something missing in a file?")


def by_week(run, r, what, begin):
    """The rows of a file as item, place, week (the last one is -1) and value."""
    t = run.table(r[what][0])
    column = lambda family: next((c for c in t.columns("thing") if family in r and run.family(t.name, c) == r[family][1]), None)
    place = column("place")
    out = pd.DataFrame(dict(item=t.rows[column("item")].astype(object).astype(str), place=t.rows[place].astype(object).astype(str) if place else "", week=(t.rows[t.columns("when")[0]] - begin).dt.days // 7,
                            value=pd.to_numeric(t.rows[r[what][1]], errors="coerce")))
    return out[(out.week < 0) & out.value.notna()]


def missing(stock, flows):
    """What the stock went up by, minus everything that came in and went out."""
    x = pd.concat(flows).dropna().groupby(["item", "place", "week"]).value.sum().unstack().reindex(index=stock.index, columns=stock.columns).fillna(0)
    return stock.diff(axis=1).iloc[:, 1:] - x.iloc[:, 1:]
