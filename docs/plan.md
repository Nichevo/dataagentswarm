# DataAgentSwarm: the plan

DataAgentSwarm is a group of small programs, called brains. They read a folder of data files, work out for themselves what is in them, and tell you what is going on and what comes next. None of them is a language model, and they run on one ordinary PC. They are not told what the data is about, so they are not tied to any topic. Supply chain is one example, and it has [its own page](supply-chain.md).

This page is the short version. The reasons, the full results and the longer lists are in the [details](details.md).

## How the parts work together

![The storytellers only see what the analysts wrote down](images/parts.png)

*Who passes what to whom*

There are two swarms, with plain files between them. The analysis swarm never writes for people, and the story swarm never changes a number. So you can change how the page looks without running the analysis again, and the same results can feed a short page for one reader and a longer one for another.

## What the brains say to each other

The brains do not really talk. They read from a shared board and write on it, so any of them can stop without harm. If they did talk, this is how it would have gone for the sales of a made-up chain of shops. The numbers come from a real test run.

![How the brains got a sales forecast from 25% off to 12% off](images/sales-talk.png)

*The sales of one made-up chain of shops, in a test run*

## What happens when new files arrive

![New files first test what the swarm already believes](images/new-files.png)

*One run, from new files to one page*

If nothing important changed, the page says so in one line. On a normal day most of this is quick, because the swarm starts from what it already knows. It only looks at everything again when there is a quarter more history, a new file, or a belief that has started to fail.

## How it learns, and what it remembers

The brains learn by guessing and checking. They guess what a column is and how two files fit together, test the guess against the numbers, and keep it only if it holds up. When something surprises them, they look for the cause in the other files. They ask you only when no file has the answer and it would change a forecast. Notes or a direction from you help, but they are never needed.

For example, in a made-up gym the visits jumped every August, and no file said why. The brains saw it come back a second year, wrote down “29 Jul to 12 Aug: +46%”, and used it in the next forecast.

![A belief is used only for as long as it keeps being right](images/life-of-a-belief.png)

*What happens to one belief over time (y is right, n is wrong, the newest is last)*

Everything they learn goes in one small table that you can open in Excel, with one belief on each line. These lines come from the test runs, word for word:

| About | Belief | Details | Score | Tests |
| --- | --- | --- | --- | --- |
| stock.on\_hand | in and out | in: deliveries.units at arrived; out: sales.units | 85% | yyyyyyyyyyyyyy |
| materials.kilos | follows | production.made, through recipes (item to material) | 85% | yyyyyyyyyyyyyy |
| deliveries | method | misses by 2.8 days, 0.3 days too late, using stage by stage, for each supplier of item | 85% | yyyyyyyyyyyyyy |
| sales.units | moved by | promotions.discount: 1 more is +3.09% | 71% | yyyyynnnnyyyyy |

In the last line, promotions stopped working for four months in the test. The brains stopped using the belief, and took it back when it was right again.

The memory is not a job for you. The brains keep the score themselves, and nobody has to open the table. If you do, change a line and your version is used from then on, or delete a line and it stays away.

## How it picks a method without cheating

![Every method is tried on days that already happened, with the rest hidden](images/choosing-a-method.png)

*How a method is tried out, and when it can lose its job*

**No peeking.** On each earlier day the brains learn everything again from the rows before that day. The hidden weeks are only used to mark them. The forecast for the weeks ahead is also written down before those weeks happen, and marked when the real numbers arrive.

**Two things are marked.** One is the miss: how far off the forecast is, in either direction. The other is the lean: whether it is always too high or always too low. A forecast that is 5% too high every week does more harm than one that is 5% off in both directions, because the extra stock piles up. So the score is the miss plus the lean, and lower is better.

**Simple first.** The brains start with the simplest method. They add one thing at a time, such as a yearly pattern or a promotion, and keep it only if it makes the score clearly better.

**A group or one by one.** The same test decides how much things should share: one pattern for everything, one for each family, one for each group that the brains found to move alike, or one each. The page then tells you which numbers you can rely on for single items and which only for the group.

## How it tells the story

The page starts with a few short sentences, the most important first. Each one opens to show a chart, the numbers behind it and what you could do about it. Everything else is folded away underneath. What you were told last time, and is still true, is not told again as news.

![A sentence only reaches you if the checker gets the same answer](images/checking-a-sentence.png)

*How a sentence gets on the page*

The checker looks for two kinds of mistakes: numbers that do not match your files, and a story that does not make sense, such as a reason that is not there. It has already earned its place. On made-up data that nobody had looked at before, it turned down 67 sentences about a clinic, and it was right. The analysis had used the weekly flu numbers on Mondays only, so it saw surprises that were not there. That is now fixed.

This is the page for the same made-up shops as above. To tap the lines yourself, run `python show.py shops --seed 31` in [experiments/any-data](../experiments/any-data) and open the page that it makes. The sentence that starts with “Plan stock” says where a group can be forecast well and the single things in it cannot.

![What stands out: shops (made-up data)](images/example-page.png)

*The top of the example page, with the first line open*

## What the tests showed

The tests used eight made-up businesses, from shops to a farm and a gym, with every file and column name hidden. These results are from new versions of them that nothing had been tried on before.

| Question | What came out |
| --- | --- |
| **Can they read files they know nothing about?** | 1,317 of 1,325 columns were right. They found 167 of 175 connections, and two false ones |
| **Can they forecast?** | They missed by 10.3% on average over the next 12 weeks. A simple average missed by 16.1% |
| **Do they know how good they are?** | Yes. They expected to miss by 10.4% |
| **Do they see which things move alike?** | With the list of product families taken away, they found groups by themselves. The forecast was just as good |
| **Do methods stay put?** | A number changed method 0.5 times a year instead of 4. That cost 0.3 points of accuracy |
| **Does the memory correct itself?** | Of 119 wrong beliefs put in on purpose, 20 were left after three months and 11 after a year |
| **Do your changes stay?** | All 61 lines that were deleted or corrected were still that way a year later |
| **Is the story true?** | The checker caught 2,036 of 2,055 mistakes put in on purpose |

Made-up data is tidier than real data, so only your own files will show how well this holds up. Short history is harder too: with six months of it, the average miss went from 10.3% to 14.0%. The full results are in the [details](details.md).

## What to build first

The parts on this page already work together, but only on small made-up businesses.

1. **Version 1: see clearly.** Both swarms, on one PC, for a folder of your own CSV files. Most of the work left is in real files: reading messy ones, coping with 20 stores by 1,000 items, and stopping when the time you gave it is up.
2. **Version 2: decide.** You add goals and limits. It suggests how much to order, make, ship and hold, and what lead time to plan with. The sums for this were tested separately.
3. **Version 3: more PCs.** Only if one is ever not enough.
