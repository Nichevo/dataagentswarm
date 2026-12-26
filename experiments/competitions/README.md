# Forecasting competitions

In a competition everybody gets the same files, and the real numbers are only shown afterwards. So it is a fair test, and the winners tell how they did it. This folder has the recipes, and what came out.

## Where it stands now

All 13 sets, by the name of their competition or file, on 26 December 2026. Lower is better. The picture is in [Competitions and lessons](../../docs/competitions.md).

| | What | Scored on | Naive | First fair test | Latest | The best | What the best was | The latest next to the best |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **M3** | 2,829 series of all kinds | sMAPE | 15.83 | 13.34 | 12.67 | 13.35 | Theta, a classical method | 5% better |
| **M4** | 85,500 series of all kinds | sMAPE | 14.00 | 12.37 | 12.35 | 11.76 | ES-RNN by Uber: smoothing with a neural network | 5% behind |
| **M5** | daily sales of Walmart, 30,490 items | WRMSSE | 0.847 | 0.605 | 0.575 | 0.520 | The average of six LightGBM models | 11% behind |
| **VN1** | weekly sales of 15,053 products | miss plus lean | 50.7% | 54.0% | 45.9% | 46.4% | Not told in full. Most of the top 20 used LightGBM and averages | 1% better |
| **VN2** | weekly orders for 599 products | cost | 4,334 | 3,633 | 3,739 | 3,763 | One CatBoost model and an ordering rule | 1% better |
| **Rossmann** | 1,115 drug stores | share missed | 26.9% | 13.9% | 9.2% | 10.0% | TabPFN-TS, ready-made | 7% better |
| **Favorita** | 54 supermarkets, 33 product groups | share missed | 25.2% | 16.4% | 14.7% | 13.8% | Chronos-2, ready-made | 6% behind |
| **Recruit** | visitors of 817 restaurants | share missed | 48.3% | 37.1% | 36.1% | 35.4% | Lingjiang2.0, ready-made | 2% behind |
| **Rohlik sales** | 4,116 items of an online grocer | share missed | 43.5% | 35.6% | 32.0% | 27.0% | TabPFN-TS, ready-made | 19% behind |
| **Rohlik orders** | orders of 7 warehouses | share missed | 8.3% | 8.8% | 5.5% | 5.5% | TimesFM-3, ready-made | 1% behind |
| **Walmart stores** | 2,936 departments | share missed | 19.7% | 16.5% | 10.0% | 9.3% | TabPFN-TS, ready-made | 8% behind |
| **Hermes** | 10,000 fashion styles | share missed | 36.1% | 12.5% | 12.2% | 11.6% | TimesFM-3, ready-made | 5% behind |
| **Pasta sales** | 118 products | share missed | 102.1% | 75.4% | 69.1% | 68.9% | TiRex, ready-made | level |

- **The first fair test is the one that counts.** The latest results are on the same weeks. Mistakes that the first test had shown were repaired in between, so they are a hint and not a proof. The proof is [below](#eleven-files-that-nobody-had-looked-at). [Every run](results/latest.txt).
- **What “naive” is.** Repeating the last season for the last eight: the same day of the week before, or the same week of the year before. For M3 and M4 it is Naive2, for M5 and VN1 the last week again and again. For VN2 it is the benchmark of the organiser, which is not naive.
- **What “the best” is.** For the M and VN competitions it is the winner. For the other eight it is the best of 30 published methods in [fev-bench](https://arxiv.org/abs/2509.26468), which has other days and another score than the competitions on Kaggle that most of these files come from. All eight are ready-made models: trained in advance on huge numbers of other series.
- **All the forecasts are now made by the brains alone.** The first time, M5, VN1 and VN2 each had a program of their own.
- **VN2 needs a rule for orders as well**, and the brains only plan orders if the files say who sends what to whom. So [vn2_swarm.py](vn2_swarm.py) gives them the sales each week as a person would, takes the forecast of the method that they pick, and orders with the rule of `vn2.py`: enough in 70% of the futures. That share is from the weeks before the competition. The program of the first test is still 3% cheaper, and on the weeks before the competition it was 2 to 8% cheaper.
- **VN1 was a kind stretch.** On four earlier stretches the brains were 50.7% off on average, and before the newest changes 50.9%. So the newest step, from 46.9% to 45.9%, was mostly luck with the stretch.
- **The M4 was played without the ready-made model**, because that one was [trained on it](https://huggingface.co/amazon/chronos-3-tiny/blob/main/TRAINING_DATA.md). The other sets are not on that list, and the makers took every series of fev-bench out.

## Why the brains were behind, and what was done

| What held them back | What was done |
| --- | --- |
| **No ready-made model**, while the best method on all eight public files was one | They have a small one now, [ready_made.py](../any-data/ready_made.py): Chronos-3 tiny by Amazon (Apache 2.0), as one 8-bit file of 22 MB. It needs no PyTorch, no graphics card and no internet. It has to win on earlier weeks like any other method |
| **The wrong pick with few things**, such as 7 warehouses | With up to 100 things the ready-made model always gets a turn. The model that learns from the files now also works with a few long series |
| **Another aim.** These tests only count how far off each number is. The brains also avoid a lean, because stock needs that | `what counts` is a setting now. Here it is “every single number” for the public files, the M3 and the M4 |

**Averages.** The forecast that counts is now the average of three runs of the model that learns from the files. On 14 earlier stretches of 7 files that was 1.0% less off, and five runs 1.4%. The average of that model, the ready-made one and a pattern is also tried, and has to win on earlier weeks. Averaging with the forecasts of one and two weeks before made it 1.5% worse.

**Tried, and not built:**

- **A larger ready-made model.** The one that is six times as large takes 5 to 6 times as long. Averaged with the model that learned from the files, it was 2% to 5% less off on large sales files, and about the same on the others. Its file is 143 MB, which is more than GitHub takes.
- **The ready-made model for the totals of the M5.** On the month before the last one it was worse: 0.684, and the brains had 0.567.

## Eleven files that nobody had looked at

The weeks above had been used before. So the finished version got eleven more files from the same public test, picked by their names and opened for the first time. Each stretch was played once ([every run](results/eleven-files.txt)):

| | Ahead | Naive | The brains | The best | What the best was | Better than |
| --- | --- | --- | --- | --- | --- | --- |
| Visits to supermarkets | 28 days | 14.6% | **6.4%** | 6.1% | Chronos-2 | 29 of 30 |
| Hospital admissions, by day | 28 days | 76.2% | **53.7%** | 53.2% | Toto-2.0 | 8 of 30 |
| Hospital admissions, by week | 13 weeks | 29.3% | **21.4%** | 21.2% | Chronos-2 | 11 of 30 |
| Patients, by month | 12 months | 9.5% | **9.1%** | 8.6% | TabPFN-TS-3 | 21 of 30 |
| Speed on roads | 28 days | 4.5% | **3.7%** | 3.5% | t0-beta | 20 of 30 |
| Traffic on roads | 28 days | 14.2% | **9.2%** | 8.3% | Chronos-2 | 26 of 30 |
| Solar power | 28 days | 30.9% | **24.2%** | 23.8% | Chronos-2 | 26 of 30 |
| Electricity, by day | 28 days | 12.5% | **7.8%** | 7.3% | TimesFM-3 | 21 of 30 |
| Electricity, by week | 13 weeks | 14.4% | **6.4%** | 5.8% | Toto-2.0 | 15 of 30 |
| Spending of households | 12 months | 5.8% | **3.0%** | 2.2% | Toto-2.0 | 6 of 30 |
| Tourism | 8 quarters | 11.3% | **9.7%** | 9.1% | Chronos-2 | 24 of 30 |

- **Over all eleven together the brains are 8th of 31.** The seven ahead of them are all large ready-made models, and most of those were run on a graphics card. Every method that is fitted to the files, and all classical ones, are behind them.
- **No single method is always the best.** “The best” is picked from 30 when the outcome is known. The best one over all eleven, Chronos-2, is up to 11% behind it.
- **Two things were repaired after this test**, for few things and short histories. The eleven files were then played again, and nearly nothing changed. So the table also holds for the version in this repository.

## The first test: five competitions

Lower is better everywhere.

| Competition | Scored on | A simple method | The brains before | First fair test | The winner |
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

The last step puts the forecasts of the products right, so that they add up to a forecast of each client and of the total. In three of the four practice stretches that helped. This time the forecast of the total was 8% too high, and it pulled everything up. The brains have such a step too, but it has to win on earlier weeks, and in VN1 it did not.

## Eight files with real sales that the brains had never seen

The competitions above were used while building, so they cannot prove anything about a next version. These files can. They come from [fev-bench](https://arxiv.org/abs/2509.26468), a public test that says which days have to be forecast, and how far off 30 well-known methods were. That includes the newest large models that were trained on huge amounts of other series.

Here the brains did everything by themselves. They got a few CSV files for each test, and nothing else except the date. "Before" is the version without the changes of 24 December 2026. All numbers are the share missed, day by day and thing by thing.

| | Ahead | Repeating the last week | Before | First fair test | Better than | The best |
| --- | --- | --- | --- | --- | --- | --- |
| **Rossmann**, 1,115 drug stores | 48 days | 26.9% | 24.7% | **13.9%** | 23 of 30 | 10.0% |
| **Favorita**, 54 supermarkets with 33 product groups | 28 days | 25.2% | 19.1% | **16.4%** | 15 of 30 | 13.8% |
| **Recruit**, visitors of 817 restaurants | 28 days | 48.3% | 38.2% | **37.1%** | 13 of 30 | 35.4% |
| **Rohlik sales**, 4,116 items of an online grocer around Christmas | 14 days | 43.5% | **32.9%** | 35.6% | 21 of 30 | 27.0% |
| **Walmart stores**, 2,936 departments | 39 weeks | 19.7% | error | **16.5%** | 9 of 30 | 9.3% |

Then three things were repaired, see below, and the new version got three more files that nobody here had looked at:

| | Ahead | Repeating the last week | Before | First fair test | Better than | The best |
| --- | --- | --- | --- | --- | --- | --- |
| **Hermes**, 10,000 fashion styles | 52 weeks | 36.1% | error | **12.5%** | 22 of 30 | 11.6% |
| **Pasta sales**, 118 products | 28 days | 102.1% | **75.0%** | 75.4% | 8 of 30 | 68.9% |
| **Rohlik orders**, 7 warehouses | 61 days | 8.3% | 9.4% | **8.8%** | 4 of 30 | 5.5% |

- **Everything was chosen on earlier days, and each test was played once.** The numbers in the tables were not changed afterwards.
- **The brains are in the middle, not at the top.** They do best when there are many things and a calendar that says what is coming. The best methods are all models that learned from far more data than one company has, or were tuned for longer.
- **With only seven warehouses they were worse than repeating the last week.** There is too little to learn from together. We also tried the average of their best methods of three different kinds on five practice stretches of this file and five of the pasta file. It was not better (6.2% against 6.1%, and 73.3% against 70.7%), so it was not built.

### What went wrong

| What happened | What was done |
| --- | --- |
| A calendar said on which days each drug store was closed. The brains first wanted to see that it helped, so in 2 of the 10 stretches they expected sales in closed shops | A day that is known to be closed is now always believed |
| Christmas and New Year were both on a Sunday, and every supermarket was closed. After that the brains expected quiet Sundays | Days on which everybody is closed no longer count for other days |
| Forecasting a whole year ahead stopped with an error | Repaired |
| Two of the seven warehouses had only just opened a year earlier. Their growth looked like a season | Repaired after the second round, so there is no proof yet |

Before the first round, practice days of the same files had already shown more: a plain list of holidays, returns that are larger than the sales, and a shop that is missing in the list of shops each stopped the brains with an error. And they were judged on the total of a month only, and never on the right day.

## A second look, with and without the newest features

On 25 December 2026 the model that learns from everything got two new kinds of [features](../features): what is near a day, and how each item reacts. So the same published weeks were played twice more, with them and without them, and nothing else was different. After that, one rule was changed ([every run](results/with-and-without.txt)):

| | The first time | Without them | With them | With the new rule | The best |
| --- | --- | --- | --- | --- | --- |
| **Rohlik sales** | 35.6% | 35.6% | 32.4% | **32.4%** | 27.0% |
| **Favorita** | 16.4% | 16.1% | 15.7% | **15.7%** | 13.8% |
| **Rossmann** | 13.9% | 11.5% | 11.2% | **9.5%** | 10.0% |
| **Walmart stores** | 16.5% | 11.6% | 11.6% | **11.6%** | 9.3% |
| **M5**, the brains alone | 0.642 | 0.575 | 0.575 | **0.575** | 0.520 |

- **The features help if that model is chosen, and if something is known in advance.** The online grocer gained most. For the departments and the M5 the brains chose other methods, so nothing could change. VN1 has no promotions or holidays in its files.
- **The rule cost more than the features brought.** That model only got a turn if the other methods were more than 10% off, because learning takes time. In eight of the ten drug store tests the others were just good enough to keep it out, and in all eight it was better. Now it gets a turn from 5% on.
- **This is not proof.** These weeks had been used before. Some repairs were made because of mistakes that the first look had shown, and the rule was found by looking at these very tests. So the 9.5% is a hint and not a result, although it is lower than each of the 30 published methods. Only the difference between with and without the features is a fair test.
- **In the M5 the separate program is no longer needed.** The average with it is 0.585, and the brains alone have 0.575. Most of that comes from what the totals say.

## Sharing a number from above out

A target for a region or for a year has to be broken down before a shop can use it. How well can that be done? Here the total of each region is the real one, so whatever is off comes from the sharing out. It is how far off each item is in each shop, per four weeks, on four stretches of the past. The way to share out is always picked on the other three.

| | Series | 12 weeks, with a total for every four | A year, with one total | Shared out evenly |
| --- | --- | --- | --- | --- |
| **Food and household products** in 10 supermarkets (M5) | 30,490 | 36.8% | 46.2% | 101% |
| **Product families** in 54 supermarkets | 1,579 | 7.6% | 11.0% | 134% |
| **Departments** in 45 large stores | 2,936 | 9.2% | 8.8% | 92% |
| **Fashion** styles in 5 countries | 10,000 | 8.5% | 9.8% | 99% |
| **Drug stores** | 1,115 | 10.3% | 16.8% | 32% |
| **Products** of many web shops (VN1) | 15,053 | 39.0% | 63.7% | 132% |

- **No way is best everywhere.** Fashion needs the shape of the year, departments the same time last year, and web shops mostly what was sold in the newest weeks.
- **A file with one or two years of history needs care.** At first the brains only looked at days for which every stretch was a whole year long. With less than three years of files there was then no year before those days, so nobody could see that a season comes back. A year of fashion sales was 25% off that way. Now they use shorter stretches that do have a year before them, and it is 10%. With 15 to 30 months of files, all six are now about as good as in the table, except that the product families go up to 14%.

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

The model for all products was later made once more with the script in this folder. In the third month it then got 0.608 in place of 0.604, so differences of less than about 0.005 mean nothing.

## What still holds us back

In VN1 and M5 it is mostly the total, and not the single products.

| M5, the last month, if one thing had been right | Score |
| --- | --- |
| As it was | 0.605 |
| The right total of the month | 0.580 |
| The right total of the month for each item in each shop | 0.535 |
| The right total of each day | 0.504 |
| **The right total of each day in each shop** | **0.409** |

So a separate model was first made for the 154 totals from department in shop up to everything together. It knows the weekday, the holidays, and the days on which food support is paid out. The items are then put right, so that they add up to the total of their department in their shop:

| | First | Second | Third | Average | The last month |
| --- | --- | --- | --- | --- | --- |
| As it was | 0.627 | 0.532 | 0.580 | 0.580 | 0.605 |
| With the totals | 0.573 | 0.492 | 0.555 | 0.540 | 0.544 |

The last month is no proof, as it had been used before.

**The brains now do this by themselves.** It is one of their methods, [totalling.py](../any-data/totalling.py), "what the totals say". It has to win on earlier weeks like any other method. On the third practice month of the M5 it did in six of the ten shops, and the brains went from 0.614 to 0.567. That is as good as the average of the brains and the separate model, 0.569, so on that month the brains no longer need it. The same idea made VN1 worse, and there the brains do not choose it.

**In M4 the vote was too careful.** The brains let several simple methods vote on where a number is heading, and a good record gives a larger say. That difference is now larger. In 27 practice tests on M3 and M4 it was better or equal in nearly all, and yearly series gained most, about 4%. There is no official result with it, because those series had been used before.

**Correcting a steady lean does not help.** In VN1 the lean jumps from quarter to quarter. A correction would have made it 11.9% in place of 8.7%, so it was not built.

## What the brains took over

The model that learns from all things at once is now one of their methods: [sharing.py](../any-data/sharing.py), "what all of them teach". They try it like any other method, and it has to win. On the four practice stretches of VN1 it brought them from 59.3% to 52.3%, and with the other changes to 50.9%. It takes long to learn, so it gets its turn last, and only if the other methods still miss by more than 5%. There has to be enough to learn from, such as 100 things with 40 weeks of history, it needs LightGBM, and a rule in `methods.csv` can switch it off.

## Run it yourself

The files of the competitions are not ours to share, so they are not in this repository. `download.py` gets them from their sources. Read the rules there before you use them for something else.

```
pip install -r requirements.txt
python download.py vn1 vn2 m5 stores series

python series.py m3 yearly             # and quarterly, monthly
python series.py m4 yearly 0           # the first 5,000 of them, and so on
python series.py score

python vn1.py practice
python vn1.py final
python vn1.py brains
python vn1.py earlier                  # the brains on four earlier stretches
python vn1.py score

python vn2.py
python files/vn2/vn2-inventory-competition/vn2_play.py vn2.py
python vn2_swarm.py                    # the same with the forecasts of the brains
python files/vn2/vn2-inventory-competition/vn2_play.py vn2_swarm.py

python m5.py model 1941
python m5.py brains 1941 CA_1        # and the nine other shops
python m5.py score 1941

python stores.py "drug stores" 1       # the first of ten stretches. 0 is the practice stretch before it
python stores.py score

python from_above.py                   # all six files, about eight minutes
```

| File | What it does |
| --- | --- |
| `learning.py` | One model for all series: what it can see, what it learns from, and what it says. For VN1 and VN2 |
| `vn1.py` | Five models, averaged, and put right with a forecast of each client and the total. And the brains alone |
| `vn2.py` | Three models and the benchmark, averaged. Then 400 futures for each product, drawn from what came of forecasts like this one, and the smallest order that is enough in 72% of them |
| `vn2_swarm.py` | The same rule with the forecasts of version 1, which gets three files every week and picks its method by itself |
| `m5.py` | One model for all products, the brains, and the average of both |
| `series.py` | The brains on the short series of the M3 and M4 |
| `stores.py` | The brains on nineteen public files, next to the published results. Each stretch is in [results](results) |
| `from_above.py` | Shares the real total of each region out over its shops and items. What it printed is in [results](results/from-above.txt) |

## Sources

- Vandeput, N. (2024). [VN1 Forecasting: Accuracy Challenge](https://supchains.com/vn1-forecasting-competition/).
- Vandeput, N. (2025). [VN2 Inventory Planning Challenge](https://supchains.com/vn2-inventory-competition/), and [what the winner did](https://arxiv.org/html/2601.18919v1).
- Makridakis, S., Spiliotis, E. and Assimakopoulos, V. (2022). [M5 accuracy competition: results, findings and conclusions](https://statmodeling.stat.columbia.edu/wp-content/uploads/2021/10/M5_accuracy_competition.pdf).
- M4: the two best methods, [ES-RNN](https://www.uber.com/blog/m4-forecasting-competition) and [FFORMA](https://arxiv.org/pdf/2205.04216).
- The ready-made model: [Chronos-3](https://huggingface.co/amazon/chronos-3-tiny), and [what it was trained on](https://huggingface.co/amazon/chronos-3-tiny/blob/main/TRAINING_DATA.md).
- Shchur, O. and others (2025). [fev-bench: a realistic benchmark for time series forecasting](https://arxiv.org/abs/2509.26468), with its [results](https://huggingface.co/spaces/autogluon/fev-bench) and [files](https://huggingface.co/datasets/autogluon/fev_datasets).
- The series of M3, M4 and M5 come from [datasets on Hugging Face](https://huggingface.co/datasets/autogluon/chronos_datasets).
