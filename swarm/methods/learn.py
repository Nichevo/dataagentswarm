"""A model that learns from examples: LightGBM, or scikit-learn if that is what there is. Without both nothing is missing, except that the methods that need one cannot be chosen.

A library can also be there and not start, for example if it lacks a file of Windows. That is the same as not there. Nothing is ever installed or downloaded.
"""
import importlib


def find(name):
    try:
        return importlib.import_module(name)
    except Exception:                           # not only ImportError. A damaged one can stop with anything
        return None


def can_learn():
    return bool(find("lightgbm") or find("sklearn.ensemble"))


def with_lightgbm(x, y, weight, setting, rounds, labels, kept):
    lightgbm = find("lightgbm")
    if "sorted" not in kept:
        kept["sorted"] = lightgbm.Dataset(x, y, weight=weight, categorical_feature=labels or "auto", params=dict(max_bin=setting["max_bin"], verbose=-1, num_threads=1), free_raw_data=False)
    model = lightgbm.train(setting, kept["sorted"], rounds)
    return lambda ask: model.predict(ask, num_threads=1)


def with_sklearn(x, y, weight, setting, rounds, labels, _):
    """The same settings, as far as scikit-learn knows them."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from threadpoolctl import threadpool_limits
    goal = dict(quantile=dict(loss="quantile", quantile=setting.get("alpha")), tweedie=dict(loss="poisson"), l2=dict(loss="squared_error"))[setting["objective"]]
    model = HistGradientBoostingRegressor(**goal, learning_rate=setting["learning_rate"], max_iter=rounds, max_leaf_nodes=setting["num_leaves"], min_samples_leaf=setting["min_data_in_leaf"],
                                          max_features=setting["feature_fraction"], l2_regularization=setting["lambda_l2"], max_bins=min(setting["max_bin"], 255), early_stopping=False, random_state=setting["seed"])
    few = [c for c in labels if 0 <= x[:, c].min() and x[:, c].max() < model.max_bins]           # it takes no codes above that. Those are used as numbers
    model.set_params(categorical_features=few or None)
    with threadpool_limits(1):
        model.fit(x, y, sample_weight=weight)

    def predict(ask):
        with threadpool_limits(1):
            return model.predict(ask)
    return predict


def learn(x, y, weight, setting, rounds, labels=(), kept=None):
    """Learns from the examples, and returns a function that says what comes out. `labels` are columns with a code in place of a number. `kept` is an empty dictionary that goes with these examples, so
    that they are only sorted once for several models. If one library fails while it works, the other one gets its turn."""
    failed = None
    for name, way in (("lightgbm", with_lightgbm), ("sklearn.ensemble", with_sklearn)):
        if find(name):
            try:
                return way(x, y, weight, setting, rounds, list(labels), {} if kept is None else kept)
            except MemoryError:
                raise
            except Exception as error:
                failed = error
    raise failed or ImportError("no library that learns")
