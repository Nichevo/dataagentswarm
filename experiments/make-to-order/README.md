# Make to stock or make to order

Which items are worth keeping on the shelf? A made-up factory makes 1,000 items. A few sell steadily and most sell now and then in lumps. Items move from stock to order a group at a time, starting with the lumpiest, and nothing is measured in money.

```
pip install numpy
python make_to_order.py --seeds 1 2 3 4 5       # about 10 seconds
```

| Units made to order | Items made to order | Weeks of finished stock | Orders on time |
| --- | --- | --- | --- |
| None | 0 | 3.7 | |
| 10% | 542 | 2.8 | 100% |
| **20%** | **709** | **2.3** | **100%** |
| 30% | 805 | 2.0 | 100% |
| 50% | 917 | 1.6 | 100% |
| 75% | 980 | 1.4 | 100% |
| All | 1,000 | 0 | 70% |

- Items made to stock fill 98% of units at once. Items made to order are promised within 3 weeks and take 2 weeks to make.
- **Choosing the biggest sellers instead** saves little: 3.5 weeks of stock with 20% of units made to order.
- **Making everything to order fails**, because the busy season needs more than the factory can make and nothing was built ahead.
- **Big batches eat the saving.** With a smallest batch of seven weeks of a typical item's sales, making 20% of units to order took stock from 3.9 weeks to 3.2.

## Limits

- Raw material is always there when an order comes in. In real life it has to be bought ahead from a forecast.
- Every customer of a made-to-order item accepts a wait of 3 weeks.
- Switching the factory from one item to another takes no time.
- Average sales and the yearly pattern are known from two past years and do not change.
- Safety stock is set on the test weeks, so that every mix is compared at the same service.
