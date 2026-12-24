"""Everything that the brains find out about a planning system in one run, and the numbers behind each chart."""
import numpy as np
import pandas as pd

from advising import did_it_work, recommend, review
from comparing import marks
from connecting import Data, connect
from doubting import doubt
from expecting import forecasts, will_happen
from guarding import too_far
from explaining import came_in, labels_of, measures, reasons, remembers, who_and_when, why_empty
from planning import facts_about, learn, place_of
from reading import read
from replaying import best_safety, lines_for, past_of, replay
from sensitivity import one_at_a_time
from slicing import crossed, cube, differs_most
from tracking import Run, moved

INPUTS = {"safety": ("The safety stock", .75, 1.25, "25%"), "forecast": ("The forecast", .9, 1.1, "10%"), "error": ("How far off the forecast is", .75, 1.25, "25%"), "late": ("How late trucks are", 0, 2, "never, or twice as late"),
          "short": ("Shortages at the warehouse", 0, 1, "none, or as now"), "truck": ("How long a trip takes", -1, 1, "one week"), "size": ("The size of a case", .5, 2, "half, or double"), "often": ("The time between trucks", 1, 2, "as now, or double")}


class Findings:
    """Everything that goes on the page, worked out once. Without `full`, it is only what the next run needs to compare itself with."""

    def __init__(self, files, goal=.98, full=True, before=None, limits=None):                            # `before` is the last run
        self.given, self.goal = files, goal
        files, self.doubts = doubt(files)                                                   # first the mistakes, so that nothing leans on them
        self.tables, today = read(files)
        self.data, self.learned = Data(self.tables, today), learn(self.tables)
        self.found = connect(self.data)
        self.past = past = past_of(self.data, self.found, self.learned)
        self.rows, self.rule, _ = self.learned.rules["sells"]
        self.item, self.place = past.things.iloc[:, 1 - place_of(self.learned.sheet.rows)].to_numpy(), past.things.iloc[:, place_of(self.learned.sheet.rows)].to_numpy()
        self.size, self.count, self.date = past.wanted.mean(axis=1), len(past.dates), self.learned.sheet.dates[0]
        self.doubts = self.with_plan()
        self.week, self.every = ("month", 3) if self.learned.step > 20 else ("week", 4)
        self.labels, self.numbers = labels_of(self.data, self.learned), measures(self.learned, past)
        self.corners = crossed(self.labels, self.item)                                       # two names at once, such as snacks in the north
        self.different = {k: who_and_when(k, *self.numbers[k], self.labels | self.corners, self.item) for k in ("forecast", "sent", "late")}
        told = [(r["label"], r["who"], r["first"], r["value"] - 1) for r in before.findings.to_dict("records") if r["what"] == "sold"] if before else ()
        self.moved = moved(pd.DataFrame(past.wanted.T, past.dates), self.labels, told=told)
        self.guesses, self.best, tried, *_, self.method = forecasts(self.data, self.found, self.learned, past, used=before.used if before else None, over=[d for d in self.different["forecast"] if not d.open])
        self.off = marks(tried).set_index("forecast")["off"] if tried else None
        self.waiting = self.wait(before, limits) if before else []
        self.after = will_happen(self.learned, past, self.guesses[self.best])
        if not full:
            return
        self.lean = np.ones(past.sold.shape)
        for d in self.different["forecast"]:
            self.lean[d.rows, d.first:d.last + 1] *= d.value / d.rest
        self.causes, _ = why_empty(self.learned, past, 1 / self.lean)
        self.now = replay(self.learned, past)
        numbers, _ = facts_about(self.learned.sheet, self.tables, self.rows)
        facts = self.labels | {k: a.sum(axis=1) / np.maximum(b.sum(axis=1), 1e-9) for k, (a, b) in self.numbers.items() if k in ("forecast", "late", "sent")} | numbers | {f"{k} in weeks of sales": v / self.size for k, v in numbers.items()}
        self.why = reasons(past.stock.mean(axis=1) / self.size, facts, self.item)
        self.advice, self.total = review(self.learned, past, recommend(self.learned, past, self.different), self.labels, goal)

    def with_plan(self):
        """The doubts, with the numbers of a list that the plan does not go by. What the plan does is put in the copy, so that everything goes by the same number."""
        out = self.doubts.astype({"value": object, "better": object})
        for source, row, says, does in self.rule.other:
            name, column = source.split(".", 1)
            t = next(t for t in self.tables if t.name == name)
            things, who = t.columns("thing"), {str(self.item[row]), str(self.place[row])}
            for line in t.rows.index[[set(x) <= who for x in t.rows[things].astype(str).to_numpy()]]:
                t.rows.loc[line, column] = does
                about = ", ".join(t.rows.loc[line, things].astype(str))
                known = out.index[(out["file"] == name) & (out["about"] == about) & (out["column"] == column)]
                at = known[0] if len(known) else out.index.max() + 1 if len(out) else 0
                if not len(known):
                    out.loc[at] = dict(file=name, line=line, about=about, column=column, value=None if says != says else says, better=None, sure=0., kind="number", why="the plan does something else", part=self.size[row] / self.size.sum())
                if str(out.at[at, "value"]) in (f"{does:g}", str(does)):                 # it looked odd, but the plan goes by it as well
                    out = out.drop(index=at)
                    continue
                out.at[at, "better"], out.at[at, "sure"], out.at[at, "why"] = does, .95, out.at[at, "why"] + f", and the plan itself goes by {does:g}"
        return out.sort_values("part", ascending=False, ignore_index=True, kind="stable")

    def news(self, before):
        """The rows about which there is news, so that it is no surprise if the brains now expect something else."""
        out, lately = np.zeros(len(self.past.things), bool), before.date - pd.Timedelta(weeks=8)
        for m in self.moved:
            out[m.rows] |= m.open
        for d in self.different["forecast"]:                                                # a forecast that began or stopped to be wrong
            out[d.rows] |= self.past.dates[d.first] >= lately or not d.open and self.past.dates[d.last] >= lately
        return out

    def wait(self, before, limits=None):
        """What is expected now, next to what was expected last time for the same weeks. If it moved too far and there is no news about it, the old number stays until a person has looked."""
        then, guess, dates = before.ahead[before.ahead.about == "sold"], self.guesses[self.best], self.learned.sheet.dates
        both = [i for i in range(guess.shape[1]) if dates[i] in set(then.date)]
        if not both:
            return []
        old = then[then.date.isin(dates[both])].groupby(before.names).value.sum().reindex(pd.MultiIndex.from_frame(self.past.things)).to_numpy()
        new, unknown = guess[:, both].sum(axis=1), np.isnan(old)
        found = too_far(np.where(unknown, new, old), new, self.labels, unknown | self.news(before), limits)
        for _, _, change, rows in found:
            guess[rows] /= 1 + change
        return found

    def run(self):
        """What the next run needs to know about this one."""
        when, rows = self.past.dates, []
        for d in [d for found in self.different.values() for d in found]:
            rows.append(dict(what=d.measure, label=d.label, who=str(d.who), first=when[d.first], last=when[d.last], value=d.value, usual=d.rest, open=d.open))
        for m in self.moved:
            rows.append(dict(what="sold", label=m.label, who=str(m.who), first=m.first, last=when[-1], value=1 + m.size, usual=1., open=m.open))
        dates, n = self.learned.sheet.dates, self.after.sent.shape[1]
        names = self.past.things.columns.tolist()
        ahead = pd.concat([self.past.things.loc[np.repeat(np.arange(len(self.rows)), n)].reset_index(drop=True).assign(about=about, date=np.tile(dates[:n], len(self.rows)), value=np.round(x[:, :n], 2).ravel())
                           for about, x in (("sold", self.guesses[self.best]), ("sent", self.learned.sheet.x[self.learned.ship][self.rows]))], ignore_index=True)
        lists = {t.name: self.given[t.name] for t in self.tables if t.shape == "facts"}
        advice = pd.DataFrame([dict(kind=a.kind, about=a.about, text=a.text, verdict=a.verdict, worth=round(a.worth, 3), empty=a.gives[1]["empty"], stock=a.gives[1]["stock"]) for a in getattr(self, "advice", ())])
        return Run(self.date, pd.DataFrame(rows, columns=["what", "label", "who", "first", "last", "value", "usual", "open"]), ahead, names, lists, advice, self.best)

    def group(self, label):
        """The group of each row, for one way to cut or for two at once."""
        return self.labels[label] if label in self.labels else self.corners[label]

    # What each chart shows

    def if_it_lasts(self, m):
        """What will happen to something that sells more or less than expected, if it goes on like that and nobody changes the plan."""
        first, guess = int(np.searchsorted(self.past.dates, m.first)), self.guesses[self.best].copy()
        n = self.count - first
        guess[m.rows] *= self.past.wanted[m.rows][:, first:].sum() / max(guess[m.rows][:, :n].sum(), 1e-9)
        return will_happen(self.learned, self.past, guess)

    def combined(self, rows, title, weeks=60, shade=(), ahead=0, strips=(), after=None):
        """The stock, what was sold and what was expected, on one graph. They are all pieces, so they share one scale. `after` is another idea of what will happen."""
        past, start, after = self.past, max(self.count - weeks, 0), after or self.after
        on = slice(start, self.count)
        total = lambda x: nice(x[rows][:, on].sum(axis=0))
        stock, sold, forecast = total(past.stock), total(past.sold), total(past.forecast)
        gap, late = [None] * ahead, [None] * (self.count - start - 1)
        series = [dict(name="In stock", values=stock + gap) | {"as": "area"}, dict(name="Sold", values=sold + gap) | {"as": "ink"}]
        if ahead:
            series += [dict(name="What the brains expect", short="In stock, expected", dash=1, values=late + stock[-1:] + nice(after.stock[rows][:, :ahead].sum(axis=0))) | {"as": "area"},
                       dict(name="", short="Sales, expected", dash=1, values=late + sold[-1:] + nice(after.wanted[rows][:, :ahead].sum(axis=0))) | {"as": "ink"}]
        series.insert(2, dict(name="Forecast in the files", short="Forecast", values=forecast + (nice(self.learned.sheet.x[self.learned.expected][self.rows][rows][:, :ahead].sum(axis=0)) if ahead else [])) | {"as": "grey"})
        return dict(kind="together", title=title, week=self.week, dates=days(past.dates[on]) + days(self.learned.sheet.dates[:ahead]), series=series, split=self.count - start if ahead else None,
                    shade=[dict(first=max(a - start, 0), last=b - start, text=text) for a, b, text in shade if b >= start], strips=[dict(name=n, unit=u, values=nice(v[on])) for n, u, v in strips])

    def everything(self):
        """All the numbers, to filter and to cut."""
        past = self.past
        stock = np.where((past.stock <= 0) & (past.wanted <= 0), .01, np.maximum(past.stock, 0))             # empty only counts if someone wanted it
        return cube(self.labels, past.dates, dict(sold=past.sold, stock=stock, forecast=past.forecast), self.item, self.week, self.every, 12 if self.week == "month" else 52,
                    first=differs_most(past.stock.sum(axis=1), past.sold.sum(axis=1), self.labels))

    def plan_chart(self):
        """One item in one store: the plan, and the same worked out by the brains."""
        s, n = self.learned.sheet, int(self.learned.until()[self.rows].min())
        mine = self.learned.plan()
        trucks = (s.x[self.learned.arrive][self.rows][:, :n] > 0).sum(axis=1)
        k = int(np.argmin(np.abs(trucks - n / 3) + np.abs(np.log(self.size / 12)) * 2))
        row, level = self.rows[k], np.max([x.level(self.learned.demand()[self.rows]) for x in self.rule.line], axis=0)[k]
        return dict(kind="plan", dates=days(s.dates[:n]), left=nice(s.x[self.learned.balance.left][row][:n]), mine=nice(mine["left"][row][:n]), arrives=nice(self.learned.arrivals()[row][:n]), line=nice(level[:n]),
                    title=f"Item {self.item[k]} in store {self.place[k]}")

    def chain_chart(self, d):
        """One shortage, step by step, from the weeks before to the weeks after."""
        weeks = range(max(d.first - 8, 0), min(d.last + 8, self.count))
        who, came, left = came_in(self.data, self.past)
        mine, of = np.isin(who, self.item[d.rows]), lambda x: x[:, list(weeks)]
        sent, asked = self.numbers["sent"]
        steps = {"Reached the warehouse": (came[mine].sum(axis=0) / left[mine].sum(axis=0).mean()), "Sent, of what stores asked": sent[d.rows].sum(axis=0) / np.maximum(asked[d.rows].sum(axis=0), 1e-9),
                 "Shelves with stock": 1 - ((self.past.stock <= 0) & (self.past.wanted > 0))[d.rows].mean(axis=0)}
        return dict(kind="chain", dates=days(self.past.dates[list(weeks)]), steps=[dict(name=k, values=nice(np.clip(of(v[None])[0], 0, 1), 3)) for k, v in steps.items()], title=f"{d.who}: from the warehouse to the shelf")

    def scatter_chart(self):
        """How much stock there is against how far the forecast is off, for each item and store."""
        group = next((r for r in self.why if r.groups and len(r.groups) <= 3), None)
        names = self.labels[group.name] if group else np.full(len(self.item), "all")
        x, y = (a.sum(axis=1) / b.sum(axis=1) for a, b in (self.numbers["forecast"], (self.past.stock, self.past.wanted)))
        lines = []
        for g in np.unique(names):
            a, b, at = x[names == g], y[names == g], np.linspace(x[names == g].min(), x[names == g].max(), 12)
            straight, bent = np.polyfit(a, b, 1), np.polyfit(np.log(a), np.log(b), 1)
            shapes = [lambda v: np.polyval(straight, v), lambda v: np.exp(np.polyval(bent, np.log(v)))]
            lines.append([nice(at, 3), nice(min(shapes, key=lambda line: ((line(a) - b) ** 2).sum())(at), 3)])
        return dict(kind="scatter", names=[str(g) for g in np.unique(names)], label=group.name.split(".")[-1].replace("each ", "") if group else "", points=[[round(float(a), 3), round(float(b), 2), int(np.flatnonzero(np.unique(names) == g)[0]), f"{i} in {p}"] for a, b, g, i, p in zip(x, y, names, self.item, self.place)], lines=lines)

    def surprise_chart(self):
        """What is left in the stock of a piece too many, week after week, where trucks are late and where they are not. Both places have the same plan, if there are two."""
        found = {m.place: m for m in remembers(self.learned, self.past)}
        plan = {p: (int(self.learned.weeks[self.rows][self.place == p][0]), int(self.rule.every[self.place == p][0])) for p in found}
        late = [p for d in self.different["late"] if d.first == 0 for p in np.unique(self.place[d.rows])]
        pairs = [(a, b) for b in late for a in found if a not in late and plan[a] == plan[b] and found[a].weeks < found[b].weeks]
        a, b = pairs[0] if pairs else (min(found, key=lambda p: found[p].weeks), max(found, key=lambda p: found[p].weeks))
        return dict(kind="surprise", week=self.week, lines=[dict(name=p, weeks=found[p].weeks, left=nice(found[p].left[:found[b].weeks + 5], 2)) for p in (a, b)]), plan[a][0] if pairs else None

    def tornado_chart(self):
        low = {"truck": -1 if self.learned.weeks[self.rows].min() > 1 else 0}
        inputs = {k: (low.get(k, a), 1 if k != "truck" else 0, b) for k, (_, a, b, _) in INPUTS.items() if not (k == "size" and not self.rule.size.any()) and not (k == "late" and not any(x.any() for x in self.past.longer))}
        table, now = one_at_a_time(lambda **k: replay(self.learned, self.past, **k).summary()["empty"], inputs)
        table = table[table.moves > .0005]
        return dict(kind="tornado", now=round(100 * now, 2), rows=[dict(name=INPUTS[r.input][0], by=INPUTS[r.input][3] if self.week == "week" else INPUTS[r.input][3].replace("week", self.week), low=round(100 * r.at_low, 2), high=round(100 * r.at_high, 2)) for r in table.itertuples()])

    def safety_chart(self):
        """Stock against service, for three ways to set the safety stock, over the last part of the past."""
        table = best_safety(self.learned, self.past, self.goal).set_index("way")
        start = max(int(self.learned.weeks.max()) + 1, self.count // 3)
        middle, out = (start + self.count) // 2, []
        play = lambda short=0, **k: replay(self.learned, self.past, start=middle - int(self.learned.weeks.max()) - 2, short=short, **k).summary()
        for way, line in lines_for(self.learned, self.past, slice(0, middle)).items():
            points = [play(**line(d)) for d in table.loc[way, "dial"] * np.linspace(.3, 2.2, 11)]
            points = sorted((p["stock"], p["served"]) for p in points)
            out.append(dict(name=way, points=[[round(a, 2), round(100 * b, 2)] for a, b in points], best=[round(table.loc[way, "stock"], 2), round(100 * table.loc[way, "served"], 2)]))
        now = play()
        return dict(kind="safety", goal=100 * self.goal, names=["The safety stocks of now, turned down", f"The same {self.week}s for all", "As far as the forecast is usually wrong"], now=[round(now["stock"], 2), round(100 * now["served"], 2)], lines=out), table, play(short=1)["served"]

    def ahead_chart(self, rows):
        s, n = self.learned.sheet, self.after.stock.shape[1]
        plan = np.maximum(s.x[self.learned.balance.left][self.rows][:, :n], 0)
        back = range(self.count - n, self.count)
        return dict(kind="ahead", before=days(self.past.dates[list(back)]), dates=days(s.dates[:n]), real=nice(self.past.stock[rows][:, list(back)].sum(axis=0)), plan=nice(plan[rows].sum(axis=0)), brains=nice(self.after.stock[rows].sum(axis=0)))

    def followed(self, before):
        """Advice about a forecast that somebody followed: since when it is right, and what came of it. `before` are earlier runs."""
        out, told = [], {(a.kind, a.about) for r in before for a in r.advice.itertuples()} if any(len(r.advice) for r in before) else set()
        for d in self.different["forecast"]:
            if d.open or not d.first == 0:
                continue
            since, factor = d.last + 1, np.ones(len(self.rows))
            factor[d.rows] = d.value / d.rest
            if self.count - since < int(self.learned.weeks[self.rows].max() + self.rule.every.max()) + 4:
                continue                                                                            # too early to say
            real, played, without = did_it_work(self.learned, self.past, d.rows, since, dict(forecast=factor))
            out.append((d, since, real, played, without, ("forecast", str(d.who)) in told))
        return out


def days(dates):
    return [f"{d:%Y-%m-%d}" for d in dates]


def nice(x, digits=1):
    return [round(float(v), digits) for v in x]
