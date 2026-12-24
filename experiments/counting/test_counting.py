"""Counts, m3, containers, missed production and open orders, on made-up companies whose truth is known.

    python test_counting.py --seeds 21 22 23            each company is looked at four times, half a year apart
"""
import argparse
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from ahead import enough
from counting import YEARS
from factory import AHEAD, STORES, make
from measuring import ROOM
from show_counting import look

warnings.filterwarnings("ignore")


def truth(true):
    """The same counts, straight from the company and not from its files."""
    T, out = true.today, {}
    for years in YEARS:
        w = T - round(years * 365.25 / 7)
        if w < 3:
            continue
        four, held = true.sold[w - 3:w + 1].sum(0), true.held[w]
        out["different", "sales", "sku", "", "", years], out["sum", "sales", "units", "", "", years] = (four.sum(0) > 0).sum(), four.sum()
        out["different", "stock", "sku", "", "", years], out["sum", "stock", "on_hand", "", "", years] = (held.sum(0) > 0).sum(), held.sum()
        out["sum", "containers", "teu", "", "", years] = true.teu[w - 3:w + 1].sum()
        for k, place in enumerate([*STORES, "Warehouse"]):
            if k < len(STORES) and true.on[w - 3:w + 1, k].any():
                out["different", "sales", "sku", "store", place, years], out["sum", "sales", "units", "store", place, years] = (four[k] > 0).sum(), four[k].sum()
            if held[k].sum() > 0:
                out["different", "stock", "sku", "place", place, years], out["sum", "stock", "on_hand", "place", place, years] = (held[k] > 0).sum(), held[k].sum()
        book = true.orders[(true.orders.w <= w) & ((true.orders.out < 0) | (true.orders.out > w))]
        out["open: not shipped", "orders", "rows", "", "", years], out["open: not shipped", "orders", "units", "", "", years] = len(book), book.units.sum()
        out["late: not shipped", "orders", "units", "", "", years] = book.units[book.w + 10 < w].sum()
    return out


def one(seed, back):
    files, true = make(seed, back)
    here, T = look(files), true.today
    got = {tuple(k): v for *k, v in here.counted[["what", "file", "column", "by", "group", "years", "value"]].itertuples(index=False)}
    right = {k: got.get(k) == v for k, v in truth(true).items()}
    size, box, weeks, looks, (m3, guessed) = here.size, here.box, here.weeks, here.looks, here.m3
    volume, held = pd.Series(true.volume, true.sku), pd.Series(true.held[T].sum(0), true.sku)
    after = slice(T + 1, T + AHEAD + 1)
    really = {"TEU": true.teu[after].sum(), "open orders": true.open[T + AHEAD].sum(), "m3 in stock": (true.held[T + AHEAD].sum(0) * true.volume).sum()}
    roof = float(weeks.next(weeks.plan, weeks.now) @ (size.volume / ROOM if box.limit == "room" else size.weight / 28230).to_numpy())            # all of the plan is made, and every container is filled to the last corner
    out = [dict(seed=seed, back=back, what=x.what, said=x.value, low=x.low, high=x.high, at_plan=x.calculate(**x.values | {"made of the plan": 1.}), the_sum=x.calculate(**x.values), plain=roof if x.what == "TEU" else np.nan, now=x.now,
                real=really[x.what], how=x.how, first=x.inputs.input[0], second=x.inputs.input[1]) for x in looks.values()]
    made_of = looks["TEU"].values["made of the plan"]
    marks = dict(seed=seed, back=back, counts=len(right), right=sum(right.values()), wrong=[k for k, v in right.items() if not v][:3], m3=m3, m3_real=float((held * volume).sum()), guessed=guessed,
                 piece=("single piece" in " ".join(size.how)) == true.by_piece, limit=(box.limit == "weight") == true.heavy, mistakes=((size.guessed == "a mistake").reindex(true.sku) == (true.wrong & ~true.missing)).all(),
                 read_right=float(np.abs(size.volume.reindex(true.sku).to_numpy() / true.volume - 1)[(size.guessed.reindex(true.sku) == "").to_numpy()].max()),
                 guess_off=float(np.abs(size.volume.reindex(true.sku).to_numpy() / true.volume - 1)[(size.guessed.reindex(true.sku) != "").to_numpy()].mean()),
                 share=made_of, share_by=here.way, share_real=true.made[after].sum() / true.plan[after].sum(), enough=enough(looks["open orders"]))
    return marks, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument("--backs", type=int, nargs="+", default=[0, 26, 52, 78])
    args = parser.parse_args()
    both = [one(seed, back) for seed in args.seeds for back in args.backs]
    m, o = pd.DataFrame([a for a, _ in both]), pd.DataFrame([r for _, rows in both for r in rows])
    print(f"Counts and sums that are exactly right: {m.right.sum()} of {m.counts.sum()}", [w for w in m.wrong if w][:3])
    print(f"m3 in stock: {100 * (m.m3 / m.m3_real - 1).abs().mean():.1f}% off on average, {100 * (m.m3 / m.m3_real - 1).abs().max():.1f}% at most. {100 * m.guessed.mean():.0f}% of it had to be guessed, and a guessed size is {100 * m.guess_off.mean():.0f}% off")
    print(f"Piece or carton: {m.piece.sum()} of {len(m)}. Room or weight: {m.limit.sum()} of {len(m)}. Exactly the sizes with a mistake: {m.mistakes.sum()} of {len(m)}. A size that was read is at most {100 * m.read_right.max():.1f}% off")
    print(f"Made of the plan: {100 * (m.share - m.share_real).abs().mean():.1f} points off. Whoever says 100% is {100 * (1 - m.share_real).abs().mean():.1f} off. A share for each {m.share_by.value_counts().to_dict()}")
    for what, r in o.groupby("what", sort=False):
        off = lambda c: 100 * (r[c] - r.real).abs().sum() / r.real.sum()
        print(f"{what}, eight weeks ahead: {off('said'):.1f}% off. The sum alone {off('the_sum'):.1f}%, if all of the plan were made {off('at_plan'):.1f}%" + (f", with containers filled to the last corner too {off('plain'):.1f}%" if what == "TEU" else "") + f", as it is now {off('now'):.1f}%"
              + f". Leans {100 * (r.said.sum() / r.real.sum() - 1):+.1f}%. Between low and high: {((r.low <= r.real) & (r.real <= r.high)).sum()} of {len(r)}, and the range is {100 * ((r.high - r.low) / r.said).median():.0f}% wide. Used {r.how.value_counts().to_dict()}. Matters most: {r['first'].value_counts().to_dict()}")
    if Path("out").exists():
        m.to_pickle(f"out/marks-{args.seeds[0]}.pkl"), o.to_pickle(f"out/looks-{args.seeds[0]}.pkl")
    return m, o


if __name__ == "__main__":
    main()
