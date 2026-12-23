# Target, shipping and arrival dates

What do real dates add to a target lead time? 40 made-up suppliers each get two orders a week for two years. Every order has a target, a shipping date and an arrival date. Just over half of the orders miss their target.

```
pip install numpy
python lead_times.py --seeds 1 2 3 4 5       # about 10 seconds
python lead_times.py --example               # one late supplier, step by step
```

**When will an order that has not arrived yet turn up?** Asked every Monday for 11 months.

| | Target date | Usual lead time | Using the shipping date |
| --- | --- | --- | --- |
| Off by, on average | 9.2 days | 7.3 days | **5.7 days** |
| Off by, once the goods have shipped | 7.7 days | 6.2 days | **4.4 days** |
| Orders over 3 days late, seen 1 to 2 weeks before they were due | none | 69% | **80%** |
| Late warnings that came true | none given | 68% | **81%** |

"Usual" is the middle of what arrived in the last 13 weeks. Both of the last two columns allow for how long the order has already taken.

**How long will orders placed from now on take?** The middle of recent arrivals was 3.2 days off. The target was 6.1 days off.

## Limits

- Nothing here is quick to notice change. When a supplier slowed down for good, plans stayed about 10 days too short over the next ten weeks.
- Two orders a week is a lot of history. Suppliers used once a month would need to share what is learned with similar suppliers.
- The wait before shipping and the trip are independent here. In real life a late shipment may be hurried along.
