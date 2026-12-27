"""Costs: what a piece costs to make, to buy and to send, and what a whole split of the work costs with it."""
import numpy as np
import pandas as pd


def freight(m):
    """What a piece of each item costs on each way of each leg (items x ways): a part for the item, such as its weight, and a part for the way. So it is also known for items that never went there."""
    items, code = np.unique(m.items, return_inverse=True)
    s = m.shipments[(m.shipments.freight > 0) & (m.shipments.pieces > 0)]
    if not len(s):
        return np.zeros((len(items), len(m.ways))), code
    g = s.assign(one=code[s.to_cell]).groupby(["one", "way"])
    x = np.log(g.freight.sum() / g.pieces.sum()).reset_index(name="y")
    item, way = np.zeros(len(items)), np.zeros(len(m.ways))
    mean = lambda k, y, size: np.bincount(k, y, size) / np.maximum(np.bincount(k, minlength=size), 1)
    for _ in range(100):
        item = mean(x.one, x.y - way[x.way], len(item))
        way = mean(x.way, x.y - item[x.one], len(way))
    return np.exp(item[:, None] + way[None]), code


def steady(m, demand, links, piece=None):
    """What a split costs once it has settled, what is then made in each cell, and what goes over each link: from the customers back, with every source giving its share."""
    cost, code = freight(m) if piece is None else piece
    to, source, share, way = (links[c].to_numpy() for c in ("to", "source", "share", "way"))
    makes, into, part, much = m.made.any(axis=1), *(m.parts[c].to_numpy() for c in ("into", "part", "much"))
    need = demand.astype(float)
    for _ in range(12):
        new = demand + np.bincount(part, (need * makes)[into] * much, len(need)) + np.bincount(source, need[to] * share, len(need))
        if np.allclose(new, need):
            break
        need = new
    sent, made = need[to] * share, need * makes
    return float(sent @ (cost[code[to], way] + np.nan_to_num(m.costs("price"))[source]) + made @ np.nan_to_num(m.costs("cost"))), made, sent


def cheapest(m, demand, limit, same_suppliers=False):
    """The cheapest split, worked out for all items, plants, suppliers and legs at once, because they share the machines of a plant (linear programming).

    A plant can make what it has made before, a supplier can send what it has a price for, and a leg can only be used if something went over it before. `limit` is what each place can
    make in all weeks together. Returns links like those of the map, or None if there is no answer or no scipy.
    """
    try:
        from scipy.optimize import linprog                                                  # only here, so that everything else works without it
        from scipy.sparse import coo_matrix
    except Exception:                                                                       # not only ImportError. A damaged one can stop with anything
        return None
    cost, code = freight(m)
    price, make, makes = m.costs("price"), np.nan_to_num(m.costs("cost")), np.flatnonzero(m.made.any(axis=1))
    legs = {k: g.index.to_numpy() for k, g in m.ways.groupby(["from", "to"])}
    could = {}                                                                              # the cells that each item can come from
    for c in set(makes) | (set() if same_suppliers else set(np.flatnonzero(~np.isnan(price)))):
        could.setdefault(m.items[c], set()).add(c)
    flows = []
    for to, sources in m.links.groupby("to").source:
        for a in (could.get(m.items[to], set()) | set(sources)) - {to}:
            if (leg := legs.get((m.places[a], m.places[to]))) is not None:
                way = leg[cost[code[to], leg].argmin()]
                flows.append((to, a, way, cost[code[to], way] + np.nan_to_num(price[a])))
    if not flows:
        return None
    to, source, way, each = (np.array(x) for x in zip(*flows))
    n, f = len(makes), len(flows)
    made = pd.Index(makes).get_indexer(m.parts["into"])
    rows = np.unique(np.r_[makes, to])                                                      # whatever comes in or is made at a place goes out, is sold or is used there
    row = np.full(len(m.cells), -1)
    row[rows] = np.arange(len(rows))
    r, c, v = np.r_[row[makes], row[m.parts.part], row[to], row[source]], np.r_[np.arange(n), made, n + np.arange(f), n + np.arange(f)], np.r_[np.ones(n), -m.parts.much, np.ones(f), -np.ones(f)]
    r, c, v = (x[(r >= 0) & (c >= 0)] for x in (r, c, v))
    used = np.unique(m.place[makes])
    room = np.zeros((len(used), n + f))
    room[np.searchsorted(used, m.place[makes]), np.arange(n)] = 1
    got = linprog(np.r_[make[makes], each], room, np.minimum(limit[used], 1e12), coo_matrix((v, (r, c)), (len(rows), n + f)).tocsr(), demand[rows], method="highs")
    if not got.success:
        return None
    new = pd.DataFrame(dict(to=to, source=source, way=way, pieces=got.x[n:]))
    total = new.groupby("to").pieces.transform("sum")
    new["share"] = new.pieces / total.where(total > 0)
    kept = m.links[m.links.to.isin(new.to[(total <= 0)])]                                   # not needed at all in this plan: as it was
    out = pd.concat([new[new.share > .01], kept])[["to", "source", "share", "way"]].reset_index(drop=True)
    return out.assign(share=out.share / out.groupby("to").share.transform("sum"))
