(validation)=
# Validation

Brno publishes no hourly noise measurements, so the hourly results cannot be checked directly. The
long-term average can. The official noise map gives Lden in bands of 5 dB. It was
calculated with the European method CNOSSOS-EU, which includes terrain, noise
barriers and all streets.

The model computed Lden at about 10,000 points, placed 15 m and 30 m from the roads. Each point was compared
with the official band at the same place (@fig-validation). With buildings included:

* 48 % of the points fall into the same 5 dB band, and 91 % are at most one band off;
* on average the model is 0.6 dB louder than the map, and a typical point differs by 3.4 dB.

Noise methods of this kind are accurate to about 2–3 dB, and two neighbouring bands are already 5 dB
apart. Measured against this, the match is good. Buildings make the difference: without them, the model is 2 dB
too loud on average and finds no quiet places at all.

The largest differences have clear causes. On the outer city ring the model is about 3 dB too loud.
This road runs partly in cuttings and behind noise barriers, which the model does not know. On
streets with trams, such as Nádražní or Štefánikova, the model is 5–8 dB too quiet, because it leaves
tram noise out.

```{figure} figures/generated/validation_bands.png
:label: fig-validation
Modelled Lden grouped by the official band. Red frames: the official band. Boxes: the middle
half of the points, with the median as a line. Whiskers: 5–95 % of the points. Left: without
buildings. Right: with buildings.
```
