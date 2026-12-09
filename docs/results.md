(results)=
# Results

All results are for the current state, with the traffic of 2025 and the limits of 68 / 58 dB, at the
most exposed facade of each segment. @tbl-results gives an overview.

```{include} _generated/results_summary.md
```

## Where

Of the 2,417 assessed segments, **1,148 exceed the limit**, almost half. Along them, **4,183
first-row buildings** have a facade over the limit. About 1,700 of these buildings still have a quiet
side at the back (Lden below 55 dB), where people can sleep.

The night limit is the one that matters. All 1,148 segments exceed it, but only 555 also exceed the
day limit. At night there is much less traffic, so the noise drops by about 7 dB. The limit, however,
drops by 10 dB.

The loudest roads are the motorways, the city rings and the main roads into the centre, such as
Vídeňská, Křenová and Sokolova (@fig-maps). They carry 30,000–70,000 vehicles per day and are up to
13 dB over the night limit.

```{figure} figures/generated/map_levels.png
:label: fig-maps
Day and night level at the most exposed facade of each segment, compared with the limit. Grey: no
building within 60 m, not assessed.
```

## When

The worst hours are the start and the end of the night: **22:00–00:00 and 05:00–06:00**
(@fig-hours). At 22:00 alone, 1,753 segments are over the night limit. These hours count as night,
with its lower limit, but they still carry evening or early morning traffic. Between 01:00 and 04:00
most segments are quiet enough. A night measure has to cover the whole night, from 22:00 to 06:00.
One that starts at midnight would miss the worst hours.

```{figure} figures/generated/hours_over_limit.png
:label: fig-hours
:width: 80%
Segments whose level in each hour is over the limit for that time of day (68 dB by day, 58 dB at
night).
```

## How certain

The Monte Carlo simulation sorts the assessed segments into three groups (@fig-prob). **417 are
likely** over the limit. These are the main roads, and the result holds whatever the inputs. **1,464
are possibly** over: their level is within a few dB of the limit, closer than the model can tell.
**536 are unlikely** over.

```{figure} figures/generated/map_exceedance_probability.png
:label: fig-prob
:width: 75%
Probability that each segment exceeds the limit, from 200 Monte Carlo runs.
```

The total is much more certain than any single segment. In 90 % of the runs, between 1,108 and
1,166 segments are over the limit, because the errors of single segments partly cancel out.

The possible segments with the most first-row buildings along them are the best places to measure
(@tbl-measure).

```{include} _generated/measure_here.md
```

## Measures

@fig-scenarios compares the measures.

* **30 km/h** makes a car about 2 dB quieter and removes 43 % of the segments over the limit. Main
  roads with higher speed limits stay as they are.
* **30 km/h at night** gives the same result as 30 km/h all day in the basic run (652 segments
  over), because the night limit is the one that matters. With the uncertainty included it does a
  little less (816 instead of 742 segments). It slows traffic much less.
* **Fewer trucks** helps most by day: 230 segments stay over the day limit instead of 555. At night
  it helps less, because the night limit needs a bigger cut. The trucks would also need another
  route, which the model does not include.
* **Quiet surface** works on all streets about as well as 30 km/h, but it wears out over the years.
* **Combined** (30 km/h at night and fewer trucks) removes 70 % of the segments and two thirds of
  the buildings over the limit. Mostly the motorways and main roads remain. There, only less traffic or
  noise barriers would help.

```{figure} figures/generated/scenarios.png
:label: fig-scenarios
Segments and buildings over the limit for each measure. Bars: basic run. Dots: Monte Carlo mean with
the 5–95 % range.
```

## Which limit

The choice of the limit matters more than any measure. With the stricter limits for new roads,
2,354 of the 2,417 assessed segments would be over. Every assessed segment is even above the health
recommendation of the World Health Organization, which is stricter than the law.
