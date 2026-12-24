"""The rules that you set for the brains, in two small files that open in Excel.

    brains.csv      how many of each kind of brain may work at the same time, for how long, and with how much memory,
                    and how many things a quick look is at
    methods.csv     which method may be used, by which brains, for what, how often, and for how long

The swarm writes both files itself, with everything in them that it can do. So you only ever change a word. A line that you
delete comes back as it was, and so does a file. An empty cell means that there is no limit.

If the swarm does not understand what you wrote, it takes the careful side: the rule counts for the name that looks most like it,
and what is not clearly allowed is not used. It always tells you what it made of it. Every change is kept in rule-changes.csv.
"""
from difflib import get_close_matches
from fnmatch import fnmatchcase
from io import StringIO
from pathlib import Path

import pandas as pd

YES, NO = {"", "yes", "y", "1", "true", "ok", "allowed"}, {"no", "n", "0", "false", "never", "not allowed", "off"}
BRAIN_COLUMNS = ["brain", "at most at once", "longest (seconds)", "most memory (MB)", "things to look at", "what it does"]
METHOD_COLUMNS = ["method", "allowed", "brains", "only for", "not for", "most times in a run", "longest (seconds)", "what it is"]
EVERYONE = "all together"                       # the line in brains.csv that is about all of them
ALWAYS = "always"                               # for what guards the rest, and cannot be switched off


class Rules:
    late = False                                # the run has taken as long as it may, so nothing new is tried

    def __init__(self, brains, methods, things=None):
        """`brains` maps each kind of brain to what it does. `methods` maps each method to (the brains that have it, what it is).

        `things` says how many things a brain looks at that only takes a quick look. All others look at everything.
        """
        self.known = brains, methods, things or {}
        self.brains = {b: dict.fromkeys(("at once", "longest", "memory")) | dict(things=self.known[2].get(b)) for b in (*brains, EVERYONE)}
        self.methods = {m: dict(allowed=True, brains=set(who), only=None, never=[], times=None, longest=None) for m, (who, _) in methods.items()}
        self.questions = []                     # what it did not understand, and what it made of it

    # What the runner and the brains ask

    def no(self, brain, method, about, used=0):
        """Why this brain may not do this now. None if it may."""
        if not method:
            return None
        if method not in self.methods:
            return "not in the rules"           # nothing can be done under a name that nobody has seen
        if not self.allowed(method, about) or brain not in self.methods[method]["brains"]:
            return "not allowed"
        times = self.methods[method]["times"]
        return "used up" if times is not None and used >= times else None

    def allowed(self, method, about):
        """May anyone at all use this method for this?"""
        m = self.methods.get(method)
        return m is not None and m["allowed"] and bool(m["brains"]) and (m["only"] is None or fits(about, m["only"])) and not fits(about, m["never"])

    def at_once(self, brain):
        return self.brains.get(brain, {}).get("at once")

    def longest(self, brain, method=""):
        return least(*(x["longest"] for x in (self.brains.get(brain), self.methods.get(method)) if x))

    def most_memory(self, brain):
        return self.brains.get(brain, {}).get("memory")

    def things(self, brain):
        """How many things it looks at. 0 is not at all."""
        return self.brains[brain]["things"]

    # On paper

    def tables(self):
        """Both files, as they should look now."""
        brains, methods, _ = self.known
        show = lambda x: "" if x is None else f"{x:g}"
        return {"brains.csv": pd.DataFrame([[b, *map(show, self.brains[b].values()), brains.get(b, "together, whatever this PC could do")] for b in self.brains], columns=BRAIN_COLUMNS),
                "methods.csv": pd.DataFrame([[m, ALWAYS if guards(methods[m]) else "yes" if r["allowed"] else "no", "; ".join(b for b in brains if b in r["brains"]), "; ".join(r["only"] or []), "; ".join(r["never"]),
                                              show(r["times"]), show(r["longest"]), methods[m][1].removesuffix(ALWAYS).strip()] for m, r in self.methods.items()], columns=METHOD_COLUMNS)}

    def save(self, folder):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for name, table in self.tables().items():
            text = table.to_csv(index=False, lineterminator="\n")
            if not (folder / name).exists() or table.to_dict("list") != as_table(folder / name).to_dict("list"):
                try:
                    (folder / name).write_text(text, encoding="utf-8-sig", newline="")            # so that Excel reads every letter right
                except PermissionError:                         # Excel keeps a file to itself while it is open
                    self.questions.append(f"{name} is open in another program, so nothing could be filled in there. The rules in it do count.")

    def load(self, folder):
        """Takes over what a person wrote, and writes the files again with every line that was missing."""
        folder, (brains, methods, things) = Path(folder), self.known
        self.__init__(*self.known)
        for name, line in read(folder / "brains.csv", "brain"):
            b = self.known_as(name, self.brains, "brain", "brains.csv")
            for key, column in zip(("at once", "longest", "memory"), BRAIN_COLUMNS[1:]) if b else ():
                self.brains[b][key] = least(self.brains[b][key], self.number(line.get(column, ""), f"“{column}” of {b} in brains.csv", at_least=1 if key == "at once" else 0))
            if (text := str(line.get(BRAIN_COLUMNS[4], "")).strip()) and b in things:
                self.brains[b]["things"] = self.number(text, f"“{BRAIN_COLUMNS[4]}” of {b} in brains.csv")
            elif text and b:
                self.questions.append(f"brains.csv says “{BRAIN_COLUMNS[4]}: {text}” for the {b}, but that brain looks at everything. So this rule does nothing.")
        for name, line in read(folder / "methods.csv", "method"):
            name = self.known_as(name, self.methods, "method", "methods.csv")
            if not name:
                continue
            m, (who, _) = self.methods[name], methods[name]
            word = line.get("allowed", "").strip().casefold()
            if guards(methods[name]):
                if word in NO:
                    self.questions.append(f"“{name}” cannot be switched off, because it checks the others.")
                continue
            m["allowed"] &= word in YES                         # if a method has two lines, both of them count
            if word not in YES | NO:
                self.questions.append(f"Is “{name}” allowed? methods.csv says “{line['allowed']}”. Until you say yes, it is not used.")
            m["brains"] &= {self.known_as(b, brains, "brain", f"methods.csv, at “{name}”") for b in words(line["brains"])} if "brains" in line else set(who)
            only = words(line.get("only for", ""))
            m["only"] = m["only"] if not only else only if m["only"] is None else [x for x in only if fits(x, m["only"])] + [x for x in m["only"] if fits(x, only)]
            m["never"] = list(dict.fromkeys(m["never"] + words(line.get("not for", ""))))
            m["times"] = least(m["times"], self.number(line.get(METHOD_COLUMNS[5], ""), f"“{METHOD_COLUMNS[5]}” of “{name}” in methods.csv"))
            m["longest"] = least(m["longest"], self.number(line.get(METHOD_COLUMNS[6], ""), f"“{METHOD_COLUMNS[6]}” of “{name}” in methods.csv"))
        self.save(folder)
        return self

    def look_up(self, names):
        """Once the files have been read, their names are known. A rule about a name that is not there would do nothing, and nobody would notice."""
        for method, m in self.methods.items():
            for column, some in (("only for", m["only"] or []), ("not for", m["never"])):
                for i, name in enumerate(some):
                    if not any(fits(n, [name]) for n in names):
                        some[i] = nearest(name, names) or name
                        self.questions.append(f"methods.csv says “{column}: {name}” for “{method}”, but there is no file or number with that name. " +
                                              (f"The rule counts for “{some[i]}”." if some[i] != name else "Now the method is not used for anything." if column == "only for" and len(some) == 1 else "So this rule does nothing."))

    def known_as(self, name, names, what, where):
        """The name that is meant, or None."""
        if name in names:
            return name
        near = nearest(name, names)
        if near is None or near.casefold() != name.casefold():
            self.questions.append(f"There is no {what} called “{name}” ({where}). " + (f"What it says there counts for “{near}”." if near else f"So that does nothing. These are the {what}s: {', '.join(names)}."))
        return near

    def number(self, text, what, at_least=0):
        """A limit, or None if there is none. Something that is not a number is the careful side: as little as possible."""
        text = str(text).strip().replace(",", ".")
        try:
            return None if not text else max(float(text), at_least)
        except ValueError:
            self.questions.append(f"What is the limit for {what}? It says “{text}”. Until you change it, that is {at_least}.")
            return float(at_least)

    def note_changes(self, folder, run, when):
        """Keeps every change of a rule, with the run from which it counts. Returns the changes of this time."""
        folder, now, as_it_came = Path(folder), self.cells(), Rules(*self.known).cells()
        kept = pd.read_csv(folder / "rule-changes.csv", dtype=str, keep_default_na=False) if (folder / "rule-changes.csv").exists() else pd.DataFrame(columns=["run", "when", "file", "line", "column", "was", "now"])
        before = {**as_it_came, **{(c.file, c.line, c.column): c.now for c in kept.itertuples()}}
        new = pd.DataFrame([dict(run=str(run), when=str(when), file=key[0], line=key[1], column=key[2], was=before[key], now=value) for key, value in now.items() if value != before[key]], columns=kept.columns)
        if len(new):
            pd.concat([kept, new]).to_csv(folder / "rule-changes.csv", index=False)
        return new

    def cells(self):
        return {(file, str(line.iloc[0]), column): str(line[column]) for file, table in self.tables().items() for _, line in table.iterrows() for column in table.columns[1:-1]}


def guards(method):
    """Does this method check the others?"""
    return method[1].endswith(ALWAYS)


def least(*limits):
    return min((x for x in limits if x is not None), default=None)


def as_table(file):
    """A small table that a person may have changed. Excel writes it in the way of the country that it is in."""
    raw = file.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    head = text.split("\n", 1)[0]
    return pd.read_csv(StringIO(text), dtype=str, keep_default_na=False, sep=";" if head.count(";") > head.count(",") else ",").rename(columns=str.strip)


def read(file, key):
    return [(str(line[key]).strip(), line) for line in as_table(file).to_dict("records") if str(line.get(key, "")).strip()] if file.exists() else []


def words(text):
    return [w.strip() for w in str(text).replace(",", ";").split(";") if w.strip()]


def fits(about, names):
    """Is this one of the names? A name may be that of a whole file, or end in *, such as sales*."""
    return any(fnmatchcase(about.casefold(), n.casefold()) or about.casefold().split(".")[0] == n.casefold() for n in names)


def nearest(name, names):
    """The name that was most likely meant, or None."""
    low = {n.casefold(): n for n in names}
    return low.get(name.casefold()) or low.get(next(iter(get_close_matches(name.casefold(), low, 1, .7)), None))
