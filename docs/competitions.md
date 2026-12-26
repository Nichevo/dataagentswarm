# Competitions and lessons

In a forecasting competition everybody gets the same files, and the real numbers are only shown afterwards. That makes it the fairest test there is, and the winners have to tell how they did it. This page shows how the brains do, what the winners have in common, and what we took from them.

## Where we stand now

The brains are better than the best or within 1% of it in 6 of the 13, and 2 to 8% behind in 5 more. Further behind they are only in M5 (11%) and Rohlik sales (19%). The naive forecast is behind them on all 13. In the first fair test it was still ahead of them in VN1 and Rohlik orders.

![Better than the best or within 1% in 6 of 13, 2 to 8% behind in 5, further behind in 2](images/competitions.png)

*Every competition and public file so far, on 26 December 2026. For M3, M4, M5, VN1 and VN2 the best is the winner. For the others it is the best of 30 published methods.*

|  | Naive | First fair test | Latest | The best | What the best was |
| --- | --- | --- | --- | --- | --- |
| **M3** | 15.83 | 13.34 | 12.67 | 13.35 | Theta, a classical method |
| **M4** | 14.00 | 12.37 | 12.35 | 11.76 | ES-RNN by Uber: smoothing with a neural network |
| **M5** | 0.847 | 0.605 | 0.575 | 0.520 | The average of six LightGBM models |
| **VN1** | 50.7% | 54.0% | 45.9% | 46.4% | Not told in full. Most of the top 20 used LightGBM and averages |
| **VN2** | 4,334 | 3,633 | 3,739 | 3,763 | One CatBoost model and an ordering rule |
| **Rossmann**, drug stores | 26.9% | 13.9% | 9.2% | 10.0% | TabPFN-TS, ready-made |
| **Favorita**, supermarkets | 25.2% | 16.4% | 14.7% | 13.8% | Chronos-2, ready-made |
| **Recruit**, restaurants | 48.3% | 37.1% | 36.1% | 35.4% | Lingjiang2.0, ready-made |
| **Rohlik sales**, online grocer | 43.5% | 35.6% | 32.0% | 27.0% | TabPFN-TS, ready-made |
| **Rohlik orders**, warehouses | 8.3% | 8.8% | 5.5% | 5.5% | TimesFM-3, ready-made |
| **Walmart stores**, departments | 19.7% | 16.5% | 10.0% | 9.3% | TabPFN-TS, ready-made |
| **Hermes**, fashion | 36.1% | 12.5% | 12.2% | 11.6% | TimesFM-3, ready-made |
| **Pasta sales** | 102.1% | 75.4% | 69.1% | 68.9% | TiRex, ready-made |

- **The first fair test is the one that counts.** The latest results are on the same weeks. Mistakes that the first test had shown were repaired in between, so the latest numbers are a hint and not a proof.
- **VN1 was a kind stretch.** The 45.9% would have won, and the winner had 46.4%. But on four earlier stretches the brains were 50.7% off on average, and before the newest changes 50.9%. So the newest step, from 46.9% to 45.9%, was mostly luck with the stretch.
- **VN2 needs a rule for orders as well.** In the first test a separate program did everything. Now the brains make the forecast, and choose their method again before each of the six orders. A separate rule turns the forecast into orders: each one has to be large enough in 70 of 100 possible futures. That cost 3,739, a little less than the winner. The program made for this competition is still 3% cheaper, and on the weeks before the competition it was 2 to 8% cheaper.
- **What “the best” is.** For the M and VN competitions it is the winner. For the other eight it is the best of 30 methods in [a public test](https://arxiv.org/abs/2509.26468) with other days, and not the winner on Kaggle, where most of these files come from. All eight are ready-made models, which have learned from huge numbers of other series in advance.
- **What “naive” is.** Repeating the last season: the same day of the week before, or the same week of the year before. For M5 and VN1 it is the last week again and again. For VN2 it is the benchmark of the organiser.
- **How it is scored.** Lower is better everywhere. M3 and M4 use an average percentage error, M5 a scaled error over 12 levels, VN1 the error plus the lean, and VN2 the cost of too much and too little stock. For the other eight it is the share that was missed: all errors together, as a part of all sales.
- **Where a gap is left.** Rohlik sales has days around Christmas that earlier weeks cannot show. In M5 the winner took the average of six models, and every day counts on 12 levels at once, while the brains choose for four weeks together. Walmart stores has to look 39 weeks ahead with little history. In M4 the ready-made model is not allowed, because it was trained on it.

## Why we were behind, and what closed most of the gap

Three things held the brains back, and all three are repaired in the newest version.

| What held us back | What we did | What it brought |
| --- | --- | --- |
| **No ready-made model.** On all eight public files the best method had learned from huge numbers of other series in advance. The brains only knew the files in front of them | They have a small one now, [Chronos-3 tiny](https://huggingface.co/amazon/chronos-3-tiny) by Amazon. It is one file of 22 MB that comes with the swarm, runs on a normal PC and needs no internet. It is one more method, so it has to win on earlier weeks | Most of the gain for the pasta, the restaurants and the departments of Walmart |
| **The wrong pick with few things.** Seven warehouses are too few to see on earlier weeks which method is best | With up to 100 things the ready-made model always gets a turn. The model that learns from your files now also works with a few long series | Rohlik orders went from 8.1% to 5.5% off |
| **Another aim.** Those tests only count how far off each single number is. The brains also avoid a forecast that is always too high or too low, because stock depends on the total of some weeks | You can now say `what counts` in the settings. The normal choice stays the total of four weeks | On the public files the aim is now the same as for the other 30 methods |

**Averages help too.** The model that learns from your files starts a little differently each time. So the forecast that counts is now the average of three runs, and that was 1% less off on 14 earlier stretches. The average of different methods can bring much more, and it has to win on earlier weeks like any other method. Averaging with the forecasts of one and two weeks before made it 1.5% worse, because those know less.

## Eleven files the swarm had never seen

The weeks above had been used before, so they cannot prove that the repairs work. For that I took eleven more files from the same public test. I picked them by their names, and only opened them when the new version was done. Most are not about sales, on purpose. All numbers are the share missed.

| File | Repeating the last season | The swarm | The best | What the best was |
| --- | --- | --- | --- | --- |
| **Visits to supermarkets** | 14.6% | 6.4% | 6.1% | Chronos-2 |
| **Hospital admissions**, by day | 76.2% | 53.7% | 53.2% | Toto-2.0 |
| **Hospital admissions**, by week | 29.3% | 21.4% | 21.2% | Chronos-2 |
| **Patients**, by month | 9.5% | 9.1% | 8.6% | TabPFN-TS-3 |
| **Speed on roads** | 4.5% | 3.7% | 3.5% | t0-beta |
| **Traffic on roads** | 14.2% | 9.2% | 8.3% | Chronos-2 |
| **Solar power** | 30.9% | 24.2% | 23.8% | Chronos-2 |
| **Electricity**, by day | 12.5% | 7.8% | 7.3% | TimesFM-3 |
| **Electricity**, by week | 14.4% | 6.4% | 5.8% | Toto-2.0 |
| **Spending of households** | 5.8% | 3.0% | 2.2% | Toto-2.0 |
| **Tourism** | 11.3% | 9.7% | 9.1% | Chronos-2 |

It was better than the naive forecast on all eleven. It was within 2% of the best on three, 5 to 11% behind on seven, and furthest behind on the spending of households, with 3.0% off where the best had 2.2%.

![On eleven new files the swarm is 8th of 31 methods. The seven ahead are all ready-made models](images/eleven-files.png)

*The first and only fair test on eleven files, next to the published results of 30 methods. The average over the files, each file counting the same.*

- **“The best” is another method on nearly every file.** It is picked from 30 when the outcome is known, so no single method can keep up with it. The best one over all eleven, Chronos-2, was within 1% of it on six files and up to 11% behind on others.
- **The seven ahead are large ready-made models**, and most of them were run on a graphics card. The swarm runs on a normal PC. It was ahead of every method that is fitted to the files themselves, of the classical statistics, and of eleven ready-made models.
- **It showed two weak spots.** With few things or a short history, the pick on earlier weeks was partly luck. Both are repaired, and that changed almost nothing on these eleven files.

## The first test: five competitions

These are the results of the first fair test, with what was built until 24 December. The brains did well with weekly orders and with series of all kinds. They were behind with large files of sales, but closer than before.

| Competition | Scored on (lower is better) | A simple method | Before | First fair test | The winner |
| --- | --- | --- | --- | --- | --- |
| **VN2** | cost of stock and shortages, in euros | 4,334 | not possible yet | 3,633 | 3,763 |
| **M3** | average percentage error | 15.83 |  | 13.34 | 13.35 |
| **M4** | average percentage error | 14.00 |  | 12.37 | 11.76 |
| **M5** | error on all levels, from item to total | 0.671 | 0.642 | 0.605 | 0.520 |
| **VN1** | miss plus lean | 50.7% | 65.0% | 54.0% | 46.4% |

There is a difference between the competitions that you should know. In M3 and M4 the brains did everything by themselves. For M5, VN1 and VN2 I built a separate program for each competition, with a new model that learns from all products at once. In M5 its forecast is averaged with the one of the brains. In the latest results at the top, the brains play M5 and VN1 by themselves too, and for VN2 they make the forecasts.

**Why VN1 went wrong.** The brains came out behind a method that only repeats the last week. The forecasts for the products were as good as those of the winners. My last step changed them, so that they would add up to a separate forecast of the total. That had helped in three of four practice stretches, but this time the total was 8% too high. Without that step the result would have been 46.4%, as good as the winner. I only know that afterwards, so it does not count. On 25 December the brains played VN1 again by themselves. They did not pick that step, and came to 46.9%. With the ready-made model it is 45.9%.

**What we do with it.** The model that learns from all products is now one of the methods that the brains can choose. In four practice stretches of VN1 it brought them from 59.3% to 52.3% on average, and with the other changes to 50.9%. The step with the total is a method of its own now, see below. It has to win on earlier weeks, and in VN1 it does not.

## Eight files the brains had never seen

The competitions were used while building, so they cannot prove anything about a next version. So the brains got eight new files with real numbers, and did everything by themselves. The test is public, and the results of 30 well-known methods are known.

![On files they had never seen, the brains are in the middle of 30 well-known methods](images/eight-files.png)

*Each grey dot is one of 30 published methods. Three of them were more than 3.3 times as far off as the best, and are left out.*

| File | Repeating the last week | Before | First fair test | The best |
| --- | --- | --- | --- | --- |
| **Rossmann, drug stores** | 26.9% | 24.7% | 13.9% | 10.0% |
| **Favorita, supermarkets** | 25.2% | 19.1% | 16.4% | 13.8% |
| **Recruit, restaurants**, visitors | 48.3% | 38.2% | 37.1% | 35.4% |
| **Rohlik sales, online grocer** | 43.5% | 32.9% | 35.6% | 27.0% |
| **Walmart stores**, by department | 19.7% | stopped with an error | 16.5% | 9.3% |
| **Hermes, fashion** | 36.1% | stopped with an error | 12.5% | 11.6% |
| **Pasta sales** | 102.1% | 75.0% | 75.4% | 68.9% |
| **Rohlik orders, warehouses** | 8.3% | 9.4% | 8.8% | 5.5% |

The numbers are the share missed, day by day and thing by thing. “Before” is the version without the changes of 24 December.

- **The changes helped most where there is a calendar.** The drug stores say in advance when each shop is closed or has a promotion, and the brains now use that well. For the online grocer around Christmas the new version was worse.
- **They do well with many things, and badly with few.** With only seven warehouses they were worse than repeating the last week. There is too little to learn from together. The average of a few of their own methods was not better in practice, so that is not the answer.
- **The best are other kinds of models.** Most of them were trained in advance on huge amounts of other series. Since then the swarm has a small one of its own.

**What went wrong, and is repaired.** After the first five files I repaired three things, and then played the last three files. The results of the first five were not changed.

| What happened | What was done |
| --- | --- |
| The calendar said that a drug store was closed. The brains first wanted to see that this helps, and still expected sales | A day that is known to be closed is now always believed |
| Christmas and New Year were both on a Sunday, and every supermarket was closed. After that the brains expected quiet Sundays | Days on which everybody is closed no longer count for other days |
| Forecasting a whole year ahead stopped with an error | Repaired |
| Two of the seven warehouses had only just opened a year earlier. Their growth looked like a season | Repaired after the last test, so there is no proof yet |

## A second look, on 25 December

The two newest kinds of features helped in three of five sets, and only a little. The same weeks were played with them and without them, and nothing else was different. After that, one rule was changed, see below.

| File | The first time | Without them | With them | With the new rule | The best |
| --- | --- | --- | --- | --- | --- |
| **Rohlik sales, online grocer** | 35.6% | 35.6% | 32.4% | 32.4% | 27.0% |
| **Favorita, supermarkets** | 16.4% | 16.1% | 15.7% | 15.7% | 13.8% |
| **Rossmann, drug stores** | 13.9% | 11.5% | 11.2% | 9.5% | 10.0% |
| **Walmart stores**, by department | 16.5% | 11.6% | 11.6% | 11.6% | 9.3% |
| **M5**, the brains alone | 0.642 | 0.575 | 0.575 | 0.575 | 0.520 |

**The rule.** The model that learns from everything only got a turn if the other methods were more than 10% off, because learning takes time. In eight of the ten drug store tests the others were just good enough to keep it out, and there it was clearly better. Now it gets a turn from 5% on. In the other files the others were always more than 10% off, so nothing changes there.

**This is not proof.** These weeks had been used before. Some repairs were made because of mistakes that the first look had shown, and the rule was found by looking at these very tests. So the 9.5% is a hint and not a result, although it is lower than each of the 30 published methods. Only the difference between with and without the features is a fair test.

VN1 can gain nothing from these features, because its files have no promotions or holidays. In the M5 the brains alone are now better than their average with my separate program, which is 0.585. Most of that comes from what the totals say.

## What still holds us back

In VN1 and M5 it is mostly the total, and not the single products. In M4 it is how the brains choose between their methods.

| Competition | What holds us back | How we know |
| --- | --- | --- |
| M5 | The total for each store and day | With the real total for each store and day, and nothing else changed, the error would go from 0.605 to 0.409. The winner had 0.520 |
| VN1 | The total of all products | The products alone would have been as good as the winner. The separate forecast of the total was 8% too high. Correcting a forecast that always leans the same way does not help here, because the lean jumps from quarter to quarter |
| M4 | How the vote shares out the say between methods | The brains are 4 to 6% behind the winner for years, quarters and months alike. The vote was too careful. A method with a good record now gets a larger say, and in practice yearly series gained about 4%. On the real series, played again, it went from 12.37 to 12.35, so hardly at all |

**A first step for the M5.** I made a separate forecast for the total of each department in each store, that knows the weekday, the holidays and the days of food support. The items are then put right so that they add up to it. In three practice months the error went from 0.580 to 0.540 on average, and it was better in each of them. In the last month it went from 0.605 to 0.544. That is not a proof, because those days had been used before, so the first fair test in the table at the top is still 0.605.

**Now the brains do it by themselves.** It is one of their methods, “what the totals say”. In a practice month of the M5 it won in six of the ten stores, and the error of the brains went from 0.614 to 0.567. On the real month, which had been used before, it is now 0.575. The ready-made model did not help here: for these totals it had 0.684 in the practice month.

**Why it is not simple.** The same idea made VN1 worse. A total is only worth following if it was right in earlier weeks, and by how much differs from file to file. So it has to win on earlier weeks, like every other method.

## What the winners have in common

- **One model learns from everything.** A single product has too little history to learn much from. In the [M5, with sales of Walmart](https://statmodeling.stat.columbia.edu/wp-content/uploads/2021/10/M5_accuracy_competition.pdf), all of the best 50 teams let one model learn from many products at once.
- **They take an average.** The winner of the M5 took the plain average of six forecasts for each product. An average of good forecasts is hardly ever the worst, and nobody has to guess which one will be best.
- **They test hard before they choose.** The same team tried everything on four earlier stretches of 28 days. They looked at how far off it was, and also at how much that differed from one stretch to the next.
- **What the model gets to see matters more than how it is tuned.** This is what [Nicolas Vandeput concluded from VN1](https://supchains.com/vn1-forecasting-competition/), his competition for sales forecasts. Half of the winning programs there had fewer than 300 lines.
- **They play the past before they order.** In [VN2](https://supchains.com/vn2-inventory-competition/), his competition for weekly orders, the best teams had different forecasts and different rules. What they shared is that they tried their rule on earlier weeks first.

## Does it help to use models of different sizes?

A little. A larger model is somewhat better, and other levels can go either way. What helps most is to take the average of forecasts that were made in different ways.

![The average of two different kinds was best twice, and almost the best once](images/two-kinds.png)

*Practice on three earlier months of the M5. The score is the error on all levels, from one item to the total.*

| What we tried | Result on practice weeks | Do the brains use it? |
| --- | --- | --- |
| **A larger model.** The same model with 7, 15, 63 and 255 branches in each tree | VN1: 53.5%, 52.8%, 51.8% and 50.8% off | Partly. The largest costs far more time, so they use 31 |
| **Several models together.** The plain average of five | VN1: 49.5%, and the best single one had 50.8% | Yes, with three runs of two models |
| **Two different kinds together.** A pattern for each product, and one model for all | M5: 0.580, and alone they had 0.619 and 0.600 | Yes |
| **Other levels.** Items put right with a forecast of each client and the total | VN1: 47.3% in practice instead of 49.5%, but it made the real test worse | Yes, but only where it wins on earlier weeks |
| **One model for each store** | M5: 0.686, and one model for all stores had 0.604 | No |
| **A ready-made model** (Chronos), that learned from many other series in advance | An older one, on VN1: 55.3%. The new Chronos-3 tiny did much better on the public files, see above. Averaged with the model that learned from the files, the version of six times that size is another 2 to 5% less off on large sales files. It takes 5 to 6 times as long | Yes, the smallest one, since 25 December |

## Lessons from Nicolas Vandeput

He forecasts for supply chains, writes books about it, and ran both competitions. His [guide](https://supchains.com/supchains-way/guide/) goes further than the competitions. These are the lessons that matter for the swarm.

| What he found | What the brains do with it |
| --- | --- |
| **One model for all products beats a model tuned for each one** | New: one of their methods is a model that learns from all things together |
| **An average of good forecasts is as close as you get to a free lunch** | The vote did this already with small methods. New: it can take in the model that learned from everything |
| **An empty shelf is not a week without customers** | New: weeks in which nothing was left no longer count as weeks without sales. With 9% of the shelves empty, the forecast was 9% too low before, and is 2% too low now |
| **Measure what every step adds, also the steps that people take** | New, and it fits the idea of a git for plans: each change is scored later, with it and without it |
| **Only about half of what people change makes a forecast better** | People are asked for what only they can know: new or lost customers, new products, products that stop, and products that replace another |
| **Try an ordering rule on the past, and do not trust the textbook formula** | They do this for each piece of advice. For weekly orders it worked well in VN2, but that is still a separate program |
| **Never use the average percentage error. Count the miss and the lean** | Already so. The score is the miss plus the lean |
| **Always compare with a simple average** | Already so. It is the first method that is tried, and another one has to beat it |
| **Look at the whole wait, until the next order has arrived** | Already so. A forecast is marked over the weeks that a decision needs |
| **Do not use ABC or XYZ classes to choose a method** | Already so. Each number is tested. The 80/20 rule only decides what you read first |
| **Do not cut off peaks. Put mistakes right, and name the events** | Already so. The list checker puts mistakes right, and a peak gets a reason from another file, or a question to you |
| **Only change a method if the gain is large enough** | Already so. Another method has to be 10% better |

He also gives an idea of what this is worth. Good forecasting engines are 20 to 40% better than a moving average, and good planners add another 5 to 15%. In his simulations, a forecast that is 10% better means 4% less stock, or 6% fewer shortages.

## How each test was run

- **One chance.** Everything was chosen on earlier weeks. After that the real weeks were used once, and that is the result you see here.
- **Not official.** We played after the competitions had ended, and we could read what had worked for the winners. They could not. So “better than the winner” means less than it sounds.
- **Seen before.** The last month of the M5, and the series of M3 and M4, had each been used once for an older version of the brains.
- **Used up.** A next version cannot prove itself on these same weeks, and the public files are used up now too. For that we need other data, and your own files would be the best test, on your own PC, where nobody else sees them.
- **Not in the repo.** The files of the competitions are not ours to share. The repo gets a script that downloads them, and the results.

Sources: Vandeput, N. (2024), [VN1 Forecasting Accuracy Challenge](https://supchains.com/vn1-forecasting-competition/). Vandeput, N. (2025), [VN2 Inventory Planning Challenge](https://supchains.com/vn2-inventory-competition/).

The public files: Shchur, O. and others (2025), [fev-bench: a realistic benchmark for time series forecasting](https://arxiv.org/abs/2509.26468), with its [results of 30 methods](https://huggingface.co/spaces/autogluon/fev-bench) and its [files](https://huggingface.co/datasets/autogluon/fev_datasets).
