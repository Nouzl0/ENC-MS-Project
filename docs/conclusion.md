(conclusion)=
# Conclusion

The project built a digital twin of the 3,084 busiest road segments in Brno from open data only. It
answers the four questions from the introduction:

1. **Where and when.** 1,148 of the 2,417 assessed segments exceed the night limit, and 555 of them
   also the day limit. The start and the end of the night (22:00–00:00 and 05:00–06:00) matter most.
2. **How certain.** 417 segments are likely over the limit and 1,464 possibly. The possible ones are
   where a measurement is worth it.
3. **Which measures.** 30 km/h at night combined with fewer trucks removes 70 % of the exceedances.
   In the basic run, 30 km/h at night alone does as much for the night limit as 30 km/h all day.
4. **Is it plausible.** The model agrees with the official noise map within 1 dB on average.

**Limitations.** The results are model estimates, not measurements. The night traffic is not measured
but taken from a standard share. The model leaves out trams, reflections from facades, terrain, noise
barriers and streets with fewer than 3,000 vehicles per day. When a measure is applied, no traffic
moves to other streets. In OpenStreetMap, 41 % of the buildings have no height, so the model assumes
12 m.

**Next steps.** Connect the twin to the live sensor data, add trams and smaller streets, and calibrate
the model with a few noise meters on the possible streets.
