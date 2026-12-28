"""Dashboard checker: opens what the page will show, adds it up, and does the same sums again straight from your files.

Reads   boards and the files in the folder `board`, the text of your files, and the forecasts
Writes  boards_checked
Cares   about what a person will see, and not about how anybody got to it

It uses none of the shared tools for dates, sums or words. A number that does not agree is left out of the dashboard, and the page says so.
"""
import base64
import gzip
import json

import numpy as np
import pandas as pd

from ..second_look import Own

CLOSE = .01                                     # of the largest week, for what rounding does
EACH = 8                                        # names of each kind: the largest one, the smallest one, and others in between


def work(run):
    own, boards = Own(run), run.read("boards")

    def one(file):
        try:
            return check(own, json.loads((run.folder / file).read_text(encoding="utf-8")))
        except Exception as error:
            return f"it could not be worked out again ({type(error).__name__})"
    run.write("boards_checked", [(number, "no" if wrong else "yes", wrong) for number, wrong in zip(boards.number, run.share("boards", boards.file, one))])


def check(own, board):
    """What is wrong with this number, or nothing."""
    dates = [pd.DatetimeIndex(board[k]) for k in ("real", "ahead")]
    many, days = sum(map(len, dates)), board["step"]
    values = opened(board["values"], "<f4").reshape(-1, many)
    codes = opened(board["codes"], "<i4").reshape(len(board["ways"]), len(values))
    if len(values) != board["things"]:
        return "there are not as many things as there should be"
    if np.diff(np.concatenate([d.to_numpy() for d in dates])).min(initial=np.timedelta64(1, "D")) <= np.timedelta64(0, "D"):
        return "the dates do not follow each other"
    number, things, asked = board["number"], own.about(board["number"])[3], [("", "", np.ones(len(values), bool))]
    for way, code in zip(board["ways"], codes):
        size = np.bincount(code, np.abs(values).sum(axis=1), len(way["names"]))
        for k in np.argsort(-size)[np.unique(np.linspace(0, len(size) - 1, EACH).astype(int))]:
            if not way["names"][k].startswith("("):             # "(not in the list)" and "(the smaller ones)" are in no file
                asked.append((way["name"].replace(" ", "_") if way["name"] not in things else way["name"], way["names"][k], code == k))
    for by, name, mine in asked:
        by = next((c for f in own.columns.values() for c in f if c.replace("_", " ") == by.replace("_", " ")), by)
        shown = values[mine].sum(axis=0)
        real = happened(own, number, by, name, dates[0], days)
        off = np.abs(shown[:len(dates[0])] - real)
        if off.max() > max(CLOSE * np.abs(real).max(), 1e-6):
            return f"in the {'week' if days <= 7 else 'step'} of {dates[0][off.argmax()]:%Y-%m-%d} it is {real[off.argmax()]:,.5g}, and not {shown[off.argmax()]:,.5g}" + (f", for {name}" if by else "")
        if len(dates[1]):
            said = together(own.said(number, by, name), dates[1], days, own.level(number))
            off = np.abs(shown[len(dates[0]):] - said)
            if off.max() > max(CLOSE * np.abs(said).max(), 1e-6):
                return "the forecast is not the one that was made" + (f", for {name}" if by else "")
    return ""


def opened(text, kind):
    return np.frombuffer(gzip.decompress(base64.b64decode(text)), kind).astype(float if kind == "<f4" else int)


def happened(own, number, by, name, dates, days):
    """What happened in each of these steps, for everything or for one name."""
    file, column, when, things = own.about(number)
    if not own.level(number):
        return together(own.real(number, by, name), dates, days, False, own.numbers[number].events == "yes")
    table = own.once(("filled", number), lambda: own.wide(number).ffill())                  # a level stays what it was until somebody writes down another one
    parts = {c: pd.Series([x.split(", ")[k] if len(things) > 1 else x for x in table.columns]) for k, c in enumerate(things)}
    return together(table.loc[:, own.among(file, things, by, name, parts)].sum(axis=1), dates, days, True)


def together(x, dates, days, level, events=False):
    """Days that are put together in weeks: added up, or how it was at the end of the week."""
    if days >= 7 and not events:
        return x.reindex(dates).fillna(0).to_numpy(float)
    week = (x.index - dates[0]).days // 7
    x = x[week >= 0].groupby(week[week >= 0])
    return (x.last() if level else x.sum()).reindex(range(len(dates))).fillna(0).to_numpy(float)
