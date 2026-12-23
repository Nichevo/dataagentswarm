# Shipping, safety stock and lead time

These three decisions are tested together because each changes the others: planning with a longer lead time is safety stock by another name. 200 made-up items come from two suppliers who both quote 14 days. One keeps the promise. The other averages about 19 days. Everything is measured in units, with no costs.

```
pip install numpy
python stock_decisions.py --seeds 1 2 3 4 5       # about 5 seconds
```

| Way of planning | Stock needed for 98% service, against the best |
| --- | --- |
| Typical actual lead time, safety stock from each item's own risk | best |
| Same, with safety stock optimised across items | 2% more |
| Padded lead time (9 in 10 deliveries beat it), same weeks of cover for every item | 6% more |
| Quoted lead time, same weeks of cover for every item | 21% more |
| The best way, but forgetting stock in transit | 135% more, at 99.6% service |

A better deal with the late supplier, for that supplier's items:

| Change | Stock on the shelf | Stock in transit |
| --- | --- | --- |
| Same average, half as erratic | 17% less | about the same |
| Five days faster, just as erratic | 5% less | 26% less |

## Limits

- Demand has no season or trend here, so forecast error is smaller than in real life.
- Settings are learned from two past years, but the one dial is set on the test period so that every way is compared at the same service. Set on the past alone, service came out between 97.3% and 98.1%.
- The padded and quoted ways also use the same weeks of cover for every item, so their extra stock comes from both choices.
