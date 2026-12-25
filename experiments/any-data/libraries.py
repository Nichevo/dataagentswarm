"""Libraries that are not always there, and the way around each of them. Every one has at most one spare, and only where a test showed that it pays.

    python libraries.py         what is on this PC, and what the brains do about the rest

Only numpy and pandas are needed. A library can also be there and not start, for example if it lacks a file of Windows. That is the same as not there, and it is found out before
the work begins. Nothing is ever installed or downloaded by the brains. They only say what a person could type.
"""
import importlib
import sys

NEEDED = ("numpy", "pandas")
WAY_AROUND = {                                  # what it is for, and what happens without it
    "lightgbm": ("one model that learns from all things together", "scikit-learn does the same work, a little slower"),
    "sklearn": ("the spare for LightGBM", "nothing changes, as long as LightGBM is there"),
    "onnxruntime": ("a small model that others have already trained", "nothing is missing, except that the brains cannot choose this method"),
    "psutil": ("how much memory each brain takes", "at most two brains work at once, and nobody watches the memory"),
}
BOTH = "the simpler methods do it alone. With thousands of items the forecast can be further off"
TYPE = {"sklearn": "scikit-learn"}              # its name if you want to install it
WRONG = {}                                      # why a library is not used


def find(name):
    """The library, or None if it is not there or does not start."""
    if name in WRONG:
        return None
    try:
        return importlib.import_module(name)
    except Exception as error:                  # not only ImportError. A damaged one can stop with anything
        WRONG[name] = "not there" if isinstance(error, ModuleNotFoundError) and error.name == name else f"there, but it does not start ({type(error).__name__})"
        return None


# A model that learns from examples. LightGBM, or else scikit-learn

def can_learn():
    return find("lightgbm") is not None or find("sklearn.ensemble") is not None


def with_lightgbm(x, y, weight, setting, rounds, labels):
    lightgbm = find("lightgbm")
    learn = lightgbm.Dataset(x, y, weight=weight, categorical_feature=labels or "auto", params=dict(max_bin=setting["max_bin"], verbose=-1, num_threads=1), free_raw_data=False)
    model = lightgbm.train(setting, learn, rounds)
    return lambda ask: model.predict(ask, num_threads=1)


def with_sklearn(x, y, weight, setting, rounds, labels):
    """The same settings, as far as scikit-learn knows them."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from threadpoolctl import threadpool_limits
    goal = dict(quantile=dict(loss="quantile", quantile=setting.get("alpha")), tweedie=dict(loss="poisson"), l2=dict(loss="squared_error"))[setting["objective"]]
    model = HistGradientBoostingRegressor(**goal, learning_rate=setting["learning_rate"], max_iter=rounds, max_leaf_nodes=setting["num_leaves"], min_samples_leaf=setting["min_data_in_leaf"], max_features=setting["feature_fraction"],
                                          l2_regularization=setting["lambda_l2"], max_bins=min(setting["max_bin"], 255), early_stopping=False, random_state=setting["seed"])
    few = [c for c in labels if 0 <= x[:, c].min() and x[:, c].max() < model.max_bins]           # it takes no codes above that. Those are used as numbers
    model.set_params(categorical_features=few or None)
    with threadpool_limits(1):
        model.fit(x, y, sample_weight=weight)

    def predict(ask):
        with threadpool_limits(1):
            return model.predict(ask)
    return predict


def learn(x, y, weight, setting, rounds, labels=()):
    """Learns from the examples, and returns a function that says what comes out. `labels` are columns with a code in place of a number. If one library fails while it works, the other one gets its turn."""
    ways = [(name, way) for name, way in (("lightgbm", with_lightgbm), ("sklearn.ensemble", with_sklearn)) if find(name)]
    for name, way in ways:
        try:
            return way(x, y, weight, setting, rounds, list(labels))
        except MemoryError:
            raise
        except Exception as error:
            WRONG[name] = f"there, but it failed while it worked ({type(error).__name__})"
            if name == ways[-1][0]:
                raise


def try_out():
    """A very small piece of work, to see before a run if the library that learns really works."""
    if can_learn():
        import numpy as np
        try:
            learn(np.arange(80.).reshape(40, 2), np.arange(40.), None, dict(objective="l2", learning_rate=.1, num_leaves=3, min_data_in_leaf=5, feature_fraction=1., lambda_l2=1., max_bin=15, num_threads=1, seed=0, verbose=-1), 2)
        except Exception:                       # why is in WRONG now
            pass


# Memory. Without psutil nobody knows, and then the brains are careful

def memory_left():
    """How much memory is free, as a number of bytes and as a part of everything. None if nobody knows."""
    psutil = find("psutil")
    if psutil is None:
        return None
    now = psutil.virtual_memory()
    return now.available, now.available / now.total


def looker(pid):
    """A function that says how much memory a process takes by itself, in bytes. 0 if nobody knows, or if it has just ended."""
    psutil = find("psutil")
    if psutil is None:
        return lambda: 0
    process = psutil.Process(pid)

    def look():
        try:
            m = process.memory_info()
            return getattr(m, "private", m.rss - getattr(m, "shared", 0))
        except psutil.Error:
            return 0
    return look


AT_ONCE = 2                                     # brains, if nobody can see how much memory they take


# What to tell a person

def missing():
    """A line for each library that would make a difference and is not used, with what a person could do about it."""
    out = []
    try_out()
    for name, (what, instead) in WAY_AROUND.items():
        if find(name) is None and name != "sklearn":
            if name == "lightgbm" and find("sklearn.ensemble") is None:
                instead = BOTH
            out.append((name, f"The library {name} is {WRONG[name]}. It is for {what}. Without it, {instead}. To get it, type: conda install -c conda-forge {TYPE.get(name, name)}"))
    return out


def check():
    """Stops with one plain sentence if the brains cannot start on this PC."""
    needed = [name for name in NEEDED if find(name) is None]
    if needed:
        sys.exit("The brains cannot start, because " + " and ".join(f"{name} is {WRONG[name]}" for name in needed) + f". Type: conda install -c conda-forge {' '.join(needed)}")


def main():
    needed = [name for name in NEEDED if find(name) is None]
    lost = [] if needed else [text for _, text in missing()]
    for name in (*NEEDED, *WAY_AROUND):
        module = find(name)
        print(f"{TYPE.get(name, name):14}" + (f"version {getattr(module, '__version__', '?')}" if module else WRONG[name]))
    print()
    check()
    print("\n\n".join(lost) or "Everything is there.")


if __name__ == "__main__":
    main()
