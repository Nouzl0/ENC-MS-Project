(simulation)=
# Simulation

## One run

The simulation works in steps of one hour. For every segment and hour it takes the traffic, applies
RLS-90 and the distance to the facade, and gets the noise level in that hour. From the 24
hourly levels it computes the day and the night level and compares them with the limits. One run over
all 3,084 segments takes less than a second.

The main results use the average day of the year, because the limits refer to it. The twin view
([Section 4](#digital-twin)) can also play a whole week hour by hour, with separate traffic
profiles for working days, Saturdays and Sundays.

## Measures

The current state is compared with five measures (@tbl-measures).

:::{table} The five measures compared with the current state.
:label: tbl-measures

| Measure | What changes |
| :--- | :--- |
| 30 km/h | 30 km/h all day on streets with a 50 km/h limit |
| 30 km/h at night | the same, from 22:00 to 06:00 only |
| Fewer trucks | half of the trucks and buses leave the city streets |
| Quiet surface | noise-reducing asphalt on all streets (−2 dB) |
| Combined | 30 km/h at night and fewer trucks |
:::

## Uncertainty: Monte Carlo

The inputs are estimates. The census is rounded, the night traffic is not measured, and RLS-90
itself is accurate to about 2–3 dB. A segment at 57 dB at night is just under the 58 dB limit
in the model, but it may well be over it in reality.

The Monte Carlo method makes this uncertainty visible. It runs the model 200 times. In each run it
draws the uncertain inputs at random within a realistic range. These are the traffic volume, the
night traffic, the share of trucks, the speed, the facade distance and a general model error of
about 2 dB. The ranges are in [the appendix](#appendix).

The share of runs in which a segment ends over the limit is its **probability of exceeding** the
limit. The segments then fall into three groups:

* **likely** over the limit: probability of 90 % or more;
* **possibly** over: 10–90 %. The model cannot decide, but a measurement could;
* **unlikely** over: below 10 %.

All measures use the same random draws, so any difference between two measures comes from the
measures themselves, not from chance.
