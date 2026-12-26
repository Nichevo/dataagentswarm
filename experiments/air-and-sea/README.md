# Air and sea

The same goods can come by ship in ten weeks or by plane in one, and neither is ever on time. When will what is on its way arrive, what should be ordered by sea now, and what really has to fly?

```
pip install numpy pandas
python test_ships.py --seeds 1 2 3              # about 20 seconds
python test_ships.py --seeds 1 --example        # what one importer should order today, item by item
```

The importers are made up ([importer.py](importer.py)): four suppliers, 40 items, a ship a week, ports that are busy for months, planes that wait for customs, and for some a train. A year is played after the first day, and every order day the brains only get the files of that day.

**When does it arrive?** [trips.py](trips.py) finds out by itself what decides how long things take, such as the way of shipping and the supplier together. For twelve importers that were never used before ([results](results/seeds-21-to-32.txt)):

| | Middle is off by | Range that should hold 80% | Width of the range |
| --- | --- | --- | --- |
| The planned date in the list | 8.3 days | none | |
| Learned, and a column says how things are shipped | **5.2 days** | holds 82% | 18 days |
| Learned, and no column says so | 5.9 days | holds 82% | 24 days |

In the last row the dates give it away: some shipments take days and others weeks, with nothing in between.

**Will something run out?** What is told is about what happens. Told 5%, it happened in 5%. Told 41%, it happened in 33%. Told 98%, it happened in 94%.

**What to ship and what to fly** ([choosing.py](choosing.py)). The slow way has to last until the next order can arrive. The fast way is only for what cannot wait for the next plane. How sure is sure enough follows from prices, if there are any.

| A year, if a lost sale costs four times the margin | Customers got | Weeks of stock | Flew | Earned, of what was possible |
| --- | --- | --- | --- | --- |
| The company itself | 97.2% | 3.0 | 2.7% | 96.2% |
| By the times in the list, all by sea | 96.6% | 2.6 | none | 96.6% |
| Learned, all by sea | 98.6% | 4.1 | none | 98.4% |
| Learned, sea and air | **99.4%** | 4.3 | 1.1% | **98.8%** |

If a lost sale only costs the margin, flying hardly ever pays: 0.1% flies then, and it brings no more than sending everything by sea.

## Limits

- The range for one shipment is right, the one for all shipments together is too narrow: it held 66% on the practice importers, where 80% was the aim. Two years hold only a few busy ports.
- With luck from two years, something that never happened before, such as a canal that is closed, is not in any range. A person has to say so.
- Without prices the brains fly a piece if the chance that it is missed is more than one in three. That is a guess, so the person should be asked what a lost sale costs.
