"""Keeps every version of a plan, in the way that git keeps every version of a program.

Brains and people never write in the plan itself. They propose a change on a branch, with who, why and what they expect of it. It is
checked there, and only then it becomes part of the plan. So there is always one plan, and for every number in it you can ask who
changed it last, and why. When the weeks have passed, what was expected is put next to what came, for each change by itself.

It works like git, but it is one file on this PC that Python itself can read and write, so no other library is needed. What git does not
know is what a plan is. It compares lines of text, and here it is numbers: two changes only clash if they want something else for the
same number.

A plan is a dictionary with tables. The index of a table says what each number is about, such as item, store and week.
"""
import io
import re

import numpy as np
import pandas as pd

from storing import Store
from sums import unlikely

PLAN, BRANCH, FULL = "plan", "proposals/", 40           # the plan itself, the changes that are proposed, and the letters in the full name of a version
LARGE = 5000                                            # a table with more lines than this is kept in one file for each of the first things in its index
SAME = 1e-9


class Clash(Exception):
    """Two changes want something else for the same number. `cells` has one line for each of those numbers."""

    def __init__(self, cells):
        super().__init__(f"{len(cells)} numbers were changed in another way in the meantime")
        self.cells = cells


def branch(name):
    """The branch of a proposal. Two names that only differ in spaces or signs are the same one."""
    return BRANCH + re.sub(r"[^\w-]+", "-", name).strip("-")


def text_of(table):
    return table.reset_index().to_csv(index=False, float_format="%.6g", date_format="%Y-%m-%d", lineterminator="\n").encode()


def same(a, b):
    """Cell by cell. Two empty cells are the same."""
    if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
        a, b = a.to_numpy(float), b.to_numpy(float)
        return (np.abs(a - b) <= SAME + 1e-5 * np.abs(b)) | np.isnan(a) & np.isnan(b)
    a, b = a.astype(object).to_numpy(), b.astype(object).to_numpy()
    return (a == b) | pd.isna(a) & pd.isna(b)


class Versions:
    def __init__(self, folder):
        self.store = Store(folder)

    # Tables, and how they are kept

    def keep(self, tables):
        """Writes the tables, and returns the name of the whole. A part that is the same as before is not kept twice."""
        about, texts = {}, {}
        for name, t in sorted(tables.items()):
            t = t.sort_index()
            if not t.index.is_unique:
                raise ValueError(f"{name} says two things about the same {', '.join(map(str, t.index.names))}")
            about[name] = dict(index=[str(c) for c in t.index.names], dates=[str(c) for c in t.index.names if pd.api.types.is_datetime64_any_dtype(t.index.get_level_values(c))],
                               text=[str(c) for c in [*t.index.names, *t.columns] if not (pd.api.types.is_numeric_dtype(t[c] if c in t else t.index.get_level_values(c)) or pd.api.types.is_datetime64_any_dtype(t.index.get_level_values(c) if c in t.index.names else t[c]))])
            whole = len(t) <= LARGE or t.index.nlevels < 2
            texts.update({(name, ""): text_of(t)} if whole else {(name, plain(k)): text_of(part) for k, part in t.groupby(level=0, sort=True)})
        parts = {name: {} for name in about}
        for (name, part), kept in zip(texts, self.store.add(list(texts.values()))):
            parts[name][part] = kept
        return self.store.add_facts(dict(parts=parts, about=about))

    def parts(self, version):
        """The parts of a version, as {table: {part: name of what is in it}}, and what is known about each table."""
        whole = self.store.facts(self.store.facts(self.find(version))["whole"])
        return whole["parts"], whole["about"]

    def table(self, kept, about):
        read = lambda name: pd.read_csv(io.BytesIO(self.store.read(name)), dtype={c: str for c in about["text"]}, parse_dates=about["dates"], keep_default_na=False, na_values=[""])
        return pd.concat([read(name) for name in kept], ignore_index=True).set_index(about["index"]).sort_index()

    def get(self, version="plan"):
        """All tables of a version: a branch, or the name of an earlier version."""
        parts, about = self.parts(version)
        return {name: self.table(kept.values(), about[name]) for name, kept in parts.items()}

    def find(self, version):
        """The full name of a version. `version` is "plan", the name of a proposal, or the first letters of a name."""
        if len(version) == FULL and version in self.store.known:
            return version
        if at := self.store.at(PLAN if version == PLAN else branch(version)):
            return at
        found = [s for s in self.everything() if s.startswith(version)]
        if len(found) != 1:
            raise KeyError(f"There {'is no version' if not found else 'are several versions'} that is called {version}")
        return found[0]

    def parents(self, version):
        """What a version was made from. A change that was accepted has two: the plan at that moment, and the proposal."""
        return self.store.facts(version)["parents"]

    def everything(self):
        found, todo = {}, list(self.store.branches().values())
        while todo:
            s = todo.pop()
            if s not in found:
                found[s] = True
                todo += self.parents(s)
        return list(found)

    # Writing

    def commit(self, whole, parents, who, did, why="", expects=None, accepted_by=None, when=None, checked=""):
        clean = lambda s: re.sub(r"\s+", " ", str(s)).strip()
        now = int((pd.Timestamp(when) if when is not None else pd.Timestamp.now()).timestamp())
        return self.store.add_facts(dict(whole=whole, parents=parents, who=clean(who), accepted_by=clean(accepted_by or ""), when=now, did=clean(did), why=clean(why), expects=expects, checked=clean(checked)))

    def put(self, tables, who, did, why="", expects=None, when=None):
        """The plan as it is from now on, such as after a run. Returns the version, or None if nothing is different."""
        whole = self.keep(tables)
        while True:
            head = self.store.at(PLAN)
            if head and self.store.facts(head)["whole"] == whole:
                return None
            new = self.commit(whole, [head] if head else [], who, did, why, expects, when=when)
            if self.store.move(PLAN, head, new):
                return new

    def propose(self, name, change, who, did, why="", expects=None, when=None, start=PLAN):
        """A branch with one change in it. `change` is a function that gets the tables and returns the new ones, or a table with the columns
        table, column, after and those of the index. More changes can be put on the same branch."""
        head = self.store.at(branch(name))
        base = head or self.find(start)
        tables = self.get(base)
        tables = change(tables) if callable(change) else changed(tables, change)
        new = self.commit(self.keep(tables), [base], who, did, why, expects, when=when)
        if not self.store.move(branch(name), head, new):
            raise RuntimeError(f"Somebody else is working on {name}")
        return new

    def proposals(self):
        return [b.removeprefix(BRANCH) for b in self.store.branches() if b.startswith(BRANCH)]

    def split_off(self, a, b):
        """The last version that two versions have in common."""
        a, b = self.find(a), self.find(b)
        ours, todo = set(), [a]
        while todo:
            s = todo.pop()
            if s not in ours:
                ours.add(s)
                todo += self.parents(s)
        todo, seen = [b], set()
        while todo:                                                                         # the nearest first
            s = todo.pop(0)
            if s in ours:
                return s
            if s not in seen:
                seen.add(s)
                todo += self.parents(s)

    def accept(self, name, who, checked="", when=None, keep_branch=False):
        """Makes a proposal part of the plan. What else changed since it was made stays as it is. Raises a Clash, and changes nothing, if both want something else for the same number."""
        head = self.find(name)
        said = self.said(head)
        while True:
            now = self.store.at(PLAN)
            base = self.split_off(now, head)
            mine = self.changes(base, head)
            theirs = self.changes(base, now)
            if len(theirs) and len(mine):
                both = mine.merge(theirs, on=["table", "key", "column"], suffixes=("", " now"))
                both = both[~same(both["after"], both["after now"])]
                if len(both):
                    raise Clash(both.drop(columns=["before now"]))
            whole = self.keep(changed(self.get(now), mine)) if now != base else self.store.facts(head)["whole"]
            new = self.commit(whole, [now, head], said["who"], said["did"], said["why"], said["expects"], accepted_by=who, when=when, checked=checked)
            if self.store.move(PLAN, now, new):
                if not keep_branch:
                    self.store.move(branch(name), head, None)
                return new

    def turn_down(self, name, who, why, when=None):
        """A proposal that is not taken. It stays to be read, so that nobody makes the same one again without knowing."""
        head = self.find(name)
        new = self.commit(self.store.facts(head)["whole"], [head], who, "turned down", why, when=when)
        if not self.store.move(branch(name), head, new):
            raise RuntimeError(f"Somebody else is working on {name}")
        return new

    def back(self, to, who, why="", when=None):
        """The plan as it was at an earlier version. That is a new version too, so nothing is lost."""
        old = self.find(to)
        while True:
            now = self.store.at(PLAN)
            new = self.commit(self.store.facts(old)["whole"], [now], who, f"back to {self.said(old)['did']}", why, when=when)
            if self.store.move(PLAN, now, new):
                return new

    def undo(self, version, who, why="", when=None):
        """Takes one change out again, and leaves everything that came after it."""
        s = self.find(version)
        out = self.changes(s, self.parents(s)[0])                                           # the change the other way round
        while True:
            now = self.store.at(PLAN)
            since = self.changes(s, now)
            both = out.merge(since, on=["table", "key", "column"], suffixes=("", " now")) if len(since) else out[:0]
            if len(both) and not same(both["after"], both["after now"]).all():
                raise Clash(both[~same(both["after"], both["after now"])])
            new = self.commit(self.keep(changed(self.get(now), out)), [now], who, f"take back: {self.said(s)['did']}", why, when=when)
            if self.store.move(PLAN, now, new):
                return new

    # Reading

    def said(self, version):
        """Who made a version, when, what they did and why, and what they expected."""
        s = self.find(version)
        kept = self.store.facts(s)
        return dict(version=s[:8], when=pd.Timestamp(kept["when"], unit="s"), **{k: kept[k] for k in ("who", "did", "why", "expects", "accepted_by", "checked")}, came=self.store.noted(s))

    def line(self, version="plan"):
        """The versions of the plan itself, the newest first. What happened on a branch is not in it."""
        s = self.find(version)
        while s:
            yield s
            s = next(iter(self.parents(s)), None)

    def log(self, version="plan"):
        return pd.DataFrame([self.said(s) for s in self.line(version)])

    def history(self):
        """Each version of the plan, and each proposal with what became of it. The newest first. `state` is plan, change (somebody changed the plan), open or turned down."""
        out = []
        for s in self.line():
            parents, said = self.parents(s), self.said(s)
            made = self.said(parents[1])["when"] if len(parents) > 1 else said["when"]
            out.append(said | dict(state="change" if len(parents) > 1 else "plan", name="", full=s, made=made, answer=said["checked"], by=said["accepted_by"]))
        for name in self.proposals():
            s = self.find(name)
            last = self.said(s)
            no = last["did"] == "turned down"
            s = self.parents(s)[0] if no else s
            said = self.said(s)
            out.append(said | dict(state="turned down" if no else "open", name=name, full=s, made=said["when"], answer=last["why"] if no else "", by=last["who"] if no else ""))
        order = {"open": 0, "turned down": 1, "change": 2, "plan": 3}
        return sorted(out, key=lambda r: (-r["when"].timestamp(), order[r["state"]]))

    def changes(self, a, b):
        """Every number that is different: table, key, column, before and after. A line that is new or gone has nothing before or after it."""
        (was, about_a), (now, about_b), out = self.parts(a), self.parts(b), []
        for name in sorted({*was, *now}):
            x, y = was.get(name, {}), now.get(name, {})
            if x == y:
                continue
            files = sorted({*x, *y}) if set(x) & set(y) else None                           # only read the parts that differ
            pick = lambda side, other: [s for n, s in side.items() if files is None or other.get(n) != s]
            about = about_b.get(name) or about_a[name]
            x, y = pick(x, y), pick(y, x)
            empty = lambda other: other.iloc[:0]
            old = self.table(x, about_a[name]) if x else None
            new = self.table(y, about_b[name]) if y else empty(old)
            old = old if old is not None else empty(new)
            out.append(compare(old, new).assign(table=name, index="|".join(about["index"])))
        out = [t for t in out if len(t)]
        return pd.concat(out, ignore_index=True)[["table", "key", "column", "before", "after", "index"]] if out else pd.DataFrame(columns=["table", "key", "column", "before", "after", "index"])

    def who(self, table, key, column, version="plan"):
        """The version that changed a number last."""
        key, last, at = tuple(map(plain, key if isinstance(key, tuple) else (key,))), None, None
        for s in self.line(version):
            files, about = self.parts(s)
            if table not in files:
                break
            here = files[table] if len(files[table]) < 2 else {n: v for n, v in files[table].items() if n == key[0]}
            if here != last:                                                                # this part is not the same as one version later
                value = lookup(self.table(here.values(), about[table]), key, column) if here else None
                if at is not None and not alike(value, now):
                    return at[:8]
                now, last = value, here
            at = s
        return at[:8] if at else None

    # What came of it

    def came(self, version):
        """What was written down later about a version, if anything was."""
        return self.store.noted(self.find(version))

    def write_outcome(self, version, came):
        """What came of a version. It is kept next to it, as a version itself never changes."""
        self.store.note(self.find(version), came)

    def outcome(self, version, real, table, column, by=None):
        """How far off the numbers that a version changed were with the change, and how far they would have been without it. `real` holds what came, with the same index."""
        s = self.find(version)
        cells = self.changes(self.parents(s)[0], s) if self.parents(s) else None
        if cells is None or not len(cells):
            return None
        cells = cells[(cells.table == table) & (cells.column == column)].dropna(subset=["before", "after"])
        return verdict(cells, real) if len(cells) else None


def plain(k):
    return f"{k:%Y-%m-%d}" if isinstance(k, pd.Timestamp) else str(k)


def alike(a, b):
    if a is None or b is None:
        return a is b
    if pd.isna(a) or pd.isna(b):
        return bool(pd.isna(a) and pd.isna(b))
    return bool(abs(a - b) <= SAME + 1e-5 * abs(b)) if all(isinstance(v, (int, float, np.number)) for v in (a, b)) else a == b


def keys(index):
    """The index as text, one string for each line."""
    parts = [index.get_level_values(i) for i in range(index.nlevels)]
    parts = [(p.strftime("%Y-%m-%d") if isinstance(p, pd.DatetimeIndex) else p.astype(str)) for p in parts]
    out = parts[0]
    for p in parts[1:]:
        out = out + "|" + p
    return out


def lookup(table, key, column):
    here = keys(table.index) == "|".join(key)
    return table.loc[here, column].iloc[0] if here.any() and column in table else None


def compare(old, new):
    """One line for each cell that differs between two tables with the same index."""
    everything = old.index.union(new.index)
    a, b, out = old.reindex(everything), new.reindex(everything), []
    for c in dict.fromkeys([*old.columns, *new.columns]):
        x, y = (t[c] if c in t else pd.Series(np.nan, everything) for t in (a, b))
        differs = ~same(x, y)
        if differs.any():
            out.append(pd.DataFrame(dict(key=keys(everything[differs]), column=c, before=x.to_numpy(object)[differs], after=y.to_numpy(object)[differs])))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["key", "column", "before", "after"])


def changed(tables, cells):
    """The tables with these numbers in them. A line of which every number is gone is taken out."""
    tables = dict(tables)
    for name, mine in cells.groupby("table") if len(cells) else []:
        old = tables.get(name)
        if old is None:
            continue
        t, at = old.copy(), pd.Series(np.arange(len(old)), keys(old.index))
        there = mine.key.isin(at.index)
        for c, some in mine[there].groupby("column"):
            values = t[c].to_numpy(object).copy() if c in t else np.full(len(t), None, object)
            values[at[some.key].to_numpy()] = some["after"].to_numpy()
            t[c] = pd.Series(values, t.index).infer_objects() if c not in t or not pd.api.types.is_numeric_dtype(t[c]) else pd.to_numeric(pd.Series(values, t.index))
        more = mine[~there]
        if len(more):
            wide = more.pivot(index="key", columns="column", values="after")
            index = pd.DataFrame([k.split("|") for k in wide.index], columns=old.index.names)
            for i, c in enumerate(old.index.names):
                index[c] = index[c].astype(old.index.get_level_values(i).dtype)
            wide.index = pd.MultiIndex.from_frame(index) if old.index.nlevels > 1 else pd.Index(index.iloc[:, 0], name=old.index.names[0])
            t = pd.concat([t, wide.reindex(columns=t.columns).infer_objects()])
        gone = mine[there & mine["after"].isna()].key.unique()
        if len(gone):
            t = t[~(np.isin(keys(t.index), gone) & t.isna().all(axis=1).to_numpy())]
        tables[name] = t.sort_index()
    return tables


def verdict(cells, real):
    """Did a change help? Each number that it changed is held against what came, with and without the change.

    It only says so if the difference is larger than luck would make it. Numbers of the same week, or about the same thing, tend to be off together, so the weeks
    are compared with each other, and so are the things.
    """
    came = pd.Series(np.asarray(real, float), keys(real.index)).reindex(cells.key).to_numpy()
    seen = ~np.isnan(came)
    if not seen.any():
        return None
    before, after, came = (np.asarray(v, float)[seen] for v in (cells["before"], cells["after"], came))
    without, with_, total = np.abs(before - came), np.abs(after - came), max(came.sum(), SAME)
    gain, parts = without - with_, cells.key[seen].str.rsplit("|", n=1, expand=True)
    clear = all(more_than_luck(gain, parts[c]) for c in parts)
    return dict(numbers=int(seen.sum()), waiting=int((~seen).sum()), weeks=int(parts.iloc[:, -1].nunique()), off_with=float(with_.sum() / total), off_without=float(without.sum() / total),
                leans_with=float((after - came).sum() / total), leans_without=float((before - came).sum() / total), says=("helped" if gain.sum() > 0 else "made it worse") if clear else "no clear difference")


def more_than_luck(gain, group):
    """Is the average of these groups so far from nothing that it would be luck in less than one of 20 cases?"""
    each = pd.Series(gain).groupby(group.to_numpy()).sum()
    if len(each) < 2:
        return True                                                                         # there is nothing to compare, so this cannot say no
    return abs(each.mean()) > unlikely(len(each)) * each.std() / len(each) ** .5


# In words

def in_words(cells, labels=None, most=3):
    """What a change is about, in one sentence. `labels` holds what is known about each thing: {column of the index: {"family": {item: family}}}."""
    out = []
    for (table, column), mine in cells.groupby(["table", "column"], sort=False):
        names, parts = mine["index"].iloc[0].split("|"), np.array([k.split("|") for k in mine.key], object).reshape(len(mine), -1)
        where = []
        for i, name in enumerate(names):
            values = pd.unique(parts[:, i])
            if re.fullmatch(r"\d{4}-\d\d-\d\d", values[0]):
                days = pd.to_datetime(values)
                where.append(f"from {say_date(days.min())} to {say_date(days.max())}" if len(days) > 1 else f"in the week of {say_date(days[0])}")
                continue
            group = next((f"{g}" for facts in (labels or {}).get(name, {}).values() for g in pd.unique(pd.Series(values).map(facts)) if set(values) == {k for k, v in facts.items() if v == g and str(v) != ""}), None)
            where.append(group if group else ", ".join(values) if len(values) <= most else f"{len(values)} {name}s")
        a, b = pd.to_numeric(mine["before"], errors="coerce").to_numpy(float), pd.to_numeric(mine["after"], errors="coerce").to_numpy(float)
        if np.isnan(a).all() and np.isnan(b).all():
            size = f"{mine['before'].iloc[0]} to {mine['after'].iloc[0]}" if len(mine) == 1 else "changed"
        elif len(mine) == 1:
            size = f"{a[0]:.4g} to {b[0]:.4g}"
        elif np.ptp(a) < SAME and np.ptp(b) < SAME:
            size = f"from {a[0]:.4g} to {b[0]:.4g}"
        elif np.ptp(b - a) < SAME and abs(b[0] - a[0] - round(b[0] - a[0])) < SAME:
            size = f"{abs(b[0] - a[0]):.4g} {'more' if b[0] > a[0] else 'less'} each"
        else:
            share = np.nansum(b) / max(np.nansum(a), SAME) - 1
            each = (b / np.where(a == 0, np.nan, a) - 1)[a != 0]
            even = len(each) and np.nanstd(each) < .02 + .1 * abs(share)
            size = f"{'' if even else 'about '}{100 * abs(share):.0f}% {'higher' if share > 0 else 'lower'}"
        out.append(f"{column} of {', '.join(where)}: {size}")
    return "; ".join(out) or "nothing"


def say_date(d):
    return f"{d.day} {d:%b}"


def record_of(log):
    """How often the changes of each brain or person helped, once it was known."""
    known = log[log.came.map(lambda c: isinstance(c, dict))]
    if not len(known):
        return pd.DataFrame(columns=["who", "changes", "helped", "made it worse", "no clear difference"])
    says = known.came.map(lambda c: c["says"])
    return pd.crosstab(known.who, says).reindex(columns=["helped", "made it worse", "no clear difference"], fill_value=0).assign(changes=lambda t: t.sum(axis=1)).reset_index()[["who", "changes", "helped", "made it worse", "no clear difference"]]


if __name__ == "__main__":
    import sys
    folder, what, *more = sys.argv[1:] or ["-", "help"]
    if what == "log":
        for r in Versions(folder).log().itertuples():
            print(f"{r.version}  {r.when:%Y-%m-%d}  {r.who:14}  {r.did}" + (f"  ({r.why})" if r.why else "") + (f"  [{r.came['says']}]" if r.came else ""))
    elif what == "compare":
        v = Versions(folder)
        print(v.changes(*more[:2]).drop(columns="index").to_string(index=False))
    elif what == "back":
        print(Versions(folder).back(more[0], "you", " ".join(more[1:])))
    else:
        print("python versions.py folder log | compare a b | back version why")
