# Shelf life

The clock of a product mostly starts on the day it is made, not on the day it reaches the store. No file here says how old anything is: there are no batch numbers, no expiry dates and no list of what was thrown away. Can the brains find out how old everything is, how long it keeps, and since when?

```
pip install numpy
python shelf_life.py --seeds 11 12 13 14 15       # about half a minute
```

Each made-up company makes 24 items. They wait at the factory, travel for weeks to a warehouse, and go from there to 8 stores. The files say what was made, what was shipped and when it arrived, what was sold, and the stock at the end of each week.

1. **How old is it?** The brains follow every batch through the shipments, the stock and the sales, oldest first.
2. **How long does it keep, and since when?** For each guess they work out what should have gone out of date in which week, and hold that against the stock that really disappeared.
3. **What to do with it?** Never make more in one go than what sells in time, send the oldest first, and give each store only what it still sells in time.

**Do they find it?** Five companies with 120 items, not used while building. For 55 items enough had gone out of date to say something about it.

| | Result |
| --- | --- |
| Does the clock start at the factory or in the store? | Right for 55 of 55 |
| How many weeks does it keep? | Exactly right for 53, and a week off for 2 |
| How old is the stock in the stores? | 0.7 weeks off, for stock that is 18 weeks old on average |

**What is it good for?** A plan for the 41 items whose clock starts on the day they are made:

| | Thrown away | Customers got | Times it was made in three years |
| --- | --- | --- | --- |
| No limit, as in the files | 18.6% | 97.7% | 17 |
| A limit that counts from the day it arrived in the store | 18.8% | 96.7% | 17 |
| **A limit that counts from the day it was made** | **9.5%** | **99.8%** | 42 |

## Limits

- The plan makes smaller batches more often. What that costs is not counted here, and some factories cannot do it.
- The brains take it that the oldest goes first. Here up to half of the customers reached for the newest one, and the warehouse sent the wrong batch in one of ten loads. If it is worse than that, they will be further off. Real batch numbers or expiry dates are always better.
- They can only learn how long something keeps if enough of it went out of date. For 65 of the 120 items they said that they could not tell.
- Every batch of an item keeps equally long here.
- Everything is made up, and tidier than real files.
