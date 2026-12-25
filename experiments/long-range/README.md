# Five years ahead

A company has a forecast for the next five years: one number for each product group and year, for all stores together. What does that mean for each store, for what has to be made, and for the raw materials? By the fifth year most of what is sold are items that do not exist yet, some groups have yet to start, and some stores get more and more items.

```
python test_long_range.py --seeds 1 2 --processes 2      # about ten seconds for each made-up company
python show.py                                           # one company as a page: out/page.html
```

| File | What it does |
| --- | --- |
| `company.py` | Makes up a company with ten years of sales. Only the first five are shown to the method. The rest is there to mark it |
| `looking_ahead.py` | The method |
| `test_long_range.py` | How far off every level is, and what each part of the method is worth |
| `show.py` | A page for one company |

## How it works

1. **The record.** The forecasts of earlier years are put next to what really came. If they were always too high, the new one is put right, but only if that would have helped before.
2. **Newcomers.** At the end of each earlier year they look at how much of the later sales came from items that did not exist yet. That share of the forecast goes to places for items that nobody knows yet.
3. **Stores.** The part of the range that a store has goes on growing as it did, a little slower each year. How much more it sells with a larger range is learned from the stores.
4. **Weeks.** Each year gets the season of its group. The level moves smoothly from one year to the next, and each year still adds up.
5. **What to make.** The same number each week within a quarter, with four weeks of stock in hand. If there is a most that can be made, the rest moves to earlier quarters.
6. **Raw materials.** 400 possible futures, each with other totals, other survivors and other newcomers. A newcomer is a copy of an item that really came in the last three years. Low and high are the 10% and 90% points. To see if they are far enough apart, the method goes back to the end of earlier years, and makes them wider if the truth was outside too often.

## Directions

A person can say things that no file knows. All of it can be left out, and then the method works out something by itself.

| Direction | What happens without it |
| --- | --- |
| A new group sells like another one | It gets the season and the stores of everything together |
| A new group needs about the same materials as another one | It could need what any group needs, so the range is very wide |
| The main materials of a new group, with a quantity | The same |
| A store will have so many times as many items | It goes on growing as before |
| The yearly numbers are a decision, so keep them | They are put right if earlier ones were always too high |

## What came out

Twelve companies that nothing was chosen on ([everything](results/twelve-companies.txt)). How far off, with all directions:

| | Year 1 | Year 2 | Year 3 | Year 4 | Year 5 | Year 5, if split like last year |
| --- | --- | --- | --- | --- | --- | --- |
| Everything together | 2.3% | 3.3% | 4.5% | 5.5% | **6.9%** | 14.6% |
| What to make in a quarter | 2.7% | 3.5% | 5.1% | 6.2% | **7.3%** | 10.7% |
| A group in a month | 5.4% | 7.3% | 10.3% | 11.9% | **13.9%** | 30.2% |
| A group in a store | 8.6% | 11.3% | 15.5% | 18.2% | **20.9%** | 41.6% |
| One raw material | 6.9% | 12.0% | 17.0% | 19.6% | **23.1%** | 30.8% |
| An item of today in a store | 28% | 57% | 88% | 115% | 126% | 354% |

What each part is worth, in year 5:

| | With it | Without it |
| --- | --- | --- |
| The record of earlier forecasts, for everything together | 6.9% | 14.6% |
| The four main materials of each new group, for one raw material | 23.0% | 30.0% |
| Joining up the years, for a group in a month (average of all five years) | 9.9% | 10.5% |
| "It is made like that group", for one raw material | 30.9% | 30.0% |
| The growing range of the stores, for a group in a store | 22.0% | 22.1% |

- **Items are only of use for a year or two.** After that, nobody knows which of them are still there. But the groups, the stores and the materials still add up.
- **One raw material is less certain than we had hoped,** because nobody knows the recipes of future items. What was really needed was between low and high in 79% of all cases. The aim was 80%.
- **The range of a store hardly changes the forecast,** as a store with twice as many items does not sell twice as much. It does say how many items a store will have: 3.0 points off instead of 4.5.
- **Joining up the years only helped after a repair.** At first the growth within a year was taken for a part of the season, and counted twice.

## Limits

- The company is made up, and so are its habits: how often items are replaced, how far its forecasts are off, and how much new items have in common with the old ones.
- The method is told which column is what. It does not read a folder of files yet, as version 1 does.
- New stores without an opening date are not guessed. In the fifth year they sell a few percent of everything.
- Costs, minimum orders and lead times of raw materials are not in it.
