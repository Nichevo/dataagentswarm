"""Which plant should make what, and who should get it from where?

The map says what is possible: a plant can make what it has made before, a supplier can send what it has a price for, and a leg can only be
used if something went over it before. Within that, the cheapest split is worked out for all products, plants, suppliers and legs at once,
because they share the machines of a plant (linear programming).

Cheapest is not always best. Everybody has to get used to a new split, and if one plant makes more, more is lost when it stops. So each
split is played (planning.py) before anybody changes anything: at once or slowly, and with a plant that stands still.
"""
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

FULL = .9                                               # the share of its machines that a plant should not go over


def freight_of(m):
    """What a piece of each item costs on each way of each leg: a part for the item (its weight), and a part for the way. So it is also known for items that never went there."""
    s = m.shipments[(m.shipments.freight > 0) & (m.shipments.pieces > 0)]
    way = s.merge(m.ways.reset_index()[["from", "to", "by", "index"]])
    x = np.log(way.groupby(["item", "index"]).freight.sum() / way.groupby(["item", "index"]).pieces.sum()).reset_index(name="y")
    item, leg = np.zeros(len(m.items)), np.zeros(len(m.ways))
    for _ in range(100):
        item = (np.bincount(x["item"], x.y - leg[x["index"]], len(item)) / np.maximum(np.bincount(x["item"], minlength=len(item)), 1))
        leg = (np.bincount(x["index"], x.y - item[x["item"]], len(leg)) / np.maximum(np.bincount(x["index"], minlength=len(leg)), 1))
    return np.exp(item[:, None] + leg[None])


def split(m, demand, limit, weeks, same_suppliers=False):
    """The cheapest split. `demand` is items x places for all weeks together, `limit` what each plant can make in a week. With `same_suppliers`, every plant keeps the suppliers that it has.
    Returns the links (item, from, to, share, by), what each plant makes, and the costs."""
    cost, makes = freight_of(m), m.made.any(axis=2)
    legs = {k: list(g.index) for k, g in m.ways.groupby(["from", "to"])}
    today = set(zip(m.links["item"], m.links["to"]))
    plants = np.flatnonzero(makes.any(axis=0))
    sellers = {r: np.flatnonzero(np.isfinite(m.price[r])) for r in range(len(m.items))}
    flows, making = [], [(i, q) for i, q in zip(*np.nonzero(makes))]
    for i, to in sorted(today):
        sources = set(np.flatnonzero(makes[i])) | (set() if same_suppliers else set(sellers[i]))
        sources |= set(m.links["from"][(m.links["item"] == i) & (m.links["to"] == to)])
        for a in sources - {to}:
            if (a, to) in legs:
                way = min(legs[a, to], key=lambda k: cost[i, k])
                flows.append((i, a, to, way, cost[i, way] + np.nan_to_num(m.price[i, a])))
    n, f = len(making), len(flows)
    c = np.array([np.nan_to_num(m.make[i, q]) for i, q in making] + [x[4] for x in flows])
    # Whatever comes in or is made at a place goes out, is sold or is used there
    row = {k: j for j, k in enumerate(sorted(set(making) | {(x[0], x[2]) for x in flows}))}
    rows, cols, values = [], [], []
    def put(key, col, value):
        if key in row:
            rows.append(row[key]), cols.append(col), values.append(value)
    for j, (i, q) in enumerate(making):
        put((i, q), j, 1)
        for part in np.flatnonzero(m.recipe[i]):
            put((part, q), j, -m.recipe[i, part])
    for j, (i, a, b, _, _) in enumerate(flows, n):
        put((i, b), j, 1)
        put((i, a), j, -1)
    equal, right = coo_matrix((values, (rows, cols)), (len(row), n + f)), np.array([demand[k] for k in row])
    room = np.array([[float(q == p) for _, q in making] + [0] * f for p in plants])
    most = np.where(np.isfinite(limit[plants]), limit[plants], 1e12) * weeks * FULL
    got = linprog(c, room, most, equal.tocsr(), right, method="highs")
    if not got.success:
        return None
    made = np.zeros(makes.shape)
    made[tuple(np.array(making).T)] = got.x[:n]
    new = pd.DataFrame([(*x[:3], v, m.ways["by"].iloc[x[3]]) for x, v in zip(flows, got.x[n:])], columns=["item", "from", "to", "pieces", "by"])
    total = new.groupby(["item", "to"]).pieces.transform("sum")
    new["share"] = new.pieces / total.where(total > 0)
    kept = m.links.merge(new.loc[total <= 0, ["item", "to"]].drop_duplicates())                           # not needed at all in this plan: as it was
    return pd.concat([new[new.share > .01], kept])[["item", "from", "to", "share", "by"]].reset_index(drop=True), made, float(got.fun)


def steady(m, demand, links):
    """What a split costs once it has settled, and what each plant then makes: from the customers back, with every source giving its share."""
    piece, makes = freight_of(m), m.made.any(axis=2)
    way = m.ways.reset_index().set_index(["from", "to", "by"])["index"].reindex(pd.MultiIndex.from_frame(links[["from", "to", "by"]])).to_numpy(int)
    item, source, to, share = (links[c].to_numpy() for c in ("item", "from", "to", "share"))
    need = demand.copy()
    for _ in range(12):
        new = demand + m.recipe.T @ (need * makes)
        np.add.at(new, (item, source), need[item, to] * share)
        if np.allclose(new, need):
            break
        need = new
    sent = need[item, to] * share
    return float(sent @ (piece[item, way] + np.nan_to_num(m.price)[item, source]) + np.nansum(need * makes * np.nan_to_num(m.make))), need * makes, sent


def whose(m, links, made):
    """The share of what each place gets that was made in each plant: items x places x plants (as places)."""
    out = np.zeros((*made.shape, made.shape[1]))
    share = made / np.maximum(made.sum(axis=1, keepdims=True), 1e-9)
    for q in range(made.shape[1]):
        out[:, q, q] = share[:, q] > 0
    for _ in range(4):                                                                                      # through warehouses
        new = np.zeros(out.shape)
        np.add.at(new, (links["item"], links["to"]), out[links["item"], links["from"]] * links["share"].to_numpy()[:, None])
        out = np.where(made[:, :, None] > 0, out, new)
    return out
