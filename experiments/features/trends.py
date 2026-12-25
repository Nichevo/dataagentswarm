"""Does LightGBM get better if it can see how things grow, and what the season will do? On the same six public files.

    python trends.py "drug stores"          a few minutes for each file, or for "drug stores, a quarter ahead". It writes out/trends <name>.json
    python trends.py show

The model in the brains sees averages of the last weeks, the calendar, and what came a year ago. Two things it cannot see at once: how fast something grows, and how much
the season alone will change it between now and then. And trees never say more than what they have seen, so a number that keeps growing is hard for them. So there
are three new families of features. There is also a way to take the season and the growth out before the model learns, and to put them back after.

Which one is best is chosen on three earlier stretches. The two newest stretches are only for the marks.
"""
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import lightgbm
import numpy as np

import finding
from cases import CASES
from features import HELPED, NOW, Features
from sharing import KINDS, MODEL, ROUNDS

OUT = Path(__file__).parent / "out"
GROWS, SEASON, SMOOTH = "how it grows", "the season ahead", "a smooth calendar"
BEFORE = (*NOW, *HELPED)
WAYS = {"as it is in the brains": ((), ()), GROWS: ((GROWS,), ()), SEASON: ((SEASON,), ()), SMOOTH: ((SMOOTH,), ()), "all three": ((GROWS, SEASON, SMOOTH), ()),
        "season and growth taken out": ((), ("season", "growth"))}
LONG = {"drug stores": 91, "supermarkets": 91, "departments": 26, "web shops": 26}         # steps, for the same files further ahead


class Trends(Features):
    """With three more families, and with a guess of what season and growth will do."""

    def __init__(self, *args):
        super().__init__(*args)
        real, w = self.real, self.week
        self.slope = self.so_far(real * np.arange(len(real))[:, None])
        everything = np.zeros(self.things, int)
        ways = [np.arange(self.things), self.groups[-1][0] if len(self.groups) > 1 else everything, everything]
        self.levels = [(g, self.so_far(np.stack([np.bincount(g, row, g.max() + 1) for row in real])), self.so_far(np.stack([np.bincount(g, row, g.max() + 1) for row in self.on]))) for g in ways]
        self.w = w

    def mean(self, level, i, a, b):
        """The average of a group from step a to step b, for each thing that was there. NaN if that is before the files begin."""
        g, total, count = level
        a, b = np.clip(a, 0, self.steps), np.clip(b, 0, self.steps)
        n = count[b, g[i]] - count[a, g[i]]
        return np.where((b - a >= self.w) & (n > 0), (total[b, g[i]] - total[a, g[i]]) / np.maximum(n, 1), np.nan)

    def year(self, level, t, i, h):
        """What came in the same weeks of up to three earlier years, next to the 13 weeks that are the last ones now. Only years of which all of it is known by the end of step t."""
        found = []
        for back in (1, 2, 3):
            y, end = 52 * self.w * back, t + 1
            then, now = self.mean(level, i, t + h - y - self.w, np.minimum(t + h - y + self.w + 1, end)), self.mean(level, i, end - y - 13 * self.w, end - y)
            found.append(np.where((end - y >= 13 * self.w) & (now > 0), then / np.maximum(now, 1e-9), np.nan))
        return found

    def growth(self, level, t, i, weeks):
        """The last weeks against the same weeks a year ago."""
        end, y = t + 1, 52 * self.w
        was = self.mean(level, i, end - y - weeks * self.w, end - y)
        return np.where((end - y - weeks * self.w >= 0) & (was > 0), self.mean(level, i, end - weeks * self.w, end) / np.maximum(was, 1e-9), np.nan)

    def straight(self, t, i, weeks, size):
        """How steep a straight line through the last weeks is, for a year, as a share of the size."""
        n = weeks * self.w
        a = np.maximum(t + 1 - n, 0)
        n = t + 1 - a
        y, ky, k = self.total[t + 1, i] - self.total[a, i], self.slope[t + 1, i] - self.slope[a, i], (a + t) / 2
        return (ky - k * y) / np.maximum(n * (n ** 2 - 1.) / 12, 1) * 52 * self.w / size

    def by_family(self, t, i, h):
        out, size = super().by_family(t, i, h)
        w, then = self.w, self.when[t + h]
        few = lambda x: np.log(np.clip(x, .1, 10))
        out[GROWS] = [few(self.growth(level, t, i, weeks)) for level in self.levels for weeks in (4, 13)] + [self.straight(t, i, weeks, size) for weeks in (8, 13, 26)]
        out[GROWS] += [few(self.mean(level, i, t + 1 - 52 * w, t + 1) / np.maximum(self.mean(level, i, t + 1 - 104 * w, t + 1 - 52 * w), 1e-9)) for level in self.levels]
        years = [self.year(level, t, i, h) for level in self.levels]
        with np.errstate(all="ignore"):
            usual = [np.nanmean(x, axis=0) if len(x) else None for x in years]
        out[SEASON] = [few(x) for x in usual] + [few(x[0]) for x in years]
        day = then.dayofyear.to_numpy() / 365.25 * 2 * np.pi
        out[SMOOTH] = [f(k * day) for k in (1, 2, 3) for f in (np.sin, np.cos)] + [then.month.to_numpy(float), (then.days_in_month - then.day).to_numpy(float), (then.dayofyear.to_numpy() - 359 + 182) % 365 - 182.]
        for name in (GROWS, SEASON, SMOOTH):
            out[name] = np.stack(np.broadcast_arrays(*out[name]), axis=1).astype(np.float32)
        # what season and growth alone would do between now and then. The group counts as much as the thing itself, and only half of the growth is believed
        season = np.nanmean(np.stack([few(np.nan_to_num(x, nan=1.)) for x in usual[1:]]), axis=0)
        grown = np.nan_to_num(few(self.growth(self.levels[1], t, i, 13)))
        out["(season)"], out["(growth)"] = np.exp(np.clip(season, -1.5, 1.5))[:, None], np.exp(np.clip(.5 * grown * h / (52 * w), -.7, .7))[:, None]
        return out, size


def off(s, families, taken, seed, before=BEFORE):
    """How far off the model is on one stretch, if some of what will happen is taken out first and put back after."""
    use = [f for f in ("always", *before, *families) if f in s.x]
    x, ask = np.hstack([s.x[f] for f in use]), np.hstack([s.ask[f] for f in use])
    out, back = np.ones(len(x)), np.ones(len(ask))
    for name in taken:
        out, back = out * s.x[f"({name})"][:, 0], back * s.ask[f"({name})"][:, 0]
    learn = lightgbm.Dataset(x, s.answer / out, weight=s.weight * out, params=dict(max_bin=MODEL["max_bin"], verbose=-1, num_threads=1), free_raw_data=False)
    said = np.mean([np.maximum(lightgbm.train({**MODEL, **kind, "seed": seed}, learn, ROUNDS).predict(ask, num_threads=1), 0) for kind in KINDS.values()], axis=0) * s.size * back
    return float((np.abs(said - s.real).sum() + s.asleep) / s.total)


def one(name):
    began, (plain, _, long) = time.time(), name.partition(", ")
    case = CASES[plain]()
    if long:
        case = replace(case, ahead=LONG[plain])
    finding.Features = Trends
    out, w = dict(name=name, ahead=case.ahead, marks={}), 7 if len(case.y) > 400 else 1
    for back in (4, 3, 2, 1, 0):
        if len(case.y) - (back + 1) * case.ahead < 60 * w + case.ahead:         # there has to be more than a year before it
            continue
        s = finding.Stretch(case, back, examples=finding.EXAMPLES)
        out["marks"][str(back)] = {way: [off(s, *what, seed) for seed in ((0, 1) if back < 2 else (0,))] for way, what in WAYS.items()}
        print(name, back, {way: f"{np.mean(v):.4f}" for way, v in out["marks"][str(back)].items()}, f"{time.time() - began:.0f} s", flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / f"trends {name}.json").write_text(json.dumps(out, indent=1))


def show():
    files = [json.loads(f.read_text()) for f in sorted(OUT.glob("trends *.json"))]
    for title, backs in (("The three earlier stretches, to choose on", "432"), ("The two newest stretches, only for the marks", "10")):
        there = [f for f in files if any(b in f["marks"] for b in backs)]                    # the shortest file has no earlier stretches if it has to look far ahead
        average = {way: np.array([np.mean([np.mean(f["marks"][b][way]) for b in backs if b in f["marks"]]) for f in there]) for way in WAYS}
        first, *others = WAYS
        print(f"{title}. How much smaller the miss got, in percent of it\n\n{'':32}{'now':>8}" + "".join(f"{way:>29}" for way in others))
        for k, f in enumerate(there):
            print(f"{f['name']:32}{100 * average[first][k]:>7.2f}%" + "".join(f"{100 * (1 - average[way][k] / average[first][k]):>+29.1f}" for way in others))
        print(f"{'average':40}" + "".join(f"{100 * np.mean(1 - average[way] / average[first]):>+29.1f}" for way in others) + "\n")


if __name__ == "__main__":
    show() if sys.argv[1] == "show" else [one(name) for name in sys.argv[1:]]
