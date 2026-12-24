# Competitions and lessons

In a forecasting competition everybody gets the same files, and the real numbers are only shown afterwards. That makes it the fairest test there is, and the winners have to tell how they did it. This page shows how the brains do, what the winners have in common, and what we took from them.

## How the brains do

The brains did well with weekly orders and with series of all kinds. They are behind with large files of sales, but closer than before.

![Level with the winner or better in two competitions, 5 to 16% behind in three](images/competitions.png)

*How far off each one was, compared with the winner. M3 and M4 were not done again after the first test, so there is no “before”.*

| Competition | Scored on (lower is better) | A simple method | Before | Now | The winner |
| --- | --- | --- | --- | --- | --- |
| **VN2** | cost of stock and shortages, in euros | 4,334 | not possible yet | 3,633 | 3,763 |
| **M3** | average percentage error | 15.83 |  | 13.34 | 13.35 |
| **M4** | average percentage error | 14.00 |  | 12.37 | 11.76 |
| **M5** | error on all levels, from item to total | 0.671 | 0.642 | 0.605 | 0.520 |
| **VN1** | miss plus lean | 50.7% | 65.0% | 54.0% | 46.4% |

There is a difference between the competitions that you should know. In M3 and M4 the brains did everything by themselves. For M5, VN1 and VN2 I built a separate program for each competition, with a new model that learns from all products at once. In M5 its forecast is averaged with the one of the brains.

**Why VN1 went wrong.** The brains came out behind a method that only repeats the last week. The forecasts for the products were as good as those of the winners. My last step changed them, so that they would add up to a separate forecast of the total. That had helped in three of four practice stretches, but this time the total was 8% too high. Without that step the result would have been 46.4%, as good as the winner. I only know that afterwards, so it does not count.

**What we do with it.** The model that learns from all products is now one of the methods that the brains can choose. In four practice stretches of VN1 it brought them from 59.3% to 52.3% on average. The step with the total stays out.

## What still holds us back

In VN1 and M5 it is mostly the total, and not the single products. In M4 it is how the brains choose between their methods.

| Competition | What holds us back | How we know |
| --- | --- | --- |
| M5 | The total for each store and day | With the real total for each store and day, and nothing else changed, the error would go from 0.605 to 0.409. The winner had 0.520 |
| VN1 | The total of all products | The products alone would have been as good as the winner. The separate forecast of the total was 8% too high |
| M4 | The vote trusts the same methods for every series | The brains are 4 to 6% behind the winner for years, quarters and months alike. The two best teams learned from all series which method to trust for which kind. That this is the reason is my reading, and is not tested yet |

**A first step for the M5.** I made a separate forecast for the total of each department in each store, that knows the weekday, the holidays and the days of food support. The items are then put right so that they add up to it. In three practice months the error went from 0.580 to 0.540 on average, and it was better in each of them. In the last month it went from 0.605 to 0.544. That is not a proof, because those days had been used before, so the table above still says 0.605.

**Why it is not simple.** The same idea made VN1 worse. A total is only worth following if it was right in earlier weeks, and by how much differs from file to file. So the brains have to test it on earlier weeks, like every other method.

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
| **Several models together.** The plain average of five | VN1: 49.5%, and the best single one had 50.8% | Yes, with two models |
| **Two different kinds together.** A pattern for each product, and one model for all | M5: 0.580, and alone they had 0.619 and 0.600 | Yes |
| **Other levels.** Items put right with a forecast of each client and the total | VN1: 47.3% in practice instead of 49.5%, but it made the real test worse | No |
| **One model for each store** | M5: 0.686, and one model for all stores had 0.604 | No |
| **A ready-made model** (Chronos), that learned from many other series | VN1: 55.3%. A larger one was not better | No |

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
- **Used up.** A next version cannot prove itself on these same weeks. For that we need other data, and your own files would be the best test.
- **Not in the repo.** The files of the competitions are not ours to share. The repo gets a script that downloads them, and the results.

Sources: Vandeput, N. (2024), [VN1 Forecasting Accuracy Challenge](https://supchains.com/vn1-forecasting-competition/). Vandeput, N. (2025), [VN2 Inventory Planning Challenge](https://supchains.com/vn2-inventory-competition/).
