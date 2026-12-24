"""Ways to write a code, and which of them make two lists of codes fit. Shared by the Linker and the Join checker."""
import re
from dataclasses import dataclass

import numpy as np

MOST, FITS, FEW = .98, .6, 3                    # share of a list that a rule must hold for, share that must fit, and how many. With fewer in common it may be chance
TASTE = 500                                     # codes to look at, to see how they are written


@dataclass
class Said:
    """One thing to tell a person. `what` is "rule", "split", "translated" or "ask" from the Linker, and "unmatched" or "twice" from the Join checker."""
    what: str
    file: str
    column: str
    text: str
    also: tuple = ()                            # the file and column at the other end


def tidy(v):
    v = re.sub(r"\s+", " ", str(v)).strip().casefold()
    v = v[:-2] if re.fullmatch(r"\d+\.0", v) else v
    return v.lstrip("0") or "0" if v.isdigit() else v


def share(a, b):
    """The part of the shorter list that is in the longer one, and how many that are."""
    both = len(a & b)
    return both / max(min(len(a), len(b)), 1), both


def ways(keys):
    """Ways to tidy up a list of codes, the simplest first: what it is called, and a function. All of them keep the codes apart."""
    some = sorted(keys)
    out = [("as it is", lambda v: v)]
    signs = lambda v: tidy(re.sub(r"[^0-9a-z]", "", v))
    if any(signs(v) != v for v in some):
        out.append(("without spaces and signs", signs))
    for name, turn in ("in front", lambda v: v), ("behind", lambda v: v[::-1]):
        a, b = min(map(turn, some)), max(map(turn, some))
        n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        gone = re.sub(r"\d+$", "", a[:n])       # digits belong to the code
        if gone and all(len(v) > len(gone) for v in some):
            out.append((f"without “{turn(gone)}” {name}", lambda v, k=len(gone), front=name == "in front": tidy(v[k:] if front else v[:-k])))
    number = lambda v: tidy(max(re.findall(r"\d+", v), key=len, default=v))
    if np.mean([bool(re.search(r"\d{3}", v)) for v in some]) >= MOST and any(number(v) != v for v in some):
        out.append(("only the number", number))
    return [(name, f) for name, f in out if len({f(v) for v in some}) >= MOST * len(some)]


def known_part(v, keys, end=False):
    """The longest known code that a value starts with, or ends with, if a space or a sign comes next to it."""
    places = [m.start() for m in re.finditer(r"[^0-9a-z]", v)]
    for i in places if end else places[::-1]:
        part = v[i + 1:] if end else v[:i]
        if tidy(part) in keys:
            return tidy(part)
    return None


def turned(keys):
    """Each way to tidy up a list of codes, with what comes out: name, function, codes. And whether a code could hold more than one part."""
    return [(n, f, {f(v) for v in keys}) for n, f in ways(keys)], np.mean([bool(re.search(r"\w[^0-9a-z]+\w", v)) for v in sorted(keys)[:TASTE]]) >= .9


def added(keys, known, end):
    """The same few letters that somebody put in front of all known codes, or behind them, such as "SKU-"."""
    short = min(keys, key=len)
    for k in sorted((k for k in known if k != short and (short.startswith(k) if end else short.endswith(k))), key=len, reverse=True):
        more = short[len(k):] if end else short[:-len(k)]
        if all((v.endswith if end else v.startswith)(more) and len(v) > len(more) for v in keys):
            return (lambda v: v[:-len(more)]) if end else (lambda v: v[len(more):]), more
    return None


def fit(one, other):
    """The simplest way to write two lists of codes that makes them fit, as (score, name and function for one, the same for the other)."""
    (a, parts_a), (b, parts_b) = one, other
    best = None

    def judge(cost, x, y, how, much):
        nonlocal best
        if len(x) < MOST * much[0] or len(y) < MOST * much[1]:
            return                              # different things would become the same
        fits, both = share(x, y)
        score = fits + .1 * both / max(len(x | y), 1) - .03 * cost
        if both >= FEW and fits >= FITS and not all(v.isdigit() and len(v) < 3 for v in x & y) and (best is None or score > best[0]):
            best = score, *how

    much = len(a[0][2]), len(b[0][2])
    for i, (n, f, x) in enumerate(a):
        for j, (m, g, y) in enumerate(b):
            if not (i and j) or n == m or n[-5:] == m[-5:] and max(map(len, x & y), default=0) > 2:     # “SKU-” in front of one, and “ART” in front of the other
                judge(i + j, x, y, ((n, f), (m, g)), much)
    for end in False, True:
        for turn, keys, known in (0, a[0][2], b[0][2]), (1, b[0][2], a[0][2]):
            if (more := added(keys, known, end)) is not None:
                how = (f"without “{more[1]}” {'behind' if end else 'in front'}", more[0]), ("as it is", lambda v: v)
                changed = {more[0](v) for v in keys}
                judge(1, *((changed, known) if turn == 0 else (known, changed)), how if turn == 0 else how[::-1], much)
    for name, end in ("only the start", False), ("only the end", True):         # as in "1001 blue", also after something else is taken off: "SKU-1001 blue"
        for i, (n, f, x) in enumerate(a) if parts_a else []:
            part = lambda v, f=f, keys=b[0][2], end=end: known_part(f(v), keys, end) or f(v)
            judge(3 + i, {part(v) for v in a[0][2]}, b[0][2], ((name if i == 0 else f"{n}, and {name}", part), b[0][:2]), much)
        for i, (n, f, y) in enumerate(b) if parts_b else []:
            part = lambda v, f=f, keys=a[0][2], end=end: known_part(f(v), keys, end) or f(v)
            judge(3 + i, a[0][2], {part(v) for v in b[0][2]}, (a[0][:2], (name if i == 0 else f"{n}, and {name}", part)), much)
    return best


def in_parts(keys, groups):
    """Do codes such as S01-1001 hold two things, of which at least one is known? Gives the group of the start and of the end, and a function that takes a code apart."""
    found = []
    for end in False, True:
        fits = []
        for g in groups:
            parts = [known_part(v, g.keys, end) for v in keys]
            some = {p for p in parts if p}
            if np.mean([p is not None for p in parts]) >= .9 and len(some) >= min(FEW, len(g.keys)) and 1 < len(some) < .9 * len(keys):
                fits.append((len(some), g))
        found.append(max(fits, key=lambda x: x[0])[1] if fits else None)
    start, end = found
    if start is None and end is None or start is end:
        return None

    def apart(v):
        a = known_part(v, start.keys) if start else None
        b = known_part(v, end.keys, True) if end else None
        a = a if start else re.sub(r"[^0-9a-z]+$", "", v[:-len(b)]) if b else None
        b = b if end else re.sub(r"^[^0-9a-z]+", "", v[len(a):]) if a else None
        return a or None, b or None

    rest = {apart(v)[start is not None] for v in keys} if start is None or end is None else {1, 2}
    return (start, end, apart) if 1 < len(rest) < .9 * len(keys) else None
