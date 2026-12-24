# Better clues for the model

A model such as LightGBM only knows what it is given: the average of the last four weeks, for example, or if there is a promotion that day. Such clues are called features. This test asks which ones really help, and if an agent can find them by itself.

```
pip install -r ../competitions/requirements.txt
python ../competitions/download.py stores m5 vn1       # public files, which are not ours to share
python test_features.py "drug stores"                  # about ten minutes for each file, and up to 4 GB of memory
python test_features.py show                           # everything that was tried, as tables
```

| File | What it does |
| --- | --- |
| `features.py` | Sixteen kinds of features. The brains had seven of them, and nine are new |
| `finding.py` | The agent. It tries each new kind on three earlier stretches, and keeps what helps |
| `cases.py` | Six public files with real sales, from drug stores to 15,000 products of web shops |
| `test_features.py` | The test. The two newest stretches of each file are only for the marks: nothing was chosen on them |

## What came out

How far off the model is, on the two stretches for the marks ([everything](results/features.txt)):

| File | As it was | With all nine new ones | With what the agent added | With the two that the brains have now |
| --- | --- | --- | --- | --- |
| Drug stores | 9.7% | 8.2% | 8.4% | **8.5%** |
| Online grocer | 20.5% | 19.5% | 19.6% | **19.6%** |
| Supermarkets | 12.9% | 12.7% | 12.9% | **12.7%** |
| Web shops | 41.3% | 41.1% | 41.3% | **41.3%** |
| Departments of Walmart | 8.5% | 8.4% | 8.4% | **8.4%** |
| One Walmart shop | 70.3% | 70.7% | 70.3% | **70.3%** |

**Two kinds helped the most** on the earlier stretches, so they are in [sharing.py](../any-data/sharing.py) now:

- **Before and after.** Is there a promotion the day before or the day after? How long since the last one, and how long until the next? The same goes for holidays, prices, and anything else that is known in advance.
- **Its own answer.** How many times as much did this item sell until then on days with a promotion, against days without?

**It depends on the data.** Files with promotions and holidays that are known in advance gain a lot. The web shops have none in their file. In the Walmart shop, 62% of the items sell less than one piece a day, and better clues do not change that.

**What the brains had already was worth it.** Without the calendar the miss gets 9.5% larger on average, without what is known in advance 9.6%, and without the same day of earlier weeks 6.4%. More clues are not always better: things that move alike, and other numbers such as the oil price, made it 1.5% and 1.7% worse.

**In the whole swarm the gain is smaller,** because this model is only one of the methods. On four stretches of the drug stores the final forecast went from 15.2% off to 13.9%. For the online grocer it was 20.9% before and after, for the supermarkets 14.8% and then 14.3%, and for the departments of Walmart nothing changed, because another method won ([all of these runs](results/whole-swarm.txt)).

## What the agent learned about choosing

- **It did about as well as the two that were picked from all six files,** without knowing the other files.
- **It should only add.** At first it also took away what did not seem to help on the three earlier stretches. For the supermarkets that made the forecast 4% worse on the newest weeks. Three stretches are not enough to be sure that something is useless.
- **Trying is slow.** It takes 12 to 33 tries, and 5 to 12 minutes for a file. So this is something to do now and then, and not in every run.

## Is LightGBM worth having at all?

Yes. The whole swarm did the same stretches with LightGBM, with scikit-learn in its place, and with neither. This was before the new features:

| File | With neither | With scikit-learn | With LightGBM |
| --- | --- | --- | --- |
| Drug stores, four stretches | 15.8% | 14.9% | 15.2% |
| Supermarkets | 17.7% | 14.7% | 14.8% |
| Online grocer | 22.3% | 21.0% | 20.9% |
| Departments of Walmart | 11.5% | 11.6% | 11.6% |

So scikit-learn is a good spare, and there is no need for a third one. LightGBM stays the first choice, because it is quicker and a smaller download.

## Limits

- Six files, and two stretches of each for the marks. That is enough to see a gain of 12%, but not one of 1%.
- The agent itself is not a part of the brains yet. Only the two kinds of features are.
