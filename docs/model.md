(model)=
# Data and model

## Overview

@fig-pipeline shows the steps. Open traffic data give the number of vehicles in every hour. A
standard noise method, RLS-90, turns the traffic into noise, and the buildings show where people live. A
simulation then compares the current state with five measures. It repeats the calculation many times
with varied inputs to show how certain the results are. Finally, the official noise map serves as a
check. All calculations run in Python on a normal laptop.

```{figure} figures/generated/pipeline.png
:label: fig-pipeline
From open data to results: inputs (blue), models (white) and outputs (grey).
```

## Data

All inputs are public and were downloaded on 3 December 2026. The traffic data and the noise
map come from the city's open data portal {cite:p}`brnodata`.

* **Traffic census.** The city road company publishes the annual average daily traffic (AADT) of
  about 10,750 street segments, with the share of trucks and buses. AADT is the
  number of vehicles on an average day of the year, rounded to thousands. The model uses the values
  for 2025.
* **Traffic sensors.** The city publishes hourly counts from its sensors. Most
  of them count pedestrians and cyclists. Only four count cars, and three have enough data to use.
* **OpenStreetMap** gives street names, speed limits, road surfaces and the outlines of
  about 105,000 buildings.
* **The official noise map 2022** is used only to check the results.

## Traffic in every hour

The census gives one number per day, but noise changes from hour to hour. To get hourly values, the
model splits the daily traffic with a **shape of the day**: the share of the daily traffic in each
hour. The shape comes from the sensors and is the same for all segments (@fig-profiles). The
number of vehicles always comes from the census, because each sensor sees only some lanes.

The sensors held one surprise: they are cameras, and they miss most cars in the dark. At Milady
Horákové, the hour 19:00–20:00 shows 87 % of the midday traffic in June but only 2 % in January. Real
traffic does not change like that. The model uses only hours measured in daylight. For the night
(22:00–06:00), it uses the standard share from the German road noise guideline RLS-90
{cite:p}`rls90`: 8.4 % of the daily traffic. Taken at face value, the cameras would show less than half of
that and make the night about 4 dB too quiet.

```{figure} figures/generated/traffic_profiles.png
:label: fig-profiles
Share of the daily traffic in each hour. Left: the three sensors and the profile used for all
segments. Right: the profile for each day type, scaled by its traffic. Grey hours are dark and not
measured.
```

## Noise

**Noise of the traffic.** The model uses RLS-90, a standard engineering method. It needs only three
inputs: vehicles per hour, the share of trucks and buses, and the speed limit. Three rules of thumb
show how it behaves. Twice the traffic adds 3 dB. At 50 km/h, one truck is as loud as about 23 cars.
A rough surface such as cobblestones adds up to 6 dB. The formulas are in
[the appendix](#appendix).

**Where people live.** The limits apply at the facades of homes. The model looks
sideways from the road every 25 m, and the first building it meets is a first-row building. The
nearer side of the street counts. The typical facade is 17 m from the middle of the road. Segments
without a building within 60 m are simulated but not compared with the limit. That leaves 2,417
assessed segments with 8,702 first-row buildings.

**Distance and buildings.** Noise falls by 3 dB each time the distance from the road doubles.
Buildings work as noise barriers, because the sound has to bend over the roof. A house can take up to
20 dB off the level behind it (@fig-shielding). This is why a flat on a busy street can still have a
quiet side facing the courtyard.

```{figure} figures/generated/shielding_example.png
:label: fig-shielding
:width: 65%
Noise level across a street with 1,000 vehicles per hour, with and without a 15 m high building
15 m from the road.
```

## Limits

Czech law compares two averages with the limits. The **day level** (written LAeq,16h) is the
average noise from 06:00 to 22:00, and the **night level** (LAeq,8h) from 22:00 to 06:00. Both are
equivalent levels: the steady level that carries the same sound energy as the changing real noise. For roads
built before 2001, which means almost every street in Brno, the limits are **68 dB by day and 58 dB at
night**. Newer roads have limits 8 dB lower. The model uses 68 / 58 dB everywhere.

Noise maps in the EU use one indicator for the whole day instead, the day-evening-night level
(Lden). It adds a penalty of 5 dB to the evening and 10 dB to the night. This paper uses Lden only
for the quiet sides of buildings and to compare with the official noise map.
