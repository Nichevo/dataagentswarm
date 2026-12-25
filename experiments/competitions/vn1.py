"""VN1, sales of 15,053 products in warehouses of clients: the next 13 weeks. The recipe was fixed on four earlier stretches, and used once on the real one.

    python vn1.py practice       the four earlier stretches. This never opens the file with the outcome
    python vn1.py final          writes files/vn1_forecast.csv. Neither does this
    python vn1.py brains         the brains of ../any-data do it alone, from one CSV file with sales. Writes files/vn1_brains.csv. About four minutes
    python vn1.py earlier        and the same on the four earlier stretches. Or on one of them, with its day behind it
    python vn1.py score          compares them with what was sold, and with the best five teams
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from download import ARCHIVES, FILES
from learning import Seen, examples, learn, tell

FOLDER = FILES / "vn1" / ARCHIVES["vn1"]
KEYS, AHEAD = ["Client", "Warehouse", "Product"], 13
PRACTICE = ["2023-01-02", "2023-04-03", "2023-07-03", "2023-10-02"]                        # the last day that was known
MODELS = [dict(objective="quantile", alpha=.55), dict(objective="quantile", alpha=.6), dict(objective="tweedie", tweedie_variance_power=1.5),
          dict(objective="quantile", alpha=.55, num_leaves=255), dict(objective="tweedie", tweedie_variance_power=1.3, num_leaves=255)]


def read(what, phases=(0, 1)):
    return pd.concat([pd.read_csv(FOLDER / f"Phase {p} - {what}.csv").set_index(KEYS) for p in phases], axis=1)


def score(forecast, real):
    """The score of the competition: the miss plus the lean."""
    e = forecast - real
    return np.abs(e).sum() / real.sum(), e.sum() / real.sum()


def forecast(sales, price, things, dates):
    """The average of five models, and what comes out if it is put right with a forecast of each client and of the total."""
    t, week = len(sales) - 1, lambda t: (dates[0] + pd.Timedelta(weeks=int(t))).isocalendar()[1]
    code = lambda *by: things.groupby(list(by), sort=False).ngroup().to_numpy()
    client, product, place, everything = code("Client"), code("Client", "Product"), code("Client", "Warehouse"), np.zeros(len(things), int)
    begun = lambda x: np.where(np.cumsum(x > 0, 0) > 0, x, np.nan)                          # before the first sale nothing is known
    seen = Seen(begun(sales), dict(all=everything, client=client, product=product, place=place), week, price=price)
    learned_from = examples(seen, t, AHEAD)
    items = np.mean([tell(learn(learned_from, **m), seen, t, AHEAD) for m in MODELS], 0)

    levels = [product, place, client, everything]
    totals = begun(np.hstack([np.stack([np.bincount(c, row, c.max() + 1) for row in sales]) for c in levels]))
    owner = np.concatenate([pd.Series(client).groupby(c).first().to_numpy() for c in levels[:3]] + [[0]])
    seen = Seen(totals, dict(all=np.zeros(totals.shape[1], int), client=owner), week)
    of_totals = tell(learn(examples(seen, t, AHEAD), power=.5), seen, t, AHEAD)
    clients = of_totals[:, -1 - (client.max() + 1):-1].sum(0) / np.maximum(np.bincount(client, items.sum(0)), 1e-9)
    total = of_totals[:, -1].sum() / items.sum()
    return items, items * np.clip((clients[client] + total) / 2, .5, 2)


def brains(sales):
    """The brains get the sales of each week as text, from the first sale on, and nothing else."""
    sys.path.insert(0, str(Path(__file__).parents[1] / "any-data"))
    from answering import Forecaster
    from connecting import Data, connect
    from reading import read as understand
    sold, who = sales.to_numpy(float).T, sales.index.to_frame(index=False).astype(str)
    week, item = np.nonzero(np.cumsum(sold > 0, 0) > 0)
    rows = who.iloc[item].reset_index(drop=True).assign(week=np.asarray(sales.columns)[week], units=sold[week, item].astype(int).astype(str))
    data = Data(*understand({"sales": rows}))
    number = data.numbers("amount", "level")[0]
    f = Forecaster(data, connect(data), ahead=7 * AHEAD)
    said = f.answer(data, number).reindex(columns=pd.MultiIndex.from_frame(who[list(number.things)])).fillna(0)
    print(f"They chose: {f.picks[number]}")
    return pd.DataFrame(said.to_numpy()[:AHEAD].T, sales.index, [str(day.date()) for day in said.index[:AHEAD]])


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "practice"
    sales, price = read("Sales"), read("Price")
    things, dates = sales.index.to_frame(index=False), pd.DatetimeIndex(sales.columns)
    Y, P = sales.to_numpy(float).T, price.to_numpy(float).T
    say = lambda name, m, b: print(f"{name:44} {100 * (m + abs(b)):6.2f}%   miss {100 * m:6.2f}   lean {100 * b:+6.2f}", flush=True)
    if what == "practice":
        for day in PRACTICE:
            t = dates.get_loc(day)
            for name, f in zip(("the average of five models", "and put right with the totals"), forecast(Y[:t + 1], P[:t + 1], things, dates)):
                say(f"{day} {name}", *score(f, Y[t + 1:t + 1 + AHEAD]))
    elif what == "final":
        days = [str((dates[-1] + pd.Timedelta(weeks=h)).date()) for h in range(1, AHEAD + 1)]
        for name, f in zip(("vn1_without_the_last_step.csv", "vn1_forecast.csv"), forecast(Y, P, things, dates)):
            pd.DataFrame(f.T, sales.index, days).to_csv(FILES / name)
    elif what == "brains":
        brains(sales).to_csv(FILES / "vn1_brains.csv")
    elif what == "earlier":
        for day in sys.argv[2:] or PRACTICE:
            t = dates.get_loc(day)
            say(f"{day} the brains", *score(brains(sales.iloc[:, :t + 1]).to_numpy().T, Y[t + 1:t + 1 + AHEAD]))
            say(f"{day} repeating the last week", *score(np.repeat(Y[t:t + 1], AHEAD, 0), Y[t + 1:t + 1 + AHEAD]))
    else:
        real = read("Sales", (2,))
        ours = [f for name in ("vn1_forecast.csv", "vn1_without_the_last_step.csv", "vn1_brains.csv") if (f := FILES / name).exists()]
        for file in (*sorted((FOLDER / "Top 5 forecasts").glob("*.csv")), *ours):
            f = pd.read_csv(file).set_index(KEYS).reindex(real.index)
            say(file.stem, *score(f.to_numpy(float), real.to_numpy(float)))
        say("repeating the last week", *score(np.repeat(Y[-1:].T, AHEAD, 1), real.to_numpy(float)))
