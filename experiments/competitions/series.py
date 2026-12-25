"""M3 and M4: short series of all kinds, per year, quarter or month. Every series stands for itself, so there is no calendar and nothing that they share. The brains do it alone.

    python download.py series
    python series.py m3 yearly          or quarterly or monthly. Writes what came out to files/series
    python series.py m4 monthly 0       the first 5,000 of the monthly ones, and so on. Without the 10% that was used while the brains were made
    python series.py score

The M4 is part of what the ready-made model was trained on (https://huggingface.co/amazon/chronos-3-tiny), so there it may not be used. The M3 is not on that list.
"""
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from download import FILES

FOLDER = FILES / "series"
AHEAD, SEASON = dict(yearly=6, quarterly=8, monthly=18), dict(yearly=1, quarterly=4, monthly=12)
DATES = dict(yearly=("YS", 365.25), quarterly=("QS", 91.3), monthly=("MS", 30.44))
SOME, LONGEST = 5000, 240                       # series at once, and steps of history
WINNER = dict(m3=("Theta", 13.35), m4=("ES-RNN", 11.76))          # from what was published for each kind. The M3 counts every forecast the same, and the M4 every series


def read(name, each):
    """The past of each series, and what came next."""
    series = pd.read_parquet(FOLDER / f"{'monash_m3' if name == 'm3' else name}_{each}.parquet", columns=["target"]).target.map(lambda x: np.asarray(x, float)).tolist()
    if name == "m4":
        series = [series[k] for k in np.random.default_rng(0).permutation(len(series))[round(.1 * len(series)):]]
    return [x[:-AHEAD[each]] for x in series], np.stack([x[-AHEAD[each]:] for x in series])


def smape(said, came):
    return 200 * np.abs(said - came) / (np.abs(said) + np.abs(came))


def naive2(x, each):
    """The simple method that both competitions compared with: the last value again and again, with the season put back in if there is one."""
    m, ahead = SEASON[each], AHEAD[each]
    if m > 1 and len(x) >= 3 * m:
        d = x - x.mean()
        r = np.array([(d[k:] * d[:-k]).sum() for k in range(1, m + 1)]) / (d ** 2).sum()
        if abs(r[-1]) > 1.645 * np.sqrt((1 + 2 * (r[:-1] ** 2).sum()) / len(x)):
            weights = np.r_[.5, np.ones(m - 1), .5] / m
            ratio, first = x[m // 2:len(x) - m // 2] / np.convolve(x, weights, "valid"), m // 2
            season = np.array([ratio[(first + np.arange(len(ratio))) % m == k].mean() for k in range(m)])
            season /= season.mean()
            return x[-1] / season[(len(x) - 1) % m] * season[(len(x) + np.arange(ahead)) % m]
    return np.full(ahead, x[-1])


def play(name, each, part):
    sys.path.insert(0, str(Path(__file__).parents[1] / "any-data"))
    from answering import MODELS, TOGETHER, Forecaster
    from connecting import Data, connect
    from reading import read as understand
    began, (past, came), (code, days) = time.time(), read(name, each), DATES[each]
    past, came, far = past[part * SOME:(part + 1) * SOME], came[part * SOME:(part + 1) * SOME], AHEAD[each] * days
    dates = pd.date_range(end="2000-01-01", periods=min(max(map(len, past)), LONGEST), freq=code)
    rows = pd.concat([pd.DataFrame({"when": dates[-min(len(x), LONGEST):], "what": f"N{i}", "value": x[-LONGEST:]}) for i, x in enumerate(past)], ignore_index=True)
    data = Data(*understand({name: rows.astype({"when": str, "value": str})}))
    ready_made = set(MODELS) - {TOGETHER}
    brains = Forecaster(data, connect(data), ahead=round(far) + (3 if far > 100 else 0), each_step=True, allowed=lambda method, about: name != "m4" or method not in ready_made)
    number = data.numbers("amount", "level")[0]
    said = brains.answer(data, number).reindex(columns=[f"N{i}" for i in range(len(past))]).to_numpy().T[:, :AHEAD[each]]
    simple = np.stack([naive2(x, each) for x in past])
    pd.DataFrame(dict(brains=smape(said, came).mean(1), naive=smape(simple, came).mean(1))).to_csv(FOLDER / f"said {name} {each} {part}.csv", index=False)
    print(f"{name} {each} {part}: {len(past)} series  naive {smape(simple, came).mean():.2f}  brains {smape(said, came).mean():.2f}  {time.time() - began:.0f} s | {brains.picks[number]}", flush=True)


def scores():
    for name, (who, best) in WINNER.items():
        found = sorted(FOLDER.glob(f"said {name} *.csv"))
        if found:
            of = pd.concat([pd.read_csv(f).assign(each=f.stem.split()[2]) for f in found])
            counts = of.each.map(AHEAD) if name == "m3" else np.ones(len(of))
            naive, brains = (np.average(of[c], weights=counts) for c in ("naive", "brains"))
            print(f"{name}  {len(of):6} series  naive {naive:.2f}  brains {brains:.2f}  the winner {best} ({who})   " + "  ".join(f"{k} {v:.2f}" for k, v in of.groupby("each").brains.mean().items()))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    if sys.argv[1:] == ["score"]:
        scores()
    else:
        play(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)
