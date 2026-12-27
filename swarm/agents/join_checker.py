"""Join checker: lists the rows that still match nothing in the other files.

Reads   things, tables, columns, and the rows of every file
Writes  unmatched, and questions about the worst of them
Cares   that no row drops out unseen, and that nothing counts twice
"""
import numpy as np

from ..tools.cells import different, names_in

LARGE = .01                                     # share of the rows of a file, before a person hears about it
ELSEWHERE, HALF = .1, .5                        # with more than this unknown, it is a list of something else: if another list knows them all, or if the file is a list itself


def work(run):
    out, tables = [], [run.table(name) for name in run.names()]
    lists = [(t, c) for t in tables if t.shape == "facts" for c in t.columns("thing") if t.rows[c].nunique() > .7 * len(t.rows)]
    for t in tables:
        for c in t.columns("thing"):
            found = []
            for other, name in lists:
                if other is t or run.family(t.name, c) != run.family(other.name, name):
                    continue
                place, names = different(t.rows[c])
                there = names_in(other.rows[name])
                known = [n in there for n in names]
                lost = [k for k, fine in enumerate(known) if not fine]
                rows = int(np.isin(place, lost).sum())
                found.append((t.name, c, other.name, rows, len(t.rows), rows / max(len(t.rows), 1), ", ".join(map(str, names[lost[:3]]))))
            most = ELSEWHERE if any(row[5] < LARGE for row in found) else HALF if (t, c) in lists else 1
            out += [row for row in found if row[3] and row[5] <= most]
    out.sort(key=lambda row: -row[5])
    run.write("unmatched", out)
    for file, _, other, rows, many, part, examples in [row for row in out if row[5] >= LARGE][:3]:
        run.ask("Join checker", file, f"{part:.0%} of the rows in {file} are about something that {other} does not know, such as {examples}. Should {other} have them?")
