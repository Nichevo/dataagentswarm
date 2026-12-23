# One plan or many?

How much should a business ship, make and buy? This simulates raw materials, a factory, a warehouse and 20 stores for 100 made-up items, and compares two ways of planning:

- **Each site alone** reacts to the orders it gets from the next site down.
- **One joined-up plan** works from store sales and all the stock further down the chain, including stock in transit.

```
pip install numpy
python chain.py --seeds 1 2 3 4 5       # about 40 seconds
```

| Average of 5 datasets | Each site alone | One joined-up plan |
| --- | --- | --- |
| Demand met from stock | 98.4% | 98.2% |
| Stock, in weeks of sales | 5.72 | 5.22 |
| Swing in production, against swing in sales | 2.5 times | 1.5 times |
| Swing in raw material orders, against swing in sales | 4.0 times | 2.4 times |

## Limits

- Raw material on its way from the supplier is not counted in the stock.
- Lead times are fixed, the factory has no capacity limit, and each item uses one raw material.
- Each material is shared by 10 items at one unit each. A real recipe is more complicated.
