"""A second look at your files, for the Story checker: it reads the dates, numbers and names in them again, and adds them up in its own simple way.

It uses none of the shared tools for that, on purpose. Two different ways to the same number are what makes a check worth something.
"""
import re

import numpy as np
import pandas as pd

READ = .95                                      # of a column has to be readable, or what the Reader made of it is used
KNOWS = .1                                      # share of the things that a list has to know, to say which group they are in


class Own:
    """The files, read again in a simple way."""

    def __init__(self, run):
        self.run, self.kept, self.today = run, {}, pd.Timestamp(run.about("today"))
        self.kind = {(c.file, c.column): c.kind for c in run.read("columns").itertuples()}
        self.columns = {f: [c for g, c in self.kind if g == f] for f, _ in self.kind}
        self.shape = {t.file: t.shape for t in run.read("tables").itertuples()}
        self.numbers = {n.number: n for n in run.read("numbers").itertuples()}
        directed = {d.number: d.file for d in run.read("directed").itertuples()}            # with what a person wants different about the forecast
        self.chosen = {c.number: c._replace(file=directed.get(c.number, c.file)) for c in run.read("chosen").itertuples()}

    def once(self, key, make):
        if key not in self.kept:
            self.kept[key] = make()
        return self.kept[key]

    def open(self, folder, file):
        """The one table in this folder with this name. The quick copy if there is one."""
        name = next(f for f in (self.run.folder / folder).iterdir() if f.suffix == ".quick" and re.fullmatch(re.escape(re.sub(r"[^A-Za-z0-9]+", "-", file).strip("-")[:60]) + r"(-[0-9a-f]{8})?", f.stem))
        return pd.read_pickle(name)

    def text(self, file):
        return self.once(("text", file), lambda: self.open("text", file))

    def typed(self, file):
        return self.once(("rows", file), lambda: self.open("rows", file))

    def different(self, file, column):
        """The different texts in a column, and which of them is on each row. Reading each one once is a lot quicker."""
        place, texts = pd.factorize(self.text(file)[column].astype(object), use_na_sentinel=False)
        return pd.Series(texts, dtype=object).astype(str).str.strip(), place

    def value(self, file, column):
        """A column as numbers, without anybody's help."""
        def make():
            raw, place = self.different(file, column)
            x = raw.str.replace(r"[^\d.,()+-]", "", regex=True)
            minus = x.str.startswith("-") | x.str.endswith("-") | x.str.startswith("(")
            x = x.str.replace(r"[()+-]", "", regex=True)
            comma = x.str.contains(r",\d{1,2}$|,\d{4,}$|^0,\d+$").sum() > x.str.contains(r"\.\d{1,2}$|\.\d{4,}$").sum()       # a comma before the decimals
            x = x.str.replace(".", "").str.replace(",", ".") if comma else x.str.replace(",", "")
            out = pd.to_numeric(x, errors="coerce")
            tiny = raw.str.fullmatch(r"[+-]?\d+(\.\d+)?[eE][+-]?\d{1,3}")       # such as 9.5e-05
            out = pd.to_numeric(raw.where(tiny), errors="coerce").where(tiny, out.where(~minus, -out))
            out, typed = pd.Series(out.to_numpy()[place]), pd.to_numeric(self.typed(file)[column], errors="coerce").reset_index(drop=True)
            return out if len(out) == len(typed) and out.notna().sum() >= READ * typed.notna().sum() else typed
        return self.once(("value", file, column), make)

    def day(self, file, column):
        """A column as dates."""
        def make():
            (raw, place), typed = self.different(file, column), pd.to_datetime(self.typed(file)[column], errors="coerce").reset_index(drop=True)
            if len(place) != len(typed):
                return typed
            parts = raw.str.extract(r"^(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})(?:[ T].*)?$").apply(pd.to_numeric)
            if parts[0].max() > 31:
                year, month, day = parts[0], parts[1], parts[2]
            else:
                first, second = (parts[0], parts[1]) if not parts[1].max() > 12 else (parts[1], parts[0])            # which one can be a month?
                if not parts[0].max() > 12 and not parts[1].max() > 12:
                    return typed
                day, month, year = first, second, parts[2].where(parts[2] > 99, parts[2] + 2000)
            out = pd.Series(pd.to_datetime(dict(year=year, month=month, day=day), errors="coerce").to_numpy()[place])
            return out if out.notna().sum() >= READ * typed.notna().sum() else typed
        return self.once(("day", file, column), make)

    def name(self, file, column):
        """A column with the names of things, without the .0 that some programs put behind a code."""
        def make():
            (raw, place), typed = self.different(file, column), self.typed(file)[column].astype(str).astype(object).reset_index(drop=True)
            raw = pd.Series(raw.str.replace(r"\.0$", "", regex=True).to_numpy(object)[place])
            return (raw if len(raw) == len(typed) and (raw == typed).mean() > READ else typed).astype("category")        # which is a lot quicker to compare
        return self.once(("name", file, column), make)

    # One number

    def about(self, number):
        """The file, the column, and the column with the dates."""
        n = self.numbers[number]
        return n.file, n.column, n.when, tuple(filter(None, n.things.split("|")))

    def among(self, file, things, by, group, names):
        """Which of these belong to a group? `names` says which thing of each kind they are."""
        use = np.ones(len(next(iter(names.values()))) if names else 1, bool)
        parts = by.split("|") if by else []
        for column, value in zip(parts, [group] if len(parts) == 1 else group.split(", ")):
            if column in names:
                use &= (names[column] == value).to_numpy()
                continue
            best, mine, some = KNOWS, None, {c: x.iloc[::len(x) // 5000 + 1] for c, x in names.items()}
            for other in [f for f, shape in self.shape.items() if shape == "facts" and column in self.columns[f]]:        # a list that says which family each item is in
                facts = self.name(other, column)
                for key in [k for k in self.columns[other] if self.kind[other, k] == "thing" and k != column]:
                    known = self.name(other, key)
                    share, c = max(((x.isin(set(known)).mean(), c) for c, x in some.items()), default=(0, ""))
                    if share > best:                    # the list that knows the most of them
                        best, mine = share, names[c].isin(set(known[(facts == value).to_numpy()])).to_numpy()
            if mine is None:
                raise LookupError(column)
            use &= mine
        return use

    def real(self, number, by="", group=""):
        """What happened, in total for each date."""
        file, column, when, things = self.about(number)

        def make():
            day = self.day(file, when)
            value = self.value(file, column) if column else pd.Series(1., day.index)
            place, dates = pd.factorize(day.where((day <= self.today).to_numpy() & value.notna().to_numpy()), sort=True)
            return place, dates, value.to_numpy(float)
        place, dates, value = self.once(("days", number), make)
        use = self.among(file, things, by, group, {c: self.name(file, c) for c in things}) & (place >= 0)
        return pd.Series(np.bincount(place[use], value[use], len(dates)), pd.DatetimeIndex(dates))

    def wide(self, number):
        """What happened to each thing, as dates x things."""
        def make():
            file, column, when, things = self.about(number)
            first, *more = [self.name(file, k).astype(object) for k in things] or [pd.Series("all", self.day(file, when).index)]
            names = first.str.cat(more, sep=", ") if more else first
            table = pd.DataFrame(dict(day=self.day(file, when), name=names, v=self.value(file, column) if column else 1.))
            return table[table.day <= self.today].groupby(["day", "name"]).v.sum().unstack()
        return self.once(("wide", number), make)

    def real_steps(self, real, number, dates):
        """What happened in each of these steps. Rows with a date of their own are added up for each week."""
        if self.numbers[number].events != "yes":
            return real.reindex(dates)
        week = (real.index - dates[0]).days // 7
        return real.groupby(week).sum().reindex(range(len(dates))).set_axis(dates)

    def said(self, number, by="", group=""):
        """What is forecast, in total for each date."""
        table = pd.read_pickle(self.run.folder / self.chosen[number].file)
        things = self.about(number)[3]
        names = {c: pd.Series(table.columns.get_level_values(k).astype(str)) for k, c in enumerate(things)}
        return table.loc[:, self.among("", things, by, group, names)].sum(axis=1)

    def level(self, number):
        file, column, *_ = self.about(number)
        return self.kind.get((file, column)) == "level"

    def total(self, x, number):
        return x.mean() if self.level(number) else x.sum()

    def span(self, number, ahead, by, group, back):
        """What happened in the same number of steps before the forecast begins, or in the same steps a year ago."""
        real, step = self.real(number, by, group), pd.Timedelta(days=self.numbers[number].step)
        if self.numbers[number].events == "yes":
            first = ahead.index[0] - back if back else ahead.index[0] - step * len(ahead)
            return real[(real.index >= first) & (real.index < first + step * len(ahead))]
        return real[real.index < ahead.index[0]].tail(len(ahead)) if not back else real[(real.index >= ahead.index[0] - back - step / 2) & (real.index <= ahead.index[-1] - back + step / 2)]
