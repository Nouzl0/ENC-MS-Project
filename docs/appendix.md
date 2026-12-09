(appendix)=
# Appendix: how the model calculates

This appendix shows the basic formulas behind the main text, each with a short example. All levels
are in decibels (dB). The decibel scale is logarithmic: every 10 dB means ten times more sound energy,
which the ear hears as roughly twice as loud.

## Noise of the traffic

The basic formula of RLS-90 {cite:p}`rls90` gives the noise 25 m from the road:

$$
L_{25} = 37.3 + 10 \lg \big( M \cdot (1 + 0.082\,p) \big)
$$

Here $M$ is the number of vehicles per hour and $p$ the share of trucks and buses in %.

* **The logarithm** ($\lg$) means that noise grows slowly with traffic. Twice the traffic adds only
  3 dB, because $10 \lg 2 \approx 3$. Ten times the traffic adds 10 dB.
* **The bracket** $(1 + 0.082\,p)$ makes trucks count more than cars. With 8 % trucks, the traffic
  counts as if it were 1.66 times bigger. On its own, the bracket makes one truck count as about 9
  cars. The speed correction below adds the rest, so at 50 km/h one truck is as loud as about 23
  cars, as said in the main text.

Two corrections are then added. The **speed** correction makes slower traffic quieter. Going from
50 to 30 km/h makes a car 2.2 dB quieter. The **surface** correction is 0 dB for asphalt and up to
+6 dB for cobblestones.

*Example.* A street with 1,000 vehicles per hour, 8 % trucks and a 50 km/h limit has about 65 dB at
25 m from the road.

## Distance

A busy road behaves like a long line of sound sources. The noise falls by 3 dB each time the distance
doubles:

$$
L(d) = L_{25} - 10 \lg \frac{d}{25}
$$

*Example.* The street above has about 65 dB at 25 m, 68 dB at 12.5 m and 62 dB at 50 m.

## Buildings

A building between the road and a window works like a noise barrier. The sound has to go up and over
the roof, which makes its path longer. The longer this detour, the more noise the building takes
away. The model uses the method of Maekawa for this and limits the reduction to 20 dB. Behind a
closed row of houses, the reduction usually reaches this limit, which is why courtyards are quiet.

## Averaging levels

Decibels cannot be averaged like normal numbers. The model first turns each hourly level back into
sound energy, averages the energy, and then turns the result back into decibels:

$$
L_{avg} = 10 \lg \left( \frac{1}{n} \sum_{h=1}^{n} 10^{L_h / 10} \right)
$$

*Example.* One hour at 70 dB and one at 60 dB give an average of 67.4 dB, not 65 dB. The loud hours
count much more than the quiet ones.

The day level uses the 16 hours from 06:00 to 22:00, and the night level the 8 hours from 22:00 to
06:00. The EU indicator Lden uses all 24 hours, but adds 5 dB to each evening hour (18–22) and 10 dB
to each night hour (22–06) before averaging. This penalty reflects that noise bothers people more in
the evening and at night.

## Monte Carlo inputs

In each of the 200 runs, every segment gets new random values within the ranges in @tbl-mc.

:::{table} Random inputs of the Monte Carlo simulation.
:label: tbl-mc

| Input | Typical spread | Reason |
| :--- | :--- | :--- |
| Daily traffic | ±500 vehicles and ±10 % | rounded to thousands |
| Shape of the day | a random mix of the three sensor profiles | only three sensors |
| Night traffic | ±30 % | not measured |
| Share of trucks | ±20 %; at night between half and 1.5 times | no night data |
| Speed | ±10 % | real speed differs from the limit |
| Facade distance | ±20 % | facades vary along a segment |
| Model error | ±2 dB | accuracy of the method |
:::

## Export for Azure Digital Twins

`uv run enc-ms-project run` writes `out/adt/`: the six DTDL models (`models/*.json`), one file for
ADT Explorer (`explorer_import.json`) and one file for the bulk import job (`bulk_import.ndjson`).
The models were checked with Microsoft's DTDL parser.
