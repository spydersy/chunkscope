# Home Coffee Brewing Guide

This guide is synthetic sample text used to test chunkscope. It mixes prose, a table, a list and a code block, like most real documentation.

## Choosing Beans

Fresh beans matter more than expensive equipment. Buy whole beans roasted within the last four weeks and grind them just before brewing. Light roasts taste brighter and more acidic; dark roasts taste heavier and more bitter.

Store beans in an opaque, airtight container at room temperature. The freezer is fine for long storage, but avoid taking the same bag in and out, because condensation ruins the beans.

## Grind Size

| Method | Grind | Brew time |
|---|---|---|
| Espresso | Fine | 25-30 s |
| Pour-over | Medium-fine | 3 min |
| French press | Coarse | 4 min |
| Cold brew | Extra coarse | 12-18 h |

If the coffee tastes sour, grind finer. If it tastes bitter, grind coarser.

## Water

Use filtered water heated to 92-96 °C. Water that is too hot extracts bitter compounds; water that is too cold leaves the cup thin and sour.

- Ratio: 1 g of coffee for every 16 g of water.
- Bloom: pour twice the coffee's weight in water and wait 30 seconds.
- Pour slowly in circles, keeping the bed evenly wet.

## Logging Your Brews

Keeping notes helps you repeat a good cup. A tiny script is enough:

```python
brews = []

def log(method, grams, water, taste):
    brews.append({"method": method, "grams": grams, "water": water, "taste": taste})
```

Change one variable at a time, and write down what changed.

## Cleaning

Rinse the equipment after every brew. Descale kettles and machines once a month with a citric acid solution, then run two cycles of clean water.
