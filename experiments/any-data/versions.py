"""Keeps every version of a plan, in the way that git keeps every version of a program.

Brains and people never write in the plan itself. They propose a change on a branch, with who, why and what they expect of it. It is
checked there, and only then it becomes part of the plan. So there is always one plan, and for every number in it you can ask who
changed it last, and why. When the weeks have passed, what was expected is put next to what came, for each change by itself.

It is a real git folder on this PC, and any program for git can open it. Nothing is sent anywhere, and git itself does not have to be
installed. What git does not know is what a plan is. It compares lines of text, and here it is numbers: two changes only clash if they
want something else for the same number.

A plan is a dictionary with tables. The index of a table says what each number is about, such as item, store and week.
"""
import io
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from dulwich.file import FileLocked
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo
from scipy.stats import t as student

PLAN, BRANCH, OUTCOMES = b"refs/heads/plan", b"refs/heads/proposals/", b"refs/notes/outcomes"
LARGE = 5000                                            # a table with more lines than this is kept in one file for each of the first things in its index
SAME = 1e-9
STUCK = 10                                              # seconds. Nobody needs so long to write one line
FILE, FOLDER = 0o100644, 0o040000


class Clash(Exception):
    """Two changes want something else for the same number. `cells` has one line for each of those numbers."""

    def __init__(self, cells):
        super().__init__(f"{len(cells)} numbers were changed in another way in the meantime")
        self.cells = cells


def branch(name):
    """The branch of a proposal. In git, the name of a branch cannot have spaces in it."""
    return BRANCH + re.sub(r"[^\w-]+", "-", name).strip("-").encode()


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
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.repo = Repo(str(folder)) if (folder / "objects").exists() else Repo.init_bare(str(folder))
        if self.repo.refs.read_ref(b"HEAD") != b"ref: " + PLAN:
            self.repo.refs.set_symbolic_ref(b"HEAD", PLAN)

    # Tables, and how they are kept

    def keep(self, tables):
        """Writes the tables, and returns the name of the whole. A part that is the same as before is not kept twice."""
        store, whole = self.repo.object_store, Tree()

        def add(tree, name, data):
            blob = Blob.from_string(data)
            if blob.id not in store:
                store.add_object(blob)
            tree.add(name.encode(), FILE, blob.id)

        about = {}
        for name, t in sorted(tables.items()):
            t = t.sort_index()
            if not t.index.is_unique:
                raise ValueError(f"{name} says two things about the same {', '.join(map(str, t.index.names))}")
            about[name] = dict(index=[str(c) for c in t.index.names], dates=[str(c) for c in t.index.names if pd.api.types.is_datetime64_any_dtype(t.index.get_level_values(c))],
                               text=[str(c) for c in [*t.index.names, *t.columns] if not (pd.api.types.is_numeric_dtype(t[c] if c in t else t.index.get_level_values(c)) or pd.api.types.is_datetime64_any_dtype(t.index.get_level_values(c) if c in t.index.names else t[c]))])
            if len(t) <= LARGE or t.index.nlevels < 2:
                add(whole, f"{name}.csv", text_of(t))
                continue
            parts = Tree()
            for k, part in t.groupby(level=0, sort=True):
                add(parts, re.sub(r"[^\w.-]+", "_", f"{k:%Y-%m-%d}" if isinstance(k, pd.Timestamp) else str(k)) + ".csv", text_of(part))
            store.add_object(parts)
            whole.add(name.encode(), FOLDER, parts.id)
        add(whole, "about.json", json.dumps(about, indent=1, sort_keys=True).encode())
        store.add_object(whole)
        return whole.id

    def parts(self, version):
        """The files of a version, as {table: {file: name of what is in it}}, and what is known about each table."""
        store, out = self.repo.object_store, {}
        tree = store[store[self.find(version)].tree]
        about = json.loads(store[tree[b"about.json"][1]].data)
        for name, mode, sha in tree.items():
            if name != b"about.json":
                out[name.decode().removesuffix(".csv")] = {b"": sha} if mode == FILE else {n: s for n, _, s in store[sha].items()}
        return out, about

    def table(self, shas, about):
        read = lambda sha: pd.read_csv(io.BytesIO(self.repo.object_store[sha].data), dtype={c: str for c in about["text"]}, parse_dates=about["dates"], keep_default_na=False, na_values=[""])
        return pd.concat([read(s) for s in shas], ignore_index=True).set_index(about["index"]).sort_index()

    def get(self, version="plan"):
        """All tables of a version: a branch, or the name of an earlier version."""
        parts, about = self.parts(version)
        return {name: self.table(files.values(), about[name]) for name, files in parts.items()}

    def find(self, version):
        """The full name of a version. `version` is "plan", the name of a proposal, or the first letters of a name."""
        if isinstance(version, bytes):
            return version
        ref = PLAN if version == "plan" else branch(version)
        if ref in self.repo.refs:
            return self.repo.refs[ref]
        found = [s for s in self.everything() if s.decode().startswith(version)]
        if len(found) != 1:
            raise KeyError(f"There {'is no version' if not found else 'are several versions'} that is called {version}")
        return found[0]

    def everything(self):
        heads = [self.repo.refs[r] for r in self.repo.refs.allkeys() if r.startswith(b"refs/heads/")]
        return [e.commit.id for e in self.repo.get_walker(include=heads)] if heads else []

    # Writing

    def commit(self, tree, parents, who, did, why="", expects=None, accepted_by=None, when=None, notes=None):
        c, now = Commit(), int((pd.Timestamp(when) if when is not None else pd.Timestamp.now()).timestamp())
        clean = lambda s: re.sub(r"[<>\n]", " ", str(s)).strip()
        name = lambda who: f"{clean(who)} <{re.sub(r'[^a-z0-9]+', '-', clean(who).lower()).strip('-') or 'somebody'}@this-pc>".encode()
        c.tree, c.parents, c.author, c.committer = tree, parents, name(who), name(accepted_by or who)
        c.author_time = c.commit_time = now
        c.author_timezone = c.commit_timezone = 0
        lines = [clean(did), ""] + [f"{k}: {clean(v)}" for k, v in dict(Why=why, Expects=json.dumps(expects) if expects else "", **(notes or {})).items() if v]
        c.encoding, c.message = b"UTF-8", "\n".join(lines).strip().encode() + b"\n"
        self.repo.object_store.add_object(c)
        return c.id

    def put(self, tables, who, did, why="", expects=None, when=None):
        """The plan as it is from now on, such as after a run. Returns the version, or None if nothing is different."""
        tree = self.keep(tables)
        while True:
            head = self.repo.refs[PLAN] if PLAN in self.repo.refs else None
            if head and self.repo.object_store[head].tree == tree:
                return None
            new = self.commit(tree, [head] if head else [], who, did, why, expects, when=when)
            if self.move(PLAN, head, new):
                return new.decode()

    def move(self, ref, old, new):
        """Points a branch to a new version, but only if nobody else did in the meantime."""
        while True:
            try:
                return self.repo.refs.set_if_equals(ref, old, new) if old else self.repo.refs.add_if_new(ref, new)
            except FileLocked as busy:                                                      # another brain is writing at this very moment
                lock = Path(busy.args[1].decode())
                try:
                    if time.time() - lock.stat().st_mtime > STUCK:                          # it was stopped while it did
                        lock.unlink()
                except FileNotFoundError:
                    pass
                time.sleep(.001 + .01 * np.random.random())

    def propose(self, name, change, who, did, why="", expects=None, when=None, start="plan"):
        """A branch with one change in it. `change` is a function that gets the tables and returns the new ones, or a table with the columns
        table, column, after and those of the index. More changes can be put on the same branch."""
        ref = branch(name)
        head = self.repo.refs[ref] if ref in self.repo.refs else None
        base = head or self.find(start)
        tables = self.get(base)
        tables = change(tables) if callable(change) else changed(tables, change)
        new = self.commit(self.keep(tables), [base], who, did, why, expects, when=when)
        if not self.move(ref, head, new):
            raise RuntimeError(f"Somebody else is working on {name}")
        return new.decode()

    def proposals(self):
        return sorted(r.removeprefix(BRANCH).decode() for r in self.repo.refs.allkeys() if r.startswith(BRANCH))

    def split_off(self, a, b):
        """The last version that two versions have in common."""
        parents = lambda s: self.repo.object_store[s].parents
        a, b = self.find(a), self.find(b)
        ours, todo = set(), [a]
        while todo:
            s = todo.pop()
            if s not in ours:
                ours.add(s)
                todo += parents(s)
        todo, seen = [b], set()
        while todo:                                                                         # the nearest first
            s = todo.pop(0)
            if s in ours:
                return s
            if s not in seen:
                seen.add(s)
                todo += parents(s)

    def accept(self, name, who, checked="", when=None, keep_branch=False):
        """Makes a proposal part of the plan. What else changed since it was made stays as it is. Raises a Clash, and changes nothing, if both want something else for the same number."""
        head = self.find(name)
        top = self.repo.object_store[head]
        while True:
            now = self.repo.refs[PLAN]
            base = self.split_off(now, head)
            mine = self.changes(base, head)
            theirs = self.changes(base, now)
            if len(theirs) and len(mine):
                both = mine.merge(theirs, on=["table", "key", "column"], suffixes=("", " now"))
                both = both[~same(both["after"], both["after now"])]
                if len(both):
                    raise Clash(both.drop(columns=["before now"]))
            tree = self.keep(changed(self.get(now), mine)) if now != base else top.tree
            text = top.message.decode().split("\n", 2)
            said = self.said(head)
            new = self.commit(tree, [now, head], said["who"], text[0], said["why"], said["expects"], accepted_by=who, when=when, notes=dict(Checked=checked))
            if self.move(PLAN, now, new):
                if not keep_branch and branch(name) in self.repo.refs:
                    self.repo.refs.remove_if_equals(branch(name), head)
                return new.decode()

    def turn_down(self, name, who, why, when=None):
        """A proposal that is not taken. It stays to be read, so that nobody makes the same one again without knowing."""
        head, ref = self.find(name), branch(name)
        new = self.commit(self.repo.object_store[head].tree, [head], who, "turned down", why, when=when)
        self.repo.refs[ref] = new
        return new.decode()

    def back(self, to, who, why="", when=None):
        """The plan as it was at an earlier version. That is a new version too, so nothing is lost."""
        old = self.find(to)
        while True:
            now = self.repo.refs[PLAN]
            new = self.commit(self.repo.object_store[old].tree, [now], who, f"back to {self.said(old)['did']}", why, when=when, notes=dict(Version=old.decode()[:8]))
            if self.move(PLAN, now, new):
                return new.decode()

    def undo(self, version, who, why="", when=None):
        """Takes one change out again, and leaves everything that came after it."""
        c = self.repo.object_store[self.find(version)]
        out = self.changes(c.id, c.parents[0])                                              # the change the other way round
        while True:
            now = self.repo.refs[PLAN]
            since = self.changes(c.id, now)
            both = out.merge(since, on=["table", "key", "column"], suffixes=("", " now")) if len(since) else out[:0]
            if len(both) and not same(both["after"], both["after now"]).all():
                raise Clash(both[~same(both["after"], both["after now"])])
            new = self.commit(self.keep(changed(self.get(now), out)), [now], who, f"take back: {self.said(c.id)['did']}", why, when=when, notes=dict(Version=c.id.decode()[:8]))
            if self.move(PLAN, now, new):
                return new.decode()

    # Reading

    def said(self, version):
        """Who made a version, when, what they did and why, and what they expected."""
        c = self.repo.object_store[self.find(version)]
        did, *more = c.message.decode().strip().split("\n")
        notes = dict(line.split(": ", 1) for line in more if ": " in line)
        name = lambda who: who.decode().split(" <")[0]
        return dict(version=c.id.decode()[:8], when=pd.Timestamp(c.author_time, unit="s"), who=name(c.author), did=did, why=notes.get("Why", ""), expects=json.loads(notes["Expects"]) if "Expects" in notes else None,
                    accepted_by=name(c.committer) if c.committer != c.author else "", checked=notes.get("Checked", ""), came=self.came(c.id))

    def line(self, version="plan"):
        """The versions of the plan itself, the newest first. What happened on a branch is not in it."""
        s = self.find(version)
        while s:
            yield s
            parents = self.repo.object_store[s].parents
            s = parents[0] if parents else None

    def log(self, version="plan"):
        return pd.DataFrame([self.said(s) for s in self.line(version)])

    def history(self):
        """Each version of the plan, and each proposal with what became of it. The newest first. `state` is plan, change (somebody changed the plan), open or turned down."""
        out, store = [], self.repo.object_store
        for s in self.line():
            parents, said = store[s].parents, self.said(s)
            made = pd.Timestamp(store[parents[1]].author_time, unit="s") if len(parents) > 1 else said["when"]
            out.append(said | dict(state="change" if len(parents) > 1 else "plan", name="", full=s, made=made, answer=said["checked"], by=said["accepted_by"]))
        for name in self.proposals():
            s = self.find(name)
            last = self.said(s)
            no = last["did"] == "turned down"
            s = store[s].parents[0] if no else s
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
            here = files[table] if len(files[table]) < 2 else {n: v for n, v in files[table].items() if n == re.sub(r"[^\w.-]+", "_", key[0]).encode() + b".csv"}
            if here != last:                                                                # this part is not the same as one version later
                value = lookup(self.table(here.values(), about[table]), key, column) if here else None
                if at is not None and not alike(value, now):
                    return at.decode()[:8]
                now, last = value, here
            at = s
        return at.decode()[:8] if at else None

    # What came of it

    def came(self, version):
        """What was written down later about a version, if anything was."""
        if OUTCOMES not in self.repo.refs:
            return None
        tree = self.repo.object_store[self.repo.object_store[self.repo.refs[OUTCOMES]].tree]
        name = self.find(version)
        return json.loads(self.repo.object_store[tree[name][1]].data) if name in tree else None

    def write_outcome(self, version, came, when=None):
        """What came of a version. It is kept next to it, as a version itself never changes."""
        name = self.find(version)
        while True:
            old = self.repo.refs[OUTCOMES] if OUTCOMES in self.repo.refs else None
            tree = self.repo.object_store[self.repo.object_store[old].tree].copy() if old else Tree()
            blob = Blob.from_string(json.dumps(came).encode() + b"\n")
            self.repo.object_store.add_object(blob)
            tree.add(name, FILE, blob.id)
            self.repo.object_store.add_object(tree)
            if self.move(OUTCOMES, old, self.commit(tree.id, [old] if old else [], "Tracker", f"what came of {name.decode()[:8]}", when=when)):
                return

    def outcome(self, version, real, table, column, by=None):
        """How far off the numbers that a version changed were with the change, and how far they would have been without it. `real` holds what came, with the same index."""
        c = self.repo.object_store[self.find(version)]
        cells = self.changes(c.parents[0], c.id) if c.parents else None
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
    return abs(each.mean()) > student.ppf(.975, len(each) - 1) * each.std() / len(each) ** .5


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
