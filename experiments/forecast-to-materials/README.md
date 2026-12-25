# From a sales forecast to what must be bought

A forecast says what customers will buy. A factory has to know what to order from its suppliers, and when. In between are the stores, the warehouse, production, the recipes, and a planning system at every step.

Here the brains get the files of such a company, with every file and every column renamed. They learn how each step plans, link the steps, and play the coming half year many times, each time with other surprises. What comes out is a range for each material: what is safe to order, and what may still be needed.

```
conda env create -f ../../environment.yml       # once. Or without conda: pip install -r ../any-data/requirements.txt
conda activate dataagentswarm
python test_materials.py --seeds 11 --processes 4       # five companies, about half a minute
```

## How it works

1. **Find the files.** Which file is the plan of the stores, which one is the production plan, which one the list of recipes, and which one says what really happened. Nobody tells them.
2. **Learn each step.** Every step uses the same building blocks: what is left, the line that the stock may not fall under, batches, a smallest order, a lead time, and weeks that are fixed. The brains keep the simplest combination that writes the same plan again. This is the same code as for [stores and a warehouse](../drp).
3. **Link the steps.** The recipes say how much of a material goes into each thing that is made. If the list has mistakes, the plan itself shows it, and they change as few lines as possible.
4. **Learn the surprises.** How far off was the forecast in the past? Does production use more than the recipe says? Do batches yield less? Which suppliers are late?
5. **Play the future.** Sixty times, week by week. In every week the system plans again with what it knows then, like the real one does. The spread of what is bought is the range.
6. **Say what matters.** Each kind of surprise is also played alone. That shows how much of the range comes from it.

| File | What it does |
| --- | --- |
| `factory.py` | Makes five kinds of companies, from the forecast to the suppliers, and lets time go on so that the answer is known |
| `understanding.py` | Learns the whole chain from the files, and works out the orders for any forecast |
| `futures.py` | Learns the surprises, plays the futures, and says where the range comes from |
| `test_materials.py` | The tests below |

## What the tests showed

All companies are made up: 24 products, 6 stores, 8 mixes and 24 materials each. The numbers are from 20 companies that nothing had been tried on before (seeds 11 to 14, all of it in [results](results/seeds-11-to-14.txt)).

### Do they learn the rules?

| | |
| --- | --- |
| Lead times, losses and recipes | all right |
| Recipes, if 8 lines of the list are missing or old | 99.4% to 100% right |
| Limits of production lines that run full | 5 of 16 found |

### Do they place the same orders as the company would?

Three forecasts that are in no file went through the learned chain, and through the company's own systems. How many purchase orders are the same, for the same amount in the same week?

| The company | Same orders | Off in total, over time |
| --- | --- | --- |
| plans every week, orders in whole cases | 99.9% | 0.0% |
| wants stock for a number of weeks | 84.7% | 1.0% |
| fills up to a maximum | 92.0% | 0.2% |
| has production lines with a limit | 62.1% | 3.0% |
| plans in months | 100% | 0.0% |

### Is the range right?

It should hold what is really bought in 8 out of 10 cases.

| | After a sixth of the time | A third | Half | All (half a year, or a year if it plans in months) |
| --- | --- | --- | --- | --- |
| The range held | 88% | 87% | 87% | 82% |
| The middle of the range was off by | 1.7% | 2.3% | 3.8% | 5.4% |
| The company's own plan was off by | 2.5% | 3.6% | 5.6% | 10.7% |

If the company's plan is outside the range, something is wrong with one of the two. That happened 310 times, and 93% of these times the plan really was too low or too high, just as the range said.

The futures also say when production will be short of a material. Where they saw some risk, 13% on average, it happened 12% of the time. Where they saw a high risk, 56% on average, it happened 48% of the time.

### What matters most?

Sales are 64% to 93% of the range. The rest is what production really uses, batches that yield less, and late suppliers. In companies without late suppliers, those got none of the blame.

## What it cannot do

- A limit that a line hardly ever reaches cannot be seen in one plan. The same goes for two rules that give the same plan by chance. Plans of several weeks, or a question to a person, would settle it.
- With a full line, the order in which things are moved forward is tried from six usual ways. A company with another way is learned less well.
- For companies that plan in months, the range is too narrow after a year: it held 67%.
- It knows only surprises that happened before.
- All companies are made up, also the way they plan. A real one will have habits that are not in here.
- There is one warehouse. More levels are not tried yet.
- It is not a part of version 1.
