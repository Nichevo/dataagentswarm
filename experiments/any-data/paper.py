"""How a table of dates x things goes on paper: one line for each thing, and one column for each date.

Written with a line for every number, 20 stores by 1,000 items and a year and a half of weeks are 1.6 million lines, and Excel stops at one million.
In this way they are 20,000 lines, a quarter of the size, and read and written several times as quickly.

Each number has a file of its own, such as history/sales.units.csv, because one can have a date for every day and another one for every month.
"""
import re
from pathlib import Path
from zlib import crc32

import pandas as pd

from connecting import name_of


def on_paper(x, **labels):
    """The lines for one table. `labels` come first on each of them."""
    lines = x.T.set_axis([f"{day:%Y-%m-%d}" for day in x.index], axis=1).reset_index(drop=True)
    return pd.concat([pd.DataFrame({**labels, "thing": list(map(name_of, x.columns))}, lines.index), lines], axis=1)


def one_file(parts):
    """The lines of several tables together, with the dates in order. A date that a table does not have stays empty."""
    lines = pd.concat(parts, ignore_index=True)
    dates = sorted(c for c in lines if c[:2].isdigit())
    return lines[[c for c in lines if c not in dates] + dates]


def file_name(about):
    """The name of the file for a number. Not every letter that a column may have in its name can be in the name of a file."""
    name = re.sub(r'[<>:"/\\|?*]', "_", about)
    return f"{name}.csv" if name == about else f"{name}-{crc32(about.encode()):08x}.csv"


def put_away(folder, tables):
    """Writes the table of each number in its own file."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for about, table in tables.items():
        table.to_csv(folder / file_name(about), index=False, float_format="%.6g")


def tidy_up(folder, numbers):
    """Takes away the files of numbers that are gone."""
    for file in set(Path(folder).glob("*.csv")) - {Path(folder) / file_name(about) for about in numbers}:
        file.unlink()


def by_date(file, *labels):
    """Such a file as a table again, still with one line for each thing. `labels` say what the lines are about."""
    labels = [*labels, "thing"]
    dates = [c for c in pd.read_csv(file, nrows=0) if c not in labels]
    lines = pd.read_csv(file, dtype=dict.fromkeys(labels, "category"), keep_default_na=False, na_values=dict.fromkeys(dates, [""]))
    names = [pd.to_datetime(lines[c].astype(object)) if c == "made_on" else lines[c].astype(object) for c in labels]
    index = pd.Index(names[0]) if len(names) == 1 else pd.MultiIndex.from_arrays(names, names=labels)
    return lines[dates].astype(float).set_axis(index).set_axis(pd.DatetimeIndex(dates), axis=1)


class Papers(dict):
    """The tables of all numbers in one folder. A file is only read when somebody asks for that number."""

    def __init__(self, folder, *labels):
        self.folder, self.labels = Path(folder), labels

    def __missing__(self, about):
        if not (self.folder / file_name(about)).exists():
            raise KeyError(about)
        self[about] = by_date(self.folder / file_name(about), *self.labels)
        return self[about]
