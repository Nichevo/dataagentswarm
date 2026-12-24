# Learning which methods work

The brains pick the best method from a fixed list. Would they do better if that list could change over the years, or would they only chase luck?

```
pip install numpy pandas pyarrow
python ../competitions/download.py vn1 m5 stores
python evolving.py       # well under a minute
```

Six real sales files, 17 to 53 forecasts for each, always four weeks ahead for each item in each shop. The method is a simple one with three settings, which makes 150 versions. Every time, the version that did best on the last four forecasts gets the job, and it keeps it until another is clearly better. "Evolving" means that the worst two of six make room for a small change of the best two. The score is the miss plus the lean, so lower is better.

| | Six fixed | Six that evolve | Six that worked on the other files | Those six, evolving | The same, for each kind of item | Best in hindsight |
| --- | --- | --- | --- | --- | --- | --- |
| Food and household products in 10 supermarkets | 35.4% | 33.9% | 33.6% | 33.8% | 34.0% | 33.5% |
| Product families in 54 supermarkets | 25.2% | 24.2% | 26.0% | 22.3% | 22.8% | 19.1% |
| Departments in 45 large stores | 9.5% | 9.8% | 10.6% | 9.6% | 9.5% | 9.0% |
| Fashion styles in 5 countries | 16.3% | 13.7% | 14.2% | 13.5% | 13.6% | 13.5% |
| Whole drug stores | 17.3% | 16.8% | 14.3% | 15.1% | 13.0% | 13.2% |
| Products of many web shops | 46.2% | 48.6% | 42.0% | 43.2% | 44.4% | 40.9% |
| **Compared with six fixed, on average** | | **3% lower** | **5% lower** | **9% lower** | **10% lower** | 15% lower |

- A good start counts for more than evolving. What worked on other files is the best guess for new ones.
- Evolving on its own made two of the six files worse.
- Trying all 150 versions every time is 19 times the work, and not better: 7.5% lower on average.
- The kinds of items are those that sell nearly always, often, and now and then.

## Limits

- This is one simple method. The brains have stronger ones and combine them, so the whole swarm will gain less.
- Evolving depends a little on luck. It was repeated 20 times with other small changes, and the numbers are averages of those.
- With only six files, small differences between these columns say little.
- This is a test of the idea. The brains themselves do not do it yet.
