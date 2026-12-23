# Raw materials from finished goods

How much of the recipe do you need? A made-up factory makes 1,000 items from 200 raw materials. Its recipe file has about 7,600 lines and is not perfect: 5% of the lines are missing, about 8% of the quantities are out of date, and it says nothing about what is lost while making.

```
pip install numpy scipy
python raw_materials.py --seeds 1 2 3 4 5       # about a minute on 4 cores
```

| What the forecast is given | Quantities needed | Error | Safety stock |
| --- | --- | --- | --- |
| Nothing: each raw material's own past use | none | 10.6% | 3.2 weeks |
| A list of which items use it. Quantities are learned from what was made and used | none | 8.2% | 2.9 weeks |
| **The list, plus quantities for new items** | **590** | **7.3%** | **2.0 weeks** |
| The full recipe file, corrected by what was really used | 7,600 | 7.2% | 1.9 weeks |
| The full recipe file as it comes | 7,600 | 13.3% | 5.8 weeks |
| Quantities for the biggest fifth of items, own past use for the rest | 1,500 | 8.9% | 3.1 weeks |
| One average recipe per family, learned | none | 11.4% | 3.5 weeks |
| A perfect recipe, with every loss | all | 6.7% | 1.8 weeks |

The error is the miss over 4-week blocks, averaged over all raw materials and three starting weeks. Safety stock is what covers 98% of cases over 12 weeks. An item counts as new for 26 weeks after its launch.

## When does it matter?

When items come and go. Without that, a raw material's own past use is almost as good.

| Error | Own past use | The list, plus quantities for new items | Full file, corrected |
| --- | --- | --- | --- |
| About 10% of items start and 7% end each year | 10.6% | 7.3% | 7.2% |
| No item ever starts or ends (`--churn 0`) | 6.0% | 5.6% | 5.6% |
| Messier records of what was used (`--noise .1`) | 12.0% | 8.7% | 8.5% |

Learning everything with no list at all looked fine with tidy records (9.4%), but fell apart with messier ones (16.1%).

## Limits

- Launch and end dates are known in advance, and launch volumes are guessed to within about 40%.
- What was made each week is recorded exactly.
- Each item turns straight into finished goods. There are no part-made steps and no swapping one raw material for another.
- The finished goods forecast is deliberately simple. Its own error is about 12%.
