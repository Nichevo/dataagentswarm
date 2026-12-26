"""Words: how to say a number, a date, a change or a part of the data in plain English."""
import re

import pandas as pd

SAME = .03                                      # a change of less than 3% is not worth a sentence


def named(number):
    """ "stock.on_hand" becomes "stock (on hand)", "requests.requests" just "requests", and "orders.count by ordered" becomes "the number of orders"."""
    file, _, column = number.partition(".")
    column, by, when = column.partition(" by ")
    if by and column == "count":
        return f"the number of {file}"
    return file if column == file else f"{file} ({column.replace('_', ' ')})"


def plural(word):
    word = word.replace("_", " ")
    return word if word.endswith("s") else word[:-1] + "ies" if word.endswith("y") and word[-2:-1] not in "aeiou" else word + "s"


LITTLE = ("by", "to", "from", "via", "at", "in", "out", "for", "with")                       # columns with such a name do not say what is in them


def one_of(column, value):
    """ "item 1001", but "family 1" and not "family family 1", and "sea" and not "by sea"."""
    column = re.split(r" of ", column.replace("_", " "))[0]
    says = str(value).lower()
    return str(value) if says.startswith(column.lower()) or column.lower() in (*LITTLE, *says.split()) else f"{column} {value}"


def place(by, group):
    """ "item 1001 in store S1". `by` and `group` hold the columns and the values, the widest first."""
    if not by:
        return ""
    columns = by.split("|")
    values = [group] if len(columns) == 1 else group.split(", ")
    return " in ".join(one_of(c, v) for c, v in reversed(list(zip(columns, values))))


def subject(r):
    """What a line of a person is about: "sales (units) of family 1, from 1 Jul 2026 to 31 Aug 2026"."""
    who = f" of {place(r.by, r.group)}" if r.by and r.group != "each" else ""
    return f"{named(r.number)}{who}" + (f", from {date(r.first)}" if pd.notna(r.first) else "") + (f"{' to' if pd.notna(r.first) else ', until'} {date(r.until)}" if pd.notna(r.until) else "")


def kinds(things):
    """ "items", or "pairs of store and item"."""
    return plural(things[0]) if len(things) == 1 else f"{'pairs' if len(things) == 2 else 'combinations'} of {' and '.join(c.replace('_', ' ') for c in things)}"


def date(d):
    d = pd.Timestamp(d)
    return f"{d.day} {d:%b %Y}"


def change(size, sure=0.):
    """ "about 9% higher". If it is not surely more than nothing, it is "about the same"."""
    return "about the same" if abs(size) < max(SAME, sure) else f"about {100 * abs(size):.0f}% {'higher' if size > 0 else 'lower'}"


def amount(v):
    """A number with as many digits as anybody can use."""
    if pd.isna(v):
        return "-"
    return f"{v:,.0f}" if abs(v) >= 100 or v == round(v) else f"{v:,.3g}"


def percent(v):
    return "" if pd.isna(v) else f"{100 * v:.0f}%"


def days(many):
    return f"{many:.0f} day{'' if round(many) == 1 else 's'}"


def period(step):
    """Over how long an amount is added up, if there is one number every so many days."""
    return "in 4 weeks" if step < 28 else "in a month" if step < 32 else "in a quarter" if step < 93 else "in a year" if step > 360 else f"in {step:.0f} days"


def a_list(words, most=3):
    words = list(map(str, words))
    if len(words) > most + 1:
        return f"{', '.join(words[:most])} and {len(words) - most} more"
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}" if words else ""


def start(text):
    return text[:1].upper() + text[1:]
