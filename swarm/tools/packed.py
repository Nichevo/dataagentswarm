"""Packed: numbers for the dashboard, small enough to go on a page, and the part of them that belongs to one group."""
import base64
import gzip

import numpy as np


def squeeze(x):
    """Rows of numbers as text, the lowest byte first."""
    return base64.b64encode(gzip.compress(x.astype(x.dtype.newbyteorder("<")).tobytes(), 6, mtime=0)).decode()


def opened(board):
    """What was squeezed: the numbers (things x dates), and which name each thing has (ways x things)."""
    read = lambda text, kind: np.frombuffer(gzip.decompress(base64.b64decode(text)), kind)
    return read(board["values"], "<f4").reshape(board["things"], -1), read(board["codes"], "<i4").reshape(len(board["ways"]), board["things"])


def part(board, key, name):
    """The part of a number that belongs to one group, such as one family, with nothing about the others. None if the number does not know this group."""
    values, codes = opened(board)
    use = np.zeros(board["things"], bool)
    for way, code in zip(board["ways"], codes):                                     # there can be two, such as a store that sends and a store that gets
        use |= code == (way["names"].index(name) if way["key"] == key and name in way["names"] else -1)
    if not use.any():
        return None
    ways, new, off = [], [], {what: {"": {name: board[what].get(key, {}).get(name)}} for what in ("miss", "reach")}
    for way, code in zip(board["ways"], codes):
        names, short = np.unique(code[use], return_inverse=True)
        if way["key"] == key and len(names) == 1:                                   # every line on the page has this name, so nobody needs to pick it
            continue
        ways.append(way | dict(names=[way["names"][k] for k in names]))
        new.append(short)
        whole = {way["names"][k] for k in set(names) - set(code[~use])}             # how far off a store is in all does not say how far off it is for one family
        for what in off:
            off[what][way["key"]] = {n: m for n, m in board[what].get(way["key"], {}).items() if n in whole}
    own = [np.array(w["names"], object)[c] for w, c in zip(board["ways"], codes) if w["own"]]
    pairs = {", ".join(x) for x in zip(*(x[use] for x in own))}
    for what in off:
        off[what]["*"] = {n: m for n, m in board[what].get("*", {}).items() if n in pairs}
    place = np.cumsum(use) - 1
    return board | dict(ways=ways, codes=squeeze(np.array(new, np.int32)), values=squeeze(values[use]), things=int(use.sum()),
                        **{what: {k: m for k, m in some.items() if m and None not in m.values()} for what, some in off.items()}, out={str(place[int(k)]): d for k, d in board["out"].items() if use[int(k)]})
