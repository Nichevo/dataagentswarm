# Counting, m³, containers and backlog

Not every question needs a forecast. How many different items does each store sell now, and how many five years ago? How much stock is there, how many m³ is that, and how many containers are coming? And what if the factory makes less than it planned?

Two more small agents, and a few sums. Everything is ordinary code.

```
pip install numpy pandas
python show_counting.py 21                        # one made-up company, in words. A few seconds
python test_counting.py --seeds 21 22 23          # about 20 seconds
```

**What it looks like:** [one company](results/one-company.txt).

| File | What it does |
| --- | --- |
| `counting.py` | The **Counter** adds up and counts: for everything together, and for each store, family or other group. Always for now, a year ago and five years ago |
| `measuring.py` | The **Measurer** turns pieces into m³, kilos and containers |
| `ahead.py` | Which share of the plan is really made, and what that does to the containers, the open orders and the stock |
| `factory.py` | Makes up a company with six years of files: a factory with four lines, containers, a warehouse, and eight stores that open and close |

## The Counter

Nobody says what a file is about. What can be counted follows from the kind of a column:

- **An amount**, such as sales, is added up over four weeks.
- **A level**, such as stock, is added up over items and stores, but never over time. The stock of Monday plus the stock of Tuesday is no stock.
- **Things**, such as items, are counted if something is going on with them. A list of 160 items may have 109 that sell.
- **Events**, such as orders, can be open on any day you like. That is the backlog. The part that is past its promised date is counted too.

It fills one table with about 6,500 numbers in a third of a second, so a person picks what to see from a list. If a file does not go back five years, it says so and shows nothing.

## The Measurer

Lists with sizes are messy. It works these out by itself:

- **The unit.** If the heading does not say mm, cm or m, the weight gives it away.
- **A piece or a carton?** Only one of the two fits with the number of containers that were really used.
- **Mistakes.** An item that is ten times lighter than others of its size has a typing mistake. That size, or one that is missing, is worked out from the weight.
- **What really fits in a container.** A 20-foot container has [about 33 m³ and takes about 28 tons](https://www.dhl.com/au-en/home/global-forwarding/freight-forwarding-education-center/cargo-container-sizes-and-types.html), but [only about 80% of the room can be used](https://hz-containers.com/en/technical-information/what-is-the-actual-usable-volume-in-a-shipping-container). Heavy goods [reach the weight limit first](https://transportgeography.org/contents/chapter5/intermodal-transportation-containerization/container-weighting-cubing-out/). The brains learn both from the containers of the last two years.

## When the plan is not made

The share of the plan that is really made comes from the last 24 weeks: one share for everything, or one for each line, family or item. They choose the way that was closest in earlier weeks. That share then goes into three sums for the next eight weeks:

- **Containers (TEU)** = the plan × the share made × the size ÷ what fits in a container
- **Open orders** = open now + new orders − the plan × the share made
- **m³ in stock** = stock now + what is on the way + what is made in time to arrive − sales

They do the same sums for up to 14 earlier moments with the rest hidden. That gives the range, and it shows if the sum is any better than saying that all stays as it is.

**Sensitivity.** For each input they work out the answer with a low and a high value from the past. The input that moves the answer most comes first. For the open orders they also work out the least share of the plan at which the backlog stops growing.

## What the test showed

[Twelve companies](results/counting.txt) that nobody had looked at while this was made, each at four moments half a year apart.

| | Result |
| --- | --- |
| Counts and sums, now, a year ago and five years ago | 4,362 of 4,362 exactly right |
| m³ of all stock | 1.0% off on average, 4.3% at most. 9% of it had to be guessed |
| Unit, piece or carton, typing mistakes | All right |
| Is it the room or the weight that fills a container? | Right 47 of 48 times |
| Share of the plan that is made | 2.1 points off. The real share was 80% to 96% |

The next eight weeks:

| | The brains | If all of the plan were made | If it stays as it is |
| --- | --- | --- | --- |
| Containers (TEU) | **6.8% off** | 14.1% | 14.8% |
| m³ in stock | **9.1% off** | 10.1% | 18.1% |
| Open orders | 13.5% off | 14.6% | 14.1% |

Reality was between their low and high number 42, 44 and 45 of 48 times. They aim for 8 out of 10.

**What matters most:** for the containers it was the share of the plan that is made in 42 of 48 cases, and otherwise how full a container gets. For the stock it was always the sales, and for the open orders always the new orders. New orders jump up and down here, so the open orders are hard to forecast: the sum is hardly better than saying that nothing changes, and the range is wide.

**A mistake it brought to light.** In a file with many years, more than half of the cells are empty because items come and go. The Reader then took stock for an amount and added it up over four weeks. It now only counts the holes between the first and the last day of an item. For all other made-up files here that changes nothing.

## Limits

- The m³ are those of the goods. A building needs a lot more, for aisles, racks and air.
- Which columns are the plan, the orders and the containers is still told to `show_counting.py`. In the first version the Linker and the Connector would do that.
- The sales of the next eight weeks are simply those of the last eight here. The Forecaster should do better.
- The plan for the next eight weeks does not change any more here. If yours does, the brains need the old plans too, to learn how much it moves.
- Every company is made up, by the same program, and tidier than a real one.
