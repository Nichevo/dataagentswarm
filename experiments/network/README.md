# A whole network

Suppliers in many countries send materials to several plants. Each plant mostly makes its own products, but some are made in two. From there everything goes to warehouses and stores, by road, rail, sea or air, and not every way exists on every leg. Can the brains draw that map from the files, plan through it, and say what could be done better?

```
pip install numpy pandas scipy
python test_network.py --seeds 1 2 3 4              # about 40 seconds
python test_network.py --seeds 1 --example          # one company: its map, what to buy, and which plant should make what
```

| File | |
| --- | --- |
| [world.py](world.py) | Made-up companies: 10 suppliers in 8 countries, 3 plants, 2 warehouses, 10 stores, 59 products, mixes and materials, about 440 links |
| [mapping.py](mapping.py) | Draws the map from eight files with names that say nothing. Only one way of reading them adds up: what came in, minus what went out, is what the stock went up by |
| [planning.py](planning.py) | Plays the next weeks many times, from the customers back to the suppliers |
| [splitting.py](splitting.py) | Finds the cheapest split over plants, stores and suppliers. A way that was never used on a leg is not offered |

## Results

Twelve companies that were never used before ([results](results/seeds-21-to-32.txt)). Each goes on for more than a year after the files were made, so what was told can be compared with what happened.

**The map.** 99.7% of the links were found and none was made up. All suppliers, plants, warehouses and stores were told apart, and every recipe was right. The rest are links over which hardly anything ever went.

**What every supplier has to send to every plant in the next half year.** Repeating the last half year is 79% off, because orders come in large lumps. The plan is **23% off**, and it would be 12% off if sales were known in advance. The range that should hold 80% holds 79%.

**Another split.** The same materials, plants and stores, in a cheaper way:

| | Saves, told | Saves, happened | Customers miss if it changes in a day | in 13 weeks | when the largest plant stops for 6 weeks |
| --- | --- | --- | --- | --- | --- |
| As it is today | | | 0.3% | 0.3% | 2.3% |
| Cheapest, with the suppliers of today | 4.8% | 5.9% | 3.4% | 1.0% | 8.2% |
| Cheapest | 7.8% | 7.2% | 3.4% | 1.0% | 8.7% |
| Cheapest, and no plant makes more than today | 7.6% | 7.1% | 3.0% | 0.8% | 7.9% |

What customers miss was told in advance as well, and was never more than one point off. So the brains can say that a split is cheaper, that it should not be changed in a day, and that it hurts more if a plant stops.

## Limits

- **All these companies order by one kind of rule**: once a week, up to so many weeks of demand. How many weeks differs everywhere, and is learned. Plans that work in other ways are in [forecast-to-materials](../forecast-to-materials). The two are not joined yet.
- **What could not be delivered is in no file.** After a shortage people order more than the files explain, and that is where most of the 12% comes from.
- The savings are as large as they are because the splits of these companies were drawn at random. A real company has already thought about its split, so expect less.
- Costs are for making, materials and freight. What it takes to change a plant, contracts, duties and taxes are not in it.
- When a plant stops, nobody asks another plant to help out. In real life somebody would.
