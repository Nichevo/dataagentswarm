"""Listener: works out what a person wants, line by line, and which part of the data each line is about.

Reads   asked (that is directions.csv), the rows of every file, things
Writes  directions. What a person wants to leave out, it takes out of the rows with a date
Cares   about saying how it understood a line, so that a person can see it when that is not what they meant

A line that it does not understand stops nothing. It says what is wrong with it, and what a person may have meant.
"""
import re
from difflib import get_close_matches

import numpy as np
import pandas as pd

from ..tools.cells import FORMATS, read_numbers, tidy
from ..tools.folder import load, save
from ..tools.tables import Table
from ..tools.words import a_list, date, named, one_of, place, plural, start

SAYS = {"focus on": "focus", "leave out": "ignore, exclude", "stay quiet about": "stay quiet, quiet, mute", "expect a change": "expect, change", "keep a total": "keep the total, keep this total, total, target",
        "sells like": "like, same as, goes like", "replaces": "replace, takes over from", "stops": "stop, ends, end", "tell me when": "tell me if, warn me when, warn me if, warn me, alert"}
WORDS = {word: do for do, others in SAYS.items() for word in (do, *others.split(", "))}
ALL = {"", "all", "everything", "everybody"}
LESS, MORE = "less|lower|down|fewer", "more|higher|up"
MONTHS = ["%b %Y", "%B %Y", "%b-%y", "%Y-%m"]
DAYS = [f for f in FORMATS if f not in MONTHS] + ["%d %B %Y"]


class Unclear(Exception):
    """What a person should know about a line that cannot be followed."""


def work(run):
    asked, out = run.read("asked"), []
    ears = Ears(run) if len(asked) else None
    for r in asked.itertuples():
        try:
            out += [dict(line=r.line, wrong="") | d for d in ears.hear(r)]
        except Unclear as why:
            out.append(dict(line=r.line, do=r.do, wrong=str(why)))
    run.write("directions", pd.DataFrame(out) if out else [])


class Ears:
    def __init__(self, run):
        self.run, self.names, self.columns = run, {}, {}
        for t in map(run.table, run.names()):                   # every name in the files, by the kind of thing that it is
            for c in t.columns("thing"):
                family = run.family(t.name, c)
                self.names.setdefault(family, {}).update({tidy(x): str(x) for x in t.codes(c)[1]})
                self.columns.setdefault(family, []).append(c)
        self.numbers = run.numbers("amount", "level")

    def hear(self, r):
        close = get_close_matches(tidy(r.do), WORDS, 1, .85)     # a letter too many or too few is no reason to ask
        do = WORDS[close[0]] if close else None
        if do is None:
            close = get_close_matches(tidy(r.do), WORDS, 1, .6)
            raise Unclear(f"“{r.do}” is not something it can do. " + (f"Did you mean “{WORDS[close[0]]}”?" if close else f"It can do these: {', '.join(SAYS)}."))
        first, last = self.day(r.first, False), self.day(r.until, True)
        if pd.notna(first) and pd.notna(last) and first > last:
            raise Unclear(f"It would end on {date(last)}, before it begins on {date(first)}.")
        base = {"do": do, "first": first, "until": last}
        if do in ("sells like", "replaces"):
            return [base | self.pair(r)]
        parts, each = self.who(r.who)
        if do in ("focus on", "leave out", "stay quiet about"):
            return self.part(base, do, r.number, parts, each)
        n, more = self.number(r.number, [f for f, _ in parts] + ([each] if each else []))
        by, group = self.on(n, parts)
        what = dict(number=str(n), by=by, group=group) | self.value(do, r.value, self.run.is_level(n))
        if each:
            if do != "tell me when":
                raise Unclear("“each” only goes with “tell me when”.")
            what |= dict(by=self.column(n, each), group="each")
        return [base | what | dict(said=more)]

    # Who and what

    def who(self, text):
        """The names in a text such as “Snacks, North”, as (kind of thing, name), and the kind of thing if it says “each store”."""
        if tidy(text) in ALL:
            return [], ""
        if each := re.fullmatch(r"(?:each|any|every)\s+(.+)", text.strip(), re.I):
            kind = next((f for f, columns in self.columns.items() if tidy(each[1]) in {tidy(x) for c in columns for x in (c.replace("_", " "), plural(c))}), None)
            if kind is None:
                raise Unclear(f"It does not know what “{each[1]}” is. Your files have these: {a_list(dict.fromkeys(c for columns in self.columns.values() for c in columns), 9)}.")
            return [], kind
        for cut in (None, ",", r"\s+in\s+"):                    # a name can have a comma of its own
            pieces = [p.strip() for p in (re.split(cut, text, flags=re.I) if cut else [text]) if p.strip()]
            found = [self.find(p) for p in pieces]
            if all(found):
                break
        for piece, kinds in zip(pieces, found):
            if not kinds:
                raise Unclear(self.nobody(piece))
            if len(kinds) > 1:
                ways = [one_of(self.columns[f][0], x) for f, x in kinds]
                raise Unclear(f"“{piece}” can be more than one thing. Write “{'” or “'.join(ways)}”.")
        return [kinds[0] for kinds in found], ""

    def find(self, text):
        """Everything with this name, as (kind of thing, name). “store 1” is only looked for among the stores."""
        plain, out = tidy(text), []
        for family, names in self.names.items():
            if plain in names:
                out.append((family, names[plain]))
                continue
            for c in dict.fromkeys(self.columns[family]):
                word = tidy(c.replace("_", " ")) + " "
                if plain.startswith(word) and tidy(plain[len(word):]) in names:
                    out.append((family, names[tidy(plain[len(word):])]))
                    break
        return out

    def nobody(self, text):
        known = {k: v for names in self.names.values() for k, v in names.items()}
        close = get_close_matches(tidy(text), known, 2, .8) or get_close_matches(tidy(text), known, 1, .6)
        return f"There is no “{text}” in your files." + (f" Did you mean {' or '.join(f'“{known[c]}”' for c in close)}?" if close else "")

    def number(self, text, kinds):
        """The number that a line is about. If it does not say, that is the amount with the most lines in the files, and it says so."""
        about = lambda n: {tidy(x.replace("_", " ")) for x in (str(n), n.table, n.column, named(str(n)), f"{n.table} {n.column}") if x}
        some = [n for n in self.numbers if tidy(text.replace("_", " ")) in about(n)] if text.strip() else [n for n in self.numbers if not n.events and not self.run.is_level(n)]
        if not some:
            close = get_close_matches(tidy(text), {x for n in self.numbers for x in about(n)}, 1, .6)
            raise Unclear(f"There is no number called “{text}”." + (f" Did you mean “{close[0]}”?" if close else f" Your files have these: {a_list([named(str(n)) for n in self.numbers], 9)}."))
        fit = [n for n in some if all(self.column(n, f) for f in kinds)]
        if not fit:
            raise Unclear(f"{start(named(str(some[0])))} cannot be split by {' and '.join(self.columns[f][0].replace('_', ' ') for f in kinds if not self.column(some[0], f))}.")
        best = max(fit, key=lambda n: (not n.events, len(self.run.table(n.table).rows)))
        others = [named(str(n)) for n in fit if n != best]
        return best, f"If you meant {a_list(others)}, write that in the column “number”." if others and not text.strip() else ""

    def column(self, n, family):
        """What this kind of thing is called for this number: a column of its own file, or one of a list that goes with it."""
        own = next((c for c in n.things if self.run.family(n.table, c) == family), None)
        return own or next((fact for (c, fact) in self.run.context(n.table) if c in n.things and any(self.run.family(t, fact) == family for t in self.run.names() if fact in self.run.table(t).kind)), "")

    def on(self, n, parts):
        return "|".join(self.column(n, f) for f, _ in parts), ", ".join(x for _, x in parts)

    # Values and dates

    def day(self, text, last):
        """A date. A month or a year is its first day, or its last one."""
        text = text.strip()
        if not text:
            return pd.NaT
        if re.fullmatch(r"(19|20)\d\d", text):
            return pd.Timestamp(int(text), 12, 31) if last else pd.Timestamp(int(text), 1, 1)
        for form in (*DAYS, *MONTHS):
            found = pd.to_datetime(re.sub(r"[T ]\d{1,2}:\d{2}.*$", "", text), format=form, errors="coerce")
            if pd.notna(found):
                return found + pd.offsets.MonthEnd(0) if last and form in MONTHS else found
        raise Unclear(f"“{text}” is not a date that it can read. Write it like 31 Dec 2026, Dec 2026 or 2026-12-31.")

    def value(self, do, text, level):
        if do == "expect a change":
            found = re.fullmatch(rf"([+-]?)\s*([\d.,]+)\s*%\s*({LESS}|{MORE})?", text.strip().replace("−", "-"), re.I)
            if not found:
                raise Unclear(f"“{text}” is not a change that it can read. Write it like +10% or -25%.")
            size = float(read_numbers(pd.Series([found[2]])).iloc[0]) / 100
            size = -size if found[1] == "-" or re.fullmatch(LESS, found[3] or "", re.I) else size
            if size < -1:
                raise Unclear("Nothing can become more than 100% less.")
            return dict(amount=size)
        if do == "tell me when":
            found = re.fullmatch(r"(below|under|less than|<|above|over|more than|>)\s*(.+)", text.strip(), re.I)
            size = float(read_numbers(pd.Series([found[2]])).iloc[0]) if found else np.nan
            if np.isnan(size):
                raise Unclear(f"“{text}” is not something it can watch for. Write it like: below 100, or above 5000.")
            return dict(value="below" if found[1].lower() in ("below", "under", "less than", "<") else "above", amount=size)
        if do == "keep a total":
            size = float(read_numbers(pd.Series([text.strip()])).iloc[0])
            if level:
                raise Unclear("This is a reading at one moment, so it does not add up to a total.")
            if not size >= 0:
                raise Unclear(f"“{text}” is not a number.")
            return dict(amount=size)
        return {}

    # The other kinds of lines

    def pair(self, r):
        """One that sells like another one, or takes its place. The new one may be in no file yet."""
        share = re.search(r"[, ]\s*([\d.]+)\s*%\s*$", r.value)
        other, new = r.value[:share.start()].strip() if share else r.value.strip(), r.who.strip()
        parts, each = self.who(other)
        if len(parts) != 1 or each or not new:
            raise Unclear("It needs one name in the column “who”, and one in the column “value”.")
        family, old = parts[0]
        mine = [x for f, x in self.find(new) if f == family]
        n, more = self.number(r.number, [family])
        by = self.column(n, family)
        if not mine:
            if by not in n.things:
                raise Unclear(self.nobody(new))
            more = f"There is no {one_of(by, new)} in your files yet, so it is added to the forecast. {more}".strip()
        return dict(number=str(n), by=by, group=mine[0] if mine else new, value=old, amount=float(share[1]) / 100 if share else 1., said=more)

    def part(self, base, do, number, parts, each):
        """What to look at, what to be quiet about, and what to leave out. That can be about several numbers at once."""
        if each or not parts and not (do == "stay quiet about" and number.strip()):
            raise Unclear("It needs a name in the column “who”, such as a store or a family." + (" Or a number in the column “number”." if do == "stay quiet about" else ""))
        what = place("|".join(self.columns[f][0] for f, _ in parts), ", ".join(x for _, x in parts))
        if do == "leave out":
            many = self.leave_out(parts)
            return [base | dict(said=f"{start(what)} is left out: {many:,} lines with a date.")]
        file = next((t for t in self.run.names() if tidy(t) == tidy(number)), None)
        if do == "stay quiet about" and file and not parts:     # everything in it, also dates
            return [base | dict(number=file, said=f"No lines about {file}. The numbers are still on the dashboard.")]
        some = [n for n in ([self.number(number, [f for f, _ in parts])[0]] if number.strip() else self.numbers) if all(self.column(n, f) for f, _ in parts)]
        if not some:
            raise Unclear(f"No number in your files can be split like that: {what}.")
        said = {"focus on": f"The page begins with {what}.", "stay quiet about": f"No lines about {what or named(str(some[0]))}. The numbers are still on the dashboard."}[do]
        return [base | dict(number=str(n), said=said) | dict(zip(("by", "group"), self.on(n, parts))) for n in some]

    def leave_out(self, parts):
        """Takes these out of every file with dates that knows them. Lists stay as they are, and so does the text that you gave."""
        run, gone, kept = self.run, 0, {}
        for t in map(run.table, run.names()):
            mine, facts = np.ones(len(t.rows), bool), run.context(t.name)
            if t.shape not in ("series", "events"):
                continue
            for family, name in parts:
                own = next((c for c in t.columns("thing") if run.family(t.name, c) == family), None)
                about = next(((c, f) for c, f in facts if any(run.family(x, f) == family for x in run.names() if f in run.table(x).kind)), None)
                if own is None and about is None:
                    mine[:] = False
                    break
                mine &= ((t.rows[own] if own else t.rows[about[0]].astype(object).map(facts[about])).astype(object) == name).to_numpy()
            if mine.any():
                if mine.all():
                    raise Unclear("That would leave nothing.")
                kept[t.name] = mine
        for name, mine in kept.items():
            t, (text, _) = run.table(name), load(run.folder / "text", name)
            gone += int(mine.sum())
            if len(text) == len(mine):                          # so that the checkers see the same lines
                save(run.folder / "text", name, text[~mine].reset_index(drop=True))
            rows = t.rows[~mine].reset_index(drop=True)
            rows = rows.assign(**{c: rows[c].cat.remove_unused_categories() for c in t.columns("thing") if isinstance(rows[c].dtype, pd.CategoricalDtype)})
            run.put(Table(t.name, rows, t.kind, t.shape, t.step, t.unsure))
        run.describe([run.table(n) for n in run.names()])
        return gone
