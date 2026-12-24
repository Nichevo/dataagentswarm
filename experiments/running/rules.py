"""The rules that you set for the brains, in two small files that open in Excel.

    brains.csv      how many of each kind of brain may work at the same time, for how long, and with how much memory
    methods.csv     which method may be used, by which brains, for what, how often, and for how long

The swarm writes both files itself, with everything in them that it can do. So you only ever change a word. A line that you
delete comes back as it was, and so does a file. An empty cell means that there is no limit.

If the swarm does not understand what you wrote, it does not guess. It takes the careful side, and tells you.
"""
from fnmatch import fnmatchcase
from pathlib import Path

import pandas as pd

YES, NO = {"", "yes", "y", "1", "true", "ok", "allowed"}, {"no", "n", "0", "false", "never", "not allowed", "off"}
BRAIN_COLUMNS = ["brain", "at most at once", "longest (seconds)", "most memory (MB)", "what it does"]
METHOD_COLUMNS = ["method", "allowed", "brains", "only for", "not for", "most times in a run", "longest (seconds)", "what it is"]
EVERYONE = "all together"                       # the line in brains.csv that is about all of them
ALWAYS = "always"                               # for what guards the rest, and cannot be switched off


class Rules:
    def __init__(self, brains, methods):
        """`brains` maps each kind of brain to what it does. `methods` maps each method to (the brains that have it, what it is)."""
        self.known = brains, methods
        self.brains = {b: dict.fromkeys(("at once", "longest", "memory")) for b in (*brains, EVERYONE)}
        self.methods = {m: dict(allowed=True, brains=set(who), only=[], never=[], times=None, longest=None) for m, (who, _) in methods.items()}
        self.questions = []                     # what it did not understand

    # What the runner and the brains ask

    def no(self, brain, method, about, used=0):
        """Why this brain may not do this now. None if it may."""
        if not method:
            return None
        m = self.methods.get(method)
        if m is None:
            return "not in the rules"           # nothing can be done under a name that nobody has seen
        if not m["allowed"] or brain not in m["brains"] or m["only"] and not fits(about, m["only"]) or fits(about, m["never"]):
            return "not allowed"
        return "used up" if m["times"] is not None and used >= m["times"] else None

    def allowed(self, method, about):
        """May anyone at all use this method for this?"""
        m = self.methods.get(method)
        return m is not None and m["allowed"] and bool(m["brains"]) and (not m["only"] or fits(about, m["only"])) and not fits(about, m["never"])

    def at_once(self, brain):
        return self.brains.get(brain, {}).get("at once")

    def longest(self, brain, method=""):
        limits = [x["longest"] for x in (self.brains.get(brain), self.methods.get(method)) if x and x["longest"] is not None]
        return min(limits, default=None)

    def most_memory(self, brain):
        return self.brains.get(brain, {}).get("memory")

    # On paper

    def save(self, folder):
        folder, (brains, methods) = Path(folder), self.known
        folder.mkdir(parents=True, exist_ok=True)
        show = lambda x: "" if x is None else f"{x:g}"
        pd.DataFrame([[b, *map(show, self.brains[b].values()), brains.get(b, "together, whatever this PC could do")] for b in self.brains], columns=BRAIN_COLUMNS).to_csv(folder / "brains.csv", index=False)
        pd.DataFrame([[m, ALWAYS if methods[m][1].endswith(ALWAYS) else "yes" if r["allowed"] else "no", "; ".join(b for b in brains if b in r["brains"]), "; ".join(r["only"]), "; ".join(r["never"]), show(r["times"]), show(r["longest"]),
                       methods[m][1].removesuffix(ALWAYS).strip()] for m, r in self.methods.items()], columns=METHOD_COLUMNS).to_csv(folder / "methods.csv", index=False)

    def load(self, folder):
        """Takes over what a person wrote, and writes the files again with every line that was missing."""
        folder, (brains, methods), self.questions = Path(folder), self.known, []
        for name, line in read(folder / "brains.csv", "brain"):
            if name not in self.brains:
                self.questions.append(f"There is no brain called “{name}” in brains.csv. The brains are {', '.join(brains)}.")
                continue
            for key, column in zip(("at once", "longest", "memory"), BRAIN_COLUMNS[1:]):
                self.brains[name][key] = self.number(line.get(column, ""), f"“{column}” of {name} in brains.csv", least=1 if key == "at once" else 0)
        for name, line in read(folder / "methods.csv", "method"):
            if name not in self.methods:
                self.questions.append(f"There is no method called “{name}” in methods.csv.")
                continue
            m, (who, says) = self.methods[name], methods[name]
            word = line.get("allowed", "").strip().casefold()
            if says.endswith(ALWAYS):                           # it guards the others
                if word in NO:
                    self.questions.append(f"“{name}” cannot be switched off, because it checks the others.")
                continue
            m["allowed"] = word in YES
            if word not in YES | NO:
                self.questions.append(f"Is “{name}” allowed? methods.csv says “{line['allowed']}”. Until you say yes, it is not used.")
            names = {b.casefold(): b for b in brains}
            asked = words(line["brains"]) if "brains" in line else list(who)
            m["brains"] = {names[b.casefold()] for b in asked if b.casefold() in names} & set(who)
            for b in [b for b in asked if b.casefold() not in names]:
                self.questions.append(f"There is no brain called “{b}”. That is what methods.csv says for “{name}”.")
            m["only"], m["never"] = words(line.get("only for", "")), words(line.get("not for", ""))
            m["times"] = self.number(line.get(METHOD_COLUMNS[5], ""), f"“{METHOD_COLUMNS[5]}” of “{name}” in methods.csv")
            m["longest"] = self.number(line.get(METHOD_COLUMNS[6], ""), f"“{METHOD_COLUMNS[6]}” of “{name}” in methods.csv")
        self.save(folder)
        return self

    def number(self, text, what, least=0):
        """A limit, or None if there is none. Something that is not a number is the careful side: as little as possible."""
        text = str(text).strip().replace(",", ".")
        try:
            return None if not text else max(float(text), least)
        except ValueError:
            self.questions.append(f"What is the limit for {what}? It says “{text}”. Until you change it, that is {least}.")
            return float(least)


def read(file, key):
    if not file.exists():
        return []
    text = file.read_text(encoding="utf-8-sig")
    head = text.split("\n", 1)[0]
    rows = pd.read_csv(file, dtype=str, keep_default_na=False, encoding="utf-8-sig", sep=";" if head.count(";") > head.count(",") else ",").rename(columns=str.strip)       # Excel writes it in the way of the country it is in
    return [(str(line[key]).strip(), line) for line in rows.to_dict("records") if str(line.get(key, "")).strip()]


def words(text):
    return [w.strip() for w in str(text).replace(",", ";").split(";") if w.strip()]


def fits(about, names):
    """Is this one of the names? A name may end in *, such as sales*."""
    return any(fnmatchcase(about.casefold(), n.casefold()) or about.casefold().split(".")[0] == n.casefold() for n in names)
