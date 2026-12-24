"""The Join checker: would putting the files together go well?

    files, said = check(files, links)           `files` and `links` come from the Linker

It looks for rows that match nothing in the list that they belong to, and for things that are in a list twice, so that everything about them would count twice. Of those, only one
line is kept. What it found and did is in `said`.
"""
import pandas as pd

from codes import Said, tidy


def check(files, links):
    files, said = dict(files), []
    for link in links:
        lists = [c for c in link.columns if c.in_list and files[c.file][c.name].nunique() > .7 * len(files[c.file])]
        for c in lists:
            files[c.file] = once(files[c.file], c, said)
        for c in link.columns:
            said += [found for other in lists if c.file != other.file and (found := unknown(files, c, other))]
    return files, said


def once(raw, c, said):
    """The list with one line for each thing."""
    again = raw[raw[c.name].duplicated(keep=False) & raw[c.name].notna()]
    if not len(again):
        return raw
    different = raw.drop_duplicates()
    left = different[different[c.name].duplicated(keep=False)]
    said.append(Said("twice", c.file, c.name, f"{again[c.name].nunique()} of them are in {c.file} more than once, such as {', '.join(map(str, pd.unique(again[c.name])[:3]))}. " +
                     ("The lines do not say the same, so the first one is used until somebody says which is right" if len(left) else "The lines are the same, so one is enough")))
    return different.drop_duplicates(c.name) if len(left) else different


def unknown(files, c, other):
    """The rows that are about something the list does not have."""
    column, there = files[c.file][c.name].dropna(), set(files[other.file][other.name].dropna().map(tidy))
    missing = column[~column.map({v: tidy(v) in there for v in column.unique()})]
    if len(missing):
        return Said("unmatched", c.file, c.name, f"{len(missing) / len(column):.1%} of the rows are about {missing.nunique()} that {other.file} does not know, such as {missing.iloc[0]}", (other.file, other.name))
