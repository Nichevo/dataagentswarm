# Forecasting competitions

In a competition everybody gets the same files, and the real numbers are only shown afterwards. So it is a fair test, and the winners tell how they did it. This folder has the recipes, and what came out.

## Results

Lower is better everywhere.

| Competition | Scored on | A simple method | The brains before | Now | The winner |
| --- | --- | --- | --- | --- | --- |
| **VN2**, weekly orders for 599 products in shops | cost of stock and missed sales, weeks 3 to 8 | 4,334 | not possible | **3,633** | 3,763 |
| **M3**, 2,829 series of all kinds | sMAPE | 15.83 | | **13.34** | 13.35 |
| **M4**, 85,500 series of all kinds | sMAPE | 14.00 | | **12.37** | 11.76 |
| **M5**, daily sales of Walmart | WRMSSE | 0.671 | 0.642 | **0.605** | 0.520 |
| **VN1**, weekly sales of 15,053 products | miss plus lean | 50.7% | 65.0% | **54.0%** | 46.4% |

The simple methods are the benchmark of the organiser (VN2), Naive2 (M3 and M4), the best standard method (M5), and repeating the last week (VN1).

What to know before you believe this table:

- **Everything was chosen on earlier weeks, and the real weeks were used once.** The programs that make a forecast never open the file with the outcome.
- **None of it is official.** It was played after the competitions had ended, and we could read what had worked for the winners. They could not.
- **Some of it had been seen before.** The last month of the M5, and the series of M3 and M4, had each been used once for an older version of the brains. M4 leaves out the series that were used while building.
- **In M3 and M4 the brains did everything by themselves.** For VN1, VN2 and M5 there is a separate program in this folder. In M5 its forecast is averaged with the one of the brains.

### What went wrong in VN1

| | Score | Miss | Lean |
| --- | --- | --- | --- |
| The winner | 46.37% | 45.25% | +1.12% |
| Without the last step. Only known afterwards, so it does not count | 46.43% | 44.41% | -2.02% |
| Repeating the last week | 50.70% | | |
| **The recipe** | **53.99%** | 46.90% | +7.09% |
| The brains as they were | 65.00% | 59.93% | +5.07% |

The last step puts the forecasts of the products right, so that they add up to a forecast of each client and of the total. In three of the four practice stretches that helped. This time the forecast of the total was 8% too high, and it pulled everything up. The brains do not use this step.

## What helped in practice

VN1, the average of four earlier stretches of 13 weeks:

| | Score |
| --- | --- |
| The brains as they were | 59.3% |
| **One model for all products**, with 7, 15, 63 or 255 leaves in each tree | 53.5%, 52.8%, 51.8%, 50.8% |
| The one with 63 leaves, but learning three times as long | 51.7% |
| **Five models, averaged** | 49.5% |
| Five models, put right with a forecast of each client and the total | 47.3% |
| A ready-made model (Chronos-Bolt small). The larger one was not better | 55.3% |

M5, three earlier months of 28 days:

| | First | Second | Third | Average |
| --- | --- | --- | --- | --- |
| The brains | 0.654 | 0.590 | 0.614 | 0.619 |
| One model for all products | 0.665 | 0.530 | 0.604 | 0.600 |
| **The plain average of both** | 0.627 | 0.532 | 0.580 | **0.580** |
| One model for each shop | | | 0.686 | |

So a larger model helps a little. The average of forecasts that were made in different ways helps most, and is hardly ever the worst.

## What still holds us back

In VN1 and M5 it is mostly the total, and not the single products.

| M5, the last month, if one thing had been right | Score |
| --- | --- |
| As it was | 0.605 |
| The right total of the month | 0.580 |
| The right total of the month for each item in each shop | 0.535 |
| The right total of each day | 0.504 |
| **The right total of each day in each shop** | **0.409** |

So a separate model was made for the 154 totals from department in shop up to everything together. It knows the weekday, the holidays, and the days on which food support is paid out. The items are then put right, so that they add up to the total of their department in their shop:

| | First | Second | Third | Average | The last month |
| --- | --- | --- | --- | --- | --- |
| As it was | 0.627 | 0.532 | 0.580 | 0.580 | 0.605 |
| With the totals | 0.573 | 0.492 | 0.555 | 0.540 | 0.544 |

The last month is no proof, as it had been used before. The same idea made VN1 worse. A total is only worth following if it was right in earlier weeks, so the brains have to test that as they test every other method. That is not built yet.

In M4 the brains are 4 to 6% behind the winner for years, quarters and months alike. They trust the same methods for every series, while the two best teams learned from all series which method to trust for which kind. That this is the reason has not been tested.

## What the brains took over

The model that learns from all things at once is now one of their methods: [sharing.py](../any-data/sharing.py), "what all of them teach". They try it like any other method, and it has to win. On the four practice stretches of VN1 it brought them from 59.3% to 52.3%. It takes long to learn, so it gets its turn last, and only if the other methods still miss by more than 15%. There have to be at least 100 things with 70 weeks of history, it needs LightGBM, and a rule in `methods.csv` can switch it off.

## Run it yourself

The files of the competitions are not ours to share, so they are not in this repository. `download.py` gets them from their sources. Read the rules there before you use them for something else.

```
pip install -r requirements.txt
python download.py vn1 vn2 m5

python vn1.py practice
python vn1.py final
python vn1.py score

python vn2.py
python files/vn2/vn2-inventory-competition/vn2_play.py vn2.py

python m5.py model 1941
python m5.py brains 1941 CA_1        # and the nine other shops
python m5.py score 1941
```

| File | What it does |
| --- | --- |
| `learning.py` | One model for all series: what it can see, what it learns from, and what it says. For VN1 and VN2 |
| `vn1.py` | Five models, averaged, and put right with a forecast of each client and the total |
| `vn2.py` | Three models and the benchmark, averaged. Then 400 futures for each product, drawn from what came of forecasts like this one, and the smallest order that is enough in 72% of them |
| `m5.py` | One model for all products, averaged with the brains |

## Sources

- Vandeput, N. (2024). [VN1 Forecasting: Accuracy Challenge](https://supchains.com/vn1-forecasting-competition/).
- Vandeput, N. (2025). [VN2 Inventory Planning Challenge](https://supchains.com/vn2-inventory-competition/), and [what the winner did](https://arxiv.org/html/2601.18919v1).
- Makridakis, S., Spiliotis, E. and Assimakopoulos, V. (2022). [M5 accuracy competition: results, findings and conclusions](https://statmodeling.stat.columbia.edu/wp-content/uploads/2021/10/M5_accuracy_competition.pdf).
- M4: the two best methods, [ES-RNN](https://www.uber.com/blog/m4-forecasting-competition) and [FFORMA](https://arxiv.org/pdf/2205.04216).
- The series of M3, M4 and M5 come from [datasets on Hugging Face](https://huggingface.co/datasets/autogluon/chronos_datasets).
